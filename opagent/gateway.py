"""The only way an agent changes anything: policy, then recorded intent, then the call, then the outcome."""
import json

from .policy import LOOSE, check
from .store import digest


class Uncertain(Exception):
    """The call may or may not have run (timeout, lost answer)."""


class Gateway:
    def __init__(self, store, business, call, trace, attempts=4):
        # call(tool, args, key) -> result; raises Uncertain if the outcome is unknown
        self.store, self.business, self.call, self.trace, self.attempts = store, business, call, trace, attempts

    async def run(self, session, agent, action, cause):
        """cause names the work item, so a replay of it maps to the same key."""
        d = check(action, session, self.store, self.business(session))
        key = digest(session, cause, action.kind, action.tool, {k: v for k, v in action.args.items() if k not in LOOSE})
        row = {"session": session, "agent": agent, "cause": cause, "tool": action.tool, "kind": action.kind,
               "tier": d.tier, "rule": d.rule, "reason": d.reason, "key": key}
        if not d.allowed:
            if d.tier == "approve":
                self.store.ask(session, d.fingerprint, {"tool": action.tool, "args": action.args, "why": d.reason})
            self.trace({**row, "outcome": "waiting" if d.tier == "approve" else "refused"})
            return {"ok": False, "waiting": d.tier == "approve", "rule": d.rule, "reason": d.reason, "fingerprint": d.fingerprint}
        if action.kind == "read":
            out = await self._try(session, action.tool, action.args, key)
            self.trace({**row, "outcome": "ok"})
            return {"ok": True, "result": out}
        if not self.store.intend(key, session, agent, action.tool, action.args, action.subject, d.tier):
            old = self.store.action(key)
            if old["state"] == "done":
                self.trace({**row, "outcome": "already done"})
                return {"ok": True, "repeat": True, "result": json.loads(old["result"])}
        return await self._finish(session, key, action.tool, action.args, row)

    async def recover(self, session):
        """After a restart: finish recorded intents with the same key, so the service can drop a repeat."""
        done = []
        for a in self.store.in_flight(session):
            row = {"session": session, "agent": a["agent"], "cause": "restart", "tool": a["tool"], "tier": a["tier"], "key": a["key"]}
            subject = (a["subject"] or "").strip().lower()
            if subject and self.store.value(session, "prospect", subject, "opted_out", False):
                self.store.settle(a["key"], "cancelled", "opted out before the retry")
                self.trace({**row, "outcome": "cancelled"})
                continue
            done.append(await self._finish(session, a["key"], a["tool"], json.loads(a["args"]), row))
        return done

    async def _finish(self, session, key, tool, args, row):
        try:
            out = await self._try(session, tool, args, key)
        except Uncertain as e:
            if tool == "ask_person":                # a lost question changes nothing: never repeat it behind everyone's back
                self.store.settle(key, "failed", str(e))
                self.trace({**row, "outcome": "failed", "error": str(e)})
                return {"ok": False, "reason": str(e)}
            self.trace({**row, "outcome": "in flight", "error": str(e)})
            return {"ok": False, "in_flight": True, "reason": str(e)}
        except Exception as e:
            self.store.settle(key, "failed", str(e))
            self.trace({**row, "outcome": "failed", "error": str(e)})
            return {"ok": False, "reason": str(e)}
        self.store.settle(key, "done", out)
        self.trace({**row, "outcome": "done"})
        return {"ok": True, "result": out}

    async def _try(self, session, tool, args, key):
        last = None
        for _ in range(1 if tool == "ask_person" else self.attempts):
            if self.store.stopped(session):
                raise Uncertain("stopped by the owner")
            try:
                return await self.call(tool, args, key)
            except Uncertain as e:
                last = e
        raise last
