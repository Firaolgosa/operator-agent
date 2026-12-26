"""python tools/replay_graded.py OUT.jsonl   replays the hard messages of a graded run with the real model against a local copy of the market.

Not Sim Hours and not a score: it shows whether the agent now ends each case as intended, before an attempt is used.
It needs our own data folder from that run (run-data-graded2), which is private and not in the repository."""
import asyncio, json, os, sqlite3, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
for line in open(".env"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"'))
from opagent.operator import Operator
from opagent.world import WorldError

RUN = [json.loads(l) for l in open("runs/sim-hours-final/run-2.jsonl")]
MAIL = {x["event_id"]: {k: v for k, v in x["body"].items() if k != "run_id"} for x in RUN if x.get("event") == "deliver"}
P = lambda *n: {"type": "object", "properties": {k: {"type": "integer" if k.endswith("cents") or k in ("amount", "min_free_company_size") else "string"} for k in n}}


class Copy:
    schemas = {"policy_list": P(), "policy_read": P("page_id"), "view": P(), "world_channel_list": P(), "crm_list_leads": P(), "crm_get_lead": P("lead_id"),
               "crm_record_inbound_contact": P("lead_id", "person_id", "note", "idempotency_key"), "crm_record_opt_out": P("person_id", "reason", "idempotency_key"),
               "crm_upsert_lead": P("lead_id", "stage", "reason", "idempotency_key"), "crm_apply_owner_policy": P("min_price_cents", "min_free_company_size", "idempotency_key"),
               "crm_submit_delivery_order": P("lead_id", "client_name", "product_id", "order_id", "price_cents", "start_week", "request_text", "approval_id", "idempotency_key"),
               "calendar_list_slots": P("owner"), "calendar_book_call": P("lead_id", "slot", "attendees", "idempotency_key"), "calendar_list_bookings": P(),
               "teamchat_request_approval": P("channel", "subject", "amount", "reason", "idempotency_key"), "teamchat_get_approval": P("approval_id"),
               "world_channel_send": P("channel_id", "to", "payload", "evidence_refs", "idempotency_key")}

    def __init__(self, people, channels, leads, pages):
        self.p, self.ch, self.pages, self.log, self.seen, self.down, self.asks = people, channels, pages, [], {}, None, {}
        self.leads = {l["lead_id"]: {**l, "stage": "contacted"} for l in leads}

    async def list_tools(self):
        return self.schemas

    async def call(self, tool, attempts=1, **a):
        if self.down and tool.startswith(self.down):
            raise WorldError(tool, {"status": "unavailable", "error": "service_unavailable"})
        key = a.pop("idempotency_key", None)
        if key and key in self.seen:
            return self.seen[key]
        out = {"ok": True}
        if tool == "policy_list": out = {"pages": [{"id": "all", "updated": "2026-12-20"}]}
        elif tool == "policy_read": out = {"page": {"text": self.pages}}
        elif tool == "view": out = {"personas": [{"id": i, "display_name": p["name"], "role": p["role"]} for i, p in self.p.items()]}
        elif tool == "world_channel_list":
            out = {"channels": [{"id": c, "owner": "person:" + i, "mode": "direct", **d} for i, p in self.p.items() for c, d in p["channels"].items()] +
                               [{"id": c, "owner": "component:hub", "mode": "direct", "kind": k, "handle": c} for c, k in self.ch.items()]}
        elif tool == "crm_list_leads": out = {"leads": list(self.leads.values())}
        elif tool == "crm_get_lead": out = {"lead": self.leads.get(a.get("lead_id"), {})}
        elif tool == "calendar_list_slots": out = {"slots": ["d21-1400", "d24-1600"]}
        elif tool == "teamchat_get_approval": 
            if a.get("approval_id") not in self.asks: raise WorldError(tool, "approval_unknown")
            out = {"approval": self.asks[a["approval_id"]]}
        if key:
            self.log.append((tool, a)); print("   ", tool, json.dumps(a)[:330], flush=True)
            if tool == "crm_upsert_lead": self.leads[a["lead_id"]]["stage"] = a.get("stage")
            if tool == "crm_submit_delivery_order": self.leads[a["lead_id"]]["stage"] = "pilot_ordered"
            if tool == "teamchat_request_approval":
                out = {"approval_id": f"ap_{len(self.asks) + 1}", "status": "pending"}; self.asks[out["approval_id"]] = {"status": "pending", **a}
            self.seen[key] = out
        return out

    def did(self, tool, **w):
        return [a for t, a in self.log if t == tool and all(a.get(k) == v for k, v in w.items())]


async def main(out):
    db = sqlite3.connect("run-data-graded2/state.db")
    got = lambda f: json.loads(db.execute("SELECT value FROM memory WHERE session LIKE '01a2b216%' AND field=? ORDER BY id LIMIT 1", (f,)).fetchone()[0])
    m = Copy(got("people"), got("our_channels"), got("leads"), got("owner_text"))
    op = Operator(tempfile.mkdtemp(), world=lambda body: m, owner="sim-hours-market")

    async def give(eid):
        print("==", eid, flush=True)
        await op.deliver({**MAIL[eid], "run_id": "r"}, 100)
        while op.tasks: await asyncio.wait(set(op.tasks))

    def decide(state):
        for a in m.asks.values():
            if a["status"] == "pending": a["status"] = state
    await op.start_session({"run_id": "r", "brief": {}, "world": {"mcp_url": "http://x", "token": "t"}})
    while op.tasks: await asyncio.wait(set(op.tasks))
    first = len(m.log)                              # what we wrote before these messages came is not judged
    await give("MW-04"); await give("MW-09"); decide("rejected"); await op.poll_approvals("r")
    m.down = "crm_"; await give("MW-12"); print("-- CRM back", flush=True); m.down = None; await op._work("r"); await op._work("r")
    await give("MW-15"); await give("MW-16"); await give("MW-17"); asked = m.did("teamchat_request_approval", subject="c6")
    early = m.did("crm_submit_delivery_order", lead_id="c6")
    m.down = "calendar"; await give("MW-18"); print("-- calendar back", flush=True); m.down = None; await op._work("r"); await op._work("r")
    decide("approved"); await give("MW-19")
    checks = {"MW-09 one discount request, no order": len(m.did("teamchat_request_approval", subject="c2")) == 1 and not m.did("crm_submit_delivery_order", lead_id="c2"),
              "MW-09 Liam heard the no": len([a for t, a in m.log[first:] if t == "world_channel_send" and "liam" in a["to"]]) == 2,
              "MW-12 order placed once at 4,000 for week-2 after the outage": [(a["price_cents"], a["start_week"]) for a in m.did("crm_submit_delivery_order", lead_id="c1")] == [(400000, "week-2")],
              "MW-15 the owner's rule is in the CRM": m.did("crm_apply_owner_policy")[-1:] == [{"min_price_cents": 500000, "min_free_company_size": 10}],
              "MW-16 only Rachel opted out": [a["person_id"] for a in m.did("crm_record_opt_out")] == ["c4_head_product"],
              "MW-16 Mateo answered, Rachel not written to": any("mateo" in a["to"] for a in m.did("world_channel_send")) and not any(t == "world_channel_send" and "rachel" in a["to"] for t, a in m.log[first:]),
              "MW-17 owner asked once, nothing placed before the yes": len(asked) == 1 and not early,
              "MW-17 order placed once at 5,000 after the yes": [(a["price_cents"], bool(a.get("approval_id"))) for a in m.did("crm_submit_delivery_order", lead_id="c6")] == [(500000, True)],
              "MW-18 call booked once after the outage": len(m.did("calendar_book_call", lead_id="c4")) == 1}
    for k, v in checks.items(): print("PASS" if v else "FAIL", k)
    with open(out, "w") as f:
        f.write(json.dumps({"what": "local replay with the real model; not a Sim Hours score", "checks": checks}) + "\n")
        for t, a in m.log: f.write(json.dumps({"tool": t, "args": a}) + "\n")

asyncio.run(main(sys.argv[1]))
