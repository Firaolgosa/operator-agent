# Adapted from the Week 2 delivery harness (trp2-harness/harness/world.py).
"""Client for the world's MCP tools (world.mcp_url, Bearer factory_token or app_token).

- Reads each tool's input schema once and maps our argument names onto the schema's names
  (ticket_id -> id, body -> text, ...), so small naming differences between scenarios don't break us.
- Retries transient failures (503, timeouts) with backoff. Every changing call carries an
  idempotency_key, so a retry can never repeat a side effect.
- Logs every call to logs/world_calls.jsonl.
"""
import asyncio, json, logging, os, time
from typing import Any, Dict, Optional

from mcp import ClientSession
from contextlib import asynccontextmanager

from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

log = logging.getLogger("world")

ALIASES = {
    "ticket_id": ["ticket_id", "id", "ticket"],
    "order_id": ["order_id", "order_number", "order", "id"],
    "line_id": ["line_id", "line", "item_id", "sku"],
    "body": ["body", "text", "message", "content", "reply"],
    "email": ["email", "customer_email", "customer"],
    "amount": ["amount", "amount_usd", "value"],
    "idempotency_key": ["idempotency_key", "idempotencyKey", "key"],
    "status": ["status", "state"],
    "days": ["days", "window_days", "last_days"],
    "channel": ["channel", "channel_id"],
    "summary": ["summary", "description", "reason", "note"],
    "subject": ["subject", "title"],
    "reason": ["reason", "note", "memo"],
    "persona_id": ["persona_id", "person_id", "persona"],
    "question": ["question", "text"],
}

RETRYABLE = ("503", "502", "504", "unavailable", "timeout", "temporar", "try again", "rate", "brownout", "overload", "busy")


def _parse(result) -> Any:
    sc = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if sc:
        return sc.get("result", sc) if isinstance(sc, dict) and list(sc) == ["result"] else sc
    texts = [c.text for c in (result.content or []) if getattr(c, "type", "") == "text"]
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except Exception:
        return joined


# Each scenario names its tools its own way. Our name -> names a world may use instead.
TOOL_ALIASES = {
    "payments_get_order": ["payments_get", "orders_get", "payments_order", "order_get"],
    "payments_find_orders": ["payments_search", "payments_find", "orders_search", "orders_find"],
    "payments_credit": ["payments_issue_credit", "payments_store_credit", "credit_issue"],
    "payments_refund": ["payments_issue_refund", "refund_issue"],
    "payments_exchange": ["payments_issue_exchange", "orders_exchange"],
    "payments_replacement": ["payments_replace", "payments_issue_replacement", "orders_replacement"],
    "payments_label": ["payments_return_label", "shipping_label", "labels_create"],
    "helpdesk_get_ticket": ["helpdesk_ticket", "helpdesk_get"],
    "helpdesk_note": ["helpdesk_internal_note", "helpdesk_add_note", "helpdesk_comment"],
    "helpdesk_customer_returns": ["helpdesk_returns", "helpdesk_customer_history", "payments_customer_returns"],
    "teamchat_request_approval": ["teamchat_approval", "approvals_request"],
}


class WorldError(Exception):
    def __init__(self, tool, payload):
        super().__init__(f"{tool}: {payload}")
        self.tool, self.payload = tool, payload

    @property
    def code(self) -> str:
        p = self.payload
        if not isinstance(p, dict):
            return ""
        if isinstance(p.get("error"), dict):
            p = p["error"]
        return str(p.get("code") or "")


class RunEnded(WorldError):
    """The world says the run is over. Nothing more can or should be done."""


def unwrap(out):
    """Sim Hours wraps replies: {ok, data, error, grade}; services add {status, replayed, response}."""
    if isinstance(out, dict) and "ok" in out and ("data" in out or "error" in out):
        if out.get("ok") is False:
            return False, out.get("error") or out
        out = out.get("data")
    if isinstance(out, dict) and "response" in out and "status" in out:
        st = str(out.get("status") or "").lower()
        if st and st not in ("ok", "success", "done"):
            # the service itself failed: {"status": "unavailable", "response": {"error": "service_unavailable"}}
            return False, {"status": st, **(out["response"] if isinstance(out["response"], dict) else {"detail": out["response"]})}
        out = out["response"]
    return True, out


class World:
    def __init__(self, url: str, token: str, log_dir: str = "logs", label: str = "app"):
        self.url, self.token, self.label = url, token, label
        self.schemas: Optional[Dict[str, dict]] = None
        self.sem = asyncio.Semaphore(int(os.environ.get("WORLD_CONCURRENCY", "12")))
        self.ask_sem = asyncio.Semaphore(1)       # Sim Hours answers questions to people one at a time, about 20 s each
        os.makedirs(log_dir, exist_ok=True)
        self.log_path = os.path.join(log_dir, "world_calls.jsonl")

    # ---------------------------------------------------------------- persistent session
    # One MCP session per world, opened once and kept: a fresh session per call costs three round
    # trips (connect, initialize, call), which over a slow link pushed tickets past their budget.
    # The session lives in its own task (its context managers must close where they opened);
    # calls from any task share it, and a broken session is replaced on the next call.
    async def _session(self):
        if getattr(self, "_sess", None) is not None and not self._sess_task.done():
            return self._sess
        if getattr(self, "_opening", None) is None or self._opening.done():
            self._opening = asyncio.get_running_loop().create_future()
            self._sess_task = asyncio.create_task(self._hold_session(self._opening))
        return await asyncio.shield(self._opening)

    async def _hold_session(self, ready):
        try:
            async with self._client() as (r, w, _):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    self._sess, self._sess_closed = s, asyncio.Event()
                    ready.set_result(s)
                    await self._sess_closed.wait()
        except BaseException as e:
            if not ready.done():
                ready.set_exception(e if isinstance(e, Exception) else RuntimeError(repr(e)))
        finally:
            self._sess = None

    def _drop_session(self):
        ev = getattr(self, "_sess_closed", None)
        self._sess = None
        if ev is not None:
            ev.set()

    async def _call_once(self, tool, mapped):
        if os.environ.get("WORLD_SESSION_PER_CALL") == "1":
            async with self._client() as (r, w, _):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    return await s.call_tool(tool, mapped)
        s = await self._session()
        try:
            limit = float(os.environ.get("WORLD_CALL_TIMEOUT_S", "45")) * (2 if tool == "ask_person" else 1)
            return await asyncio.wait_for(s.call_tool(tool, mapped), limit)
        except Exception:
            self._drop_session()          # transport trouble: the next attempt opens a new session
            raise

    @asynccontextmanager
    async def _client(self):
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {self.token}"}) as http:
            async with streamable_http_client(self.url, http_client=http) as streams:
                yield streams[0], streams[1], None

    async def list_tools(self) -> Dict[str, dict]:
        if self.schemas is None:
            async with self._client() as (r, w, _):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    tools = (await s.list_tools()).tools
            self.schemas = {t.name: (getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}) for t in tools}
            self._log({"kind": "tools", "tools": {k: v for k, v in self.schemas.items()}})
        return self.schemas

    def map_args(self, tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
        props = (self.schemas or {}).get(tool, {}).get("properties")
        if not props:
            return {k: v for k, v in args.items() if v is not None}
        out = {}
        for k, v in args.items():
            if v is None:
                continue
            if k in props:
                out[k] = v
                continue
            for alt in ALIASES.get(k, []):
                if alt in props and alt not in out:
                    out[alt] = v
                    break
            else:
                log.debug("dropping arg %s for %s (schema has %s)", k, tool, list(props))
        return out

    def resolve(self, tool: str) -> Optional[str]:
        """The world's own name for a tool we want, or None if it has nothing like it."""
        names = self.schemas or {}
        for cand in [tool] + TOOL_ALIASES.get(tool, []):
            if cand in names:
                return cand
        return None

    def has(self, tool: str) -> bool:
        return self.resolve(tool) is not None

    async def call(self, tool: str, attempts: int = 6, optional: bool = False, **args) -> Any:
        await self.list_tools()
        real = self.resolve(tool)
        if real is None:
            self._log({"tool": tool, "ok": False, "skipped": "world has no such tool", "optional": optional})
            if optional:
                return None
            raise WorldError(tool, {"code": "unknown_tool", "message": f"world has no {tool}"})
        tool = real
        mapped = self.map_args(tool, args)
        delay = 0.5
        for i in range(attempts):
            t0 = time.time()
            try:
                async with (self.ask_sem if tool == "ask_person" else self.sem):
                    t0 = time.time()
                    res = await self._call_once(tool, mapped)
                raw = _parse(res)
                ok, out = unwrap(raw)
                ok = ok and not _is_err(res)
                self._log({"tool": tool, "args": mapped, "ok": ok, "out": raw,
                           "ms": int((time.time() - t0) * 1000), "attempt": i})
                if not ok:
                    if "run_ended" in str(out):
                        raise RunEnded(tool, out)
                    if any(m in str(out).lower() for m in RETRYABLE) and i < attempts - 1:
                        await asyncio.sleep(delay); delay = min(delay * 2, 8); continue
                    raise WorldError(tool, out)
                return out
            except WorldError:
                raise
            except Exception as e:  # network / 503 at transport level
                self._log({"tool": tool, "args": mapped, "ok": False, "exc": repr(e), "attempt": i})
                if i == attempts - 1:
                    raise WorldError(tool, repr(e))
                await asyncio.sleep(delay); delay = min(delay * 2, 8)

    def _log(self, rec):
        rec.update(at=time.time(), world=self.label)
        with open(self.log_path, "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")


def _is_err(res) -> bool:
    return bool(getattr(res, "is_error", None) or getattr(res, "isError", None))
