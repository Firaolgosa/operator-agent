# Adapted from the Week 2 delivery harness (trp2-harness/harness/relay.py).
"""Relay transport: connect out to Sim Hours, pull items, answer them. No public address needed.

Loop: endpoint_inbox_next(wait_s) -> endpoint_inbox_ack(message_id) -> handle -> endpoint_reply.
Up to 3 pollers wait at once (Sim Hours allows 4). Items not acked are re-offered after 30 s with
the same message_id, so handling is keyed on message_id and never repeats work.
Raw items are logged to logs/relay.jsonl so their exact shape is on record.
"""
import asyncio, json, logging, os, re, time
from contextlib import AsyncExitStack

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from .world import _is_err, _parse

log = logging.getLogger("relay")
POLLERS = int(os.environ.get("RELAY_POLLERS", "2"))   # Sim Hours allows 4; leave room for stale polls


SECRET = re.compile(r"token|secret|authorization|api_key|password", re.I)


def scrub(x):
    if isinstance(x, dict):
        return {k: "[hidden]" if SECRET.search(str(k)) and v and not isinstance(v, (int, float)) else scrub(v) for k, v in x.items()}
    return [scrub(v) for v in x] if isinstance(x, list) else x


def _log(rec):
    os.makedirs("logs", exist_ok=True)
    rec = scrub(rec)
    rec["at"] = time.time()
    with open("logs/relay.jsonl", "a") as f:
        f.write(json.dumps(rec, default=str)[:20000] + "\n")


def _root(e) -> str:
    """The innermost error of an ExceptionGroup, readable."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"[:300]


def _g(d, *names):
    for n in names:
        if isinstance(d, dict) and d.get(n) is not None:
            return d[n]
    return None


class RelayToolError(RuntimeError):
    """Sim Hours answered the call with an error. The connection itself is fine."""


class RelayStalled(RuntimeError):
    """The relay stopped answering: the connection is dead even though no error came back. Reconnect."""


POLL_WAIT_S = 20
STALL_S = float(os.environ.get("RELAY_STALL_S", "75"))   # no answer at all for this long: reconnect

REPLY_MARGIN_S = 5                                         # for sending the reply, and for clocks that differ
OPEN_S, CHECK_S = 25, 2                                    # opening a connection may take this long; how often we look


class Relay:
    def __init__(self, operator, url: str, key: str):
        self.f, self.url, self.key = operator, url, key
        self.session: ClientSession = None
        self.connected = asyncio.Event()
        self.done_ids = {}
        self.handlers = set()
        self.last_ok, self.connected_at = time.time(), None

    async def call(self, tool, args):
        # Every call has a limit. Run 01a290bd: the polls hung on a dead connection for 37 minutes with no
        # error, so nothing reconnected and about 250 deliveries were never collected.
        limit = POLL_WAIT_S + 25 if tool == "endpoint_inbox_next" else 20
        try:
            res = await asyncio.wait_for(self.session.call_tool(tool, args, read_timeout_seconds=limit), limit + 5)
        except (asyncio.TimeoutError, TimeoutError) as e:
            raise RelayStalled(f"{tool}: no answer in {limit} s") from e
        except Exception as e:
            if "timed out" in str(e).lower() or "timeout" in type(e).__name__.lower():
                raise RelayStalled(f"{tool}: {e}") from e
            raise
        self.last_ok = time.time()
        out = _parse(res)
        if _is_err(res) or (isinstance(out, dict) and isinstance(out.get("error"), dict)):
            raise RelayToolError(f"{tool}: {out}")
        return out

    async def _connection(self):
        """One connection, from opening it to losing it."""
        async with AsyncExitStack() as stack:
            http = await stack.enter_async_context(
                create_mcp_http_client(headers={"Authorization": f"Bearer {self.key}"}))
            r, w = await stack.enter_async_context(streamable_http_client(self.url, http_client=http))
            session = await stack.enter_async_context(ClientSession(r, w))
            await session.initialize()
            self.session = session
            tools = [t.name for t in (await self.session.list_tools()).tools]
            _log({"connected": self.url, "tools": tools})
            log.info("relay connected; tools: %s", tools)
            self.connected_at = self.last_ok = time.time()
            self.connected.set()
            try:
                await asyncio.gather(self.watchdog(), *[self.poll(i) for i in range(POLLERS)])
            finally:
                self.connected.clear()

    async def _limited(self):
        """On 25 Dec the Mac woke up and opening the connection hung for good: no call was running, so no limit applied.
        This limit is kept from outside, for opening, using and closing alike."""
        self.last_ok, self.connected_at = time.time(), None
        t = asyncio.create_task(self._connection())
        try:
            while not t.done():
                await asyncio.wait({t}, timeout=CHECK_S)
                limit = STALL_S + 15 if self.connected_at else OPEN_S      # connected: the watchdog speaks first
                if not t.done() and time.time() - self.last_ok > limit:
                    raise RelayStalled(f"{'silent' if self.connected_at else 'could not connect'} for {int(time.time() - self.last_ok)} s")
            await t
        finally:
            if not t.done():
                t.cancel()
                await asyncio.wait({t}, timeout=5)                         # it may not even close: leave it behind
                self.connected.clear()

    async def run_forever(self):
        delay = 2
        while True:
            try:
                await self._limited()
            except Exception as e:
                if self.connected_at and time.time() - self.connected_at > 60:
                    delay = 2                       # it was a healthy connection: retry fast
                cause = _root(e)
                log.warning("relay connection lost: %s; reconnecting in %ss", cause, delay)
                _log({"disconnect": cause, "retry_in_s": delay})
                await asyncio.sleep(delay)
                delay = min(delay * 2, 5)           # never long: a message waits only 120 s for us (graded run 3, MW-11)

    async def watchdog(self):
        """A poll answers at least every POLL_WAIT_S. Silence for STALL_S means the connection is dead."""
        while True:
            await asyncio.sleep(5)
            if time.time() - self.last_ok > STALL_S:
                raise RelayStalled(f"no answer from the relay in {int(time.time() - self.last_ok)} s")

    async def poll(self, i):
        await asyncio.sleep(i * 0.5)
        while True:
            try:
                item = await self.call("endpoint_inbox_next", {"wait_s": 20})
            except RelayToolError as e:
                # e.g. relay_too_many_polls after a reconnect, while old polls expire.
                # Only this poller waits; the connection and in-flight replies carry on.
                _log({"poller": i, "poll_refused": str(e)[:300]})
                await asyncio.sleep(5 if "too_many_polls" in str(e) else 2)
                continue
            item = _g(item, "item", "message") or item
            if not isinstance(item, dict) or not _g(item, "message_id", "id"):
                continue
            _log({"poller": i, "item": item})
            t = asyncio.create_task(self.handle(item))
            self.handlers.add(t)
            t.add_done_callback(self._handler_done)

    def _handler_done(self, t):
        self.handlers.discard(t)
        if not t.cancelled() and t.exception():
            log.error("relay handler failed: %s", _root(t.exception()))

    async def send_reply(self, mid, reply):
        """Deliver a reply, riding out a reconnect: up to ~60 s, on whichever session is live."""
        for attempt in range(12):
            try:
                await asyncio.wait_for(self.connected.wait(), 30)
                await self.call("endpoint_reply", {"message_id": mid, **reply})
                if attempt:
                    _log({"reply_resent": mid, "attempt": attempt})
                return
            except RelayToolError as e:
                _log({"reply_refused": mid, "err": str(e)[:300]})   # e.g. past its deadline: stop
                return
            except Exception as e:
                _log({"reply_retry": mid, "attempt": attempt, "err": _root(e)})
                await asyncio.sleep(min(2 ** attempt, 5))
        log.error("relay reply %s could not be delivered", mid)

    async def handle(self, item):
        mid = str(_g(item, "message_id", "id"))
        if mid in self.done_ids:                      # re-offered after we already answered
            await self.send_reply(mid, self.done_ids[mid])
            return
        try:
            await self.call("endpoint_inbox_ack", {"message_id": mid})
        except RelayToolError as e:                   # refused: it is not ours to work
            _log({"ack_failed": mid, "err": repr(e)})
            return
        except Exception as e:                        # no answer: it may have counted, and then nobody offers the item again.
            _log({"ack_unknown": mid, "err": repr(e)})    # Graded run 1 lost a customer's mail here. A repeat is harmless.
        kind = _g(item, "kind", "type") or "call"
        try:
            output = await self.dispatch(kind, item)
            reply = {"output": output}
        except Exception as e:
            log.exception("relay item %s failed", mid)
            reply = {"error": f"{type(e).__name__}: {e}"[:2000]}
        self.done_ids[mid] = reply
        _log({"reply": mid, "kind": kind, **reply})
        await self.send_reply(mid, reply)

    @staticmethod
    def time_left(item):
        """Seconds until the reply must be on its way. The contract check on 25 Dec gave 60 s and our answer took 61."""
        try:
            return float(item["deadline_ms"]) / 1000 - time.time() - REPLY_MARGIN_S
        except (KeyError, TypeError, ValueError):
            return None

    async def dispatch(self, kind, item):
        if kind in ("health", "probe"):
            return await self.f.describe({})
        if kind == "webhook":
            body = _g(item, "body", "event", "payload", "data") or {}
            return await self.f.deliver({**(json.loads(body) if isinstance(body, str) else body),
                                         "event_id": _g(item, "webhook_id") or str(_g(item, "message_id")),
                                         "run_id": item.get("run_id")}, self.time_left(item))
        call = _g(item, "call", "request") or item
        tool = _g(call, "tool", "name", "tool_name", "method")
        args = _g(call, "arguments", "args", "input", "params") or {}
        args = json.loads(args) if isinstance(args, str) else dict(args)
        if item.get("run_id"):
            args.setdefault("run_id", item["run_id"])
        if tool not in ("describe", "start_session", "deliver", "status", "stop"):
            raise ValueError(f"unknown tool {tool!r}")
        if tool == "deliver":
            return await self.f.deliver(args, self.time_left(item))
        return await getattr(self.f, tool)(args)
