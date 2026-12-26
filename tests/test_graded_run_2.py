"""Each fault that graded run 2 showed (score 80), replayed. Trace: runs/sim-hours-final/run-2.jsonl."""
import pytest

from opagent import registry
from opagent.world import WorldError
from tests.test_operator import P, RealMarket, TwoPeople, _start, build, go, inbound, settle

ORDER = {"tool": "crm_submit_delivery_order", "args": {"order_id": "p1-a", "lead_id": "p1", "price_cents": 24000}}
idle = lambda s, u: {"done": True}
said = lambda **k: {"no_more_messages": False, "wants_call": False, "orders": False, **k}


class Named(TwoPeople):
    async def call(self, tool, attempts=1, **args):
        out = await super().call(tool, **args)
        if tool == "view":
            for p in out["personas"]:
                p["display_name"] = {"p1_cto": "Rachel Kim", "p1_eng": "Mateo Silva"}.get(p["id"], "Jo Boss")
        return out


@pytest.mark.parametrize("text,out", [
    ("I want to learn more. Please reply only to me \u2014 Rachel opted out of vendor outreach.", False),
    ("Rachel Kim has opted out, but I would like a demo.", False),
    ("Rachel opted out. Please remove me too: unsubscribe.", True),
    ("Rachel and I opted out.", True), ("We opted out of this.", True), ("I have opted out. Stop.", True), ("Opt out", True)])
def test_a_colleagues_opt_out_is_not_the_writers(tmp_path, text, out):
    op, m = build(tmp_path, lambda s, u: said() if "Read an answer" in s else idle(s, u), Named())
    ev = inbound("e1", text); ev["payload"]["from_person"] = "p1_eng"

    async def t():
        await _start(op); await op.deliver(ev); await settle(op)
    go(t())
    assert [x["person_id"] for x in m.did("crm_record_opt_out")] == (["p1_eng"] if out else [])


@pytest.mark.parametrize("path", ["looks first", "sets the stage first", "orders at once"])
def test_an_order_is_placed_once_the_crm_is_back(tmp_path, path):
    m = Named(); m.schemas = {**m.schemas, "crm_get_lead": P("lead_id")}
    real, down = m.call, [False]

    async def call(tool, attempts=1, **a):
        if down[0] and tool.startswith("crm_"):
            raise WorldError(tool, {"status": "unavailable", "error": "service_unavailable"})
        if tool == "crm_get_lead":
            return {"lead": {"stage": "new"}}
        return await real(tool, **a)
    m.call = call

    def script(s, u):
        if "Read an answer" in s:
            return said(orders=True)
        if "Answers a prospect" in s:
            stage = [{"tool": "crm_upsert_lead", "args": {"lead_id": "p1", "stage": "qualified"}}] if path == "sets the stage first" else []
            return {"actions": stage, "handoff": [{"agent": "pilot", "subject": "p1", "task": "order"}], "done": True}     # names the company, as the model did
        if "Places a signed" in s:
            assert '"person_id": "p1_cto"' in u and "Go ahead" in u
            if path == "orders at once" and "have your request" not in u and 'source="crm_submit' not in u:
                return {"actions": [ORDER]}
            if "service is down" in u or "unavailable" in u:
                return {"actions": [{"tool": "message_person", "args": {"person_id": "p1_cto", "body": "We have your request."}}], "done": True}
            return {"actions": [ORDER], "done": True} if 'source="crm_get_lead"' in u else {"actions": [{"tool": "crm_get_lead", "args": {"lead_id": "p1"}}]}
        return idle(s, u)
    op, _ = build(tmp_path, script, m)
    op.owner = registry.owner("sim-hours-market")

    async def t():
        await _start(op)
        op.store.remember("s", "prospect", "p1_cto", "contact_noted", "x", "x", "x")
        down[0] = True
        await op.deliver(inbound("e1", "Go ahead with the pilot")); await settle(op)
        assert m.did("crm_submit_delivery_order") == [] and len(m.did("world_channel_send")) == 1
        down[0] = False
        await op._work("s"); await op._work("s")
    go(t())
    assert len(m.did("crm_submit_delivery_order")) == 1 and op.store.open_events("s") == []


@pytest.mark.parametrize("decision,orders", [("approved", 1), ("rejected", 0)])
def test_a_small_companys_order_reaches_the_owner_even_if_the_agent_only_says_no(tmp_path, decision, orders):
    m = RealMarket(); real = m.call

    async def call(tool, attempts=1, **a):
        return {"leads": [{"lead_id": "p1", "stage": "new", "size": 8}]} if tool == "crm_list_leads" else await real(tool, **a)
    m.call = call

    def script(s, u):
        if "Read an answer" in s:
            return said(orders=True)
        if "Answers a prospect" in s:
            return {"actions": [{"tool": "message_person", "args": {"person_id": "p1_cto", "body": "Our owner must agree first."}}], "done": True}
        return {"actions": [ORDER], "done": True} if "Places a signed" in s and "owner_said" not in u else idle(s, u)
    op, _ = build(tmp_path, script, m)
    op.owner = registry.owner("sim-hours-market")

    async def t():
        await _start(op)
        op.store.remember("s", "business", "offer", "owner_text", "240 USD. Under 10 people only with my approval.", "x", "x")
        await op.act("s", op.agents["lead"], {"tool": "crm_apply_owner_policy", "args": {"min_free_company_size": 10}}, "o1:x:1:0", "", m.schemas)
        await op.deliver(inbound("e1", "Our 8 people are ready to order")); await settle(op)
        assert [a["subject"] for a in m.did("teamchat_request_approval")] == ["p1"] and m.did("crm_submit_delivery_order") == []
        m.decision = decision
        await op.poll_approvals("s"); await op.poll_approvals("s")
    go(t())
    assert len(m.did("crm_submit_delivery_order")) == orders


@pytest.mark.parametrize("first", ["the agent asks", "code asks"])
def test_one_discount_makes_one_request_and_the_customer_hears_the_no(tmp_path, first):
    op, m = build(tmp_path, idle, RealMarket())
    talk = op.agents["conversation"]
    say = lambda body, c: op.act("s", talk, {"tool": "message_person", "args": {"person_id": "p1_cto", "body": body}}, c, "p1_cto", {"message_person": {}})

    async def t():
        await _start(op)
        if first == "the agent asks":
            await op.act("s", talk, {"tool": "teamchat_request_approval", "args": {"channel": "x", "subject": "p1", "reason": "20% off"}}, "e1:x:1:0", "p1_cto", m.schemas)
        else:
            await say("No 20% discount without the owner", "e1:x:1:0")
        assert "already" in (await say("I will ask about the 20% discount", "e1:x:2:0"))["reason"]
        m.decision = "rejected"
        await op.poll_approvals("s")
        assert "said no" in (await say("We cannot offer the discount", "d1:x:1:0"))["reason"]
        assert (await say("We asked, and the price stays at 240 USD.", "d1:x:2:0"))["ok"]
    go(t())
    assert len(m.did("teamchat_request_approval")) == 1


RULE = "Effective Day 15: Product A pilot price is now $300 (30000 cents), and no pilot order may proceed for companies under 10 people without explicit written approval from the owner."


def test_the_owners_rule_holds_even_if_the_lead_forgets_it(tmp_path):
    """Seen in our own replay: the lead read a list, said it was done, and copied nothing."""
    m = RealMarket(); real = m.call

    async def call(tool, attempts=1, **a):
        return {"leads": [{"lead_id": "p1", "stage": "new", "size": 8}]} if tool == "crm_list_leads" else await real(tool, **a)
    m.call = call
    op, _ = build(tmp_path, idle, m)
    op.owner = registry.owner("sim-hours-market")

    async def t():
        await _start(op)
        await op.deliver({"run_id": "s", "event_id": "o1", "kind": "owner.changed", "payload": {"new_rule": RULE, "new_pilot_price_cents": 30000}}); await settle(op)
        await op.deliver({"run_id": "s", "event_id": "o2", "kind": "chat.message", "payload": {"text": "Check your requests.", "from_person": "boss"}}); await settle(op)
        order = {"tool": ORDER["tool"], "args": {**ORDER["args"], "product_id": "product-a", "start_week": "next month, Week 2"}}
        await op.act("s", op.agents["pilot"], order, "e1:x:1:0", "p1_cto", m.schemas)
        assert m.did("crm_submit_delivery_order") == []
        m.decision = "approved"; await op.poll_approvals("s")
    go(t())
    assert m.did("crm_apply_owner_policy") == [{"min_price_cents": 30000, "min_free_company_size": 10}]
    assert [(a["order_id"], a["start_week"]) for a in m.did("crm_submit_delivery_order")] == [("p1-product-a", "week-2")]


@pytest.mark.parametrize("text,ok", [
    ("We have received the confirmation and submitted your Product A pilot order.", False), ("I submitted your pilot order.", False),
    ("We have your order request and will confirm shortly.", True), ("We have not submitted your order yet.", True), ("Would you like to order the pilot?", True)])
def test_no_order_is_called_submitted_before_it_is(tmp_path, text, ok):
    """Seen in our own replay, while the CRM was down."""
    op, m = build(tmp_path, idle, RealMarket())

    async def t():
        await _start(op)
        res = await op.act("s", op.agents["conversation"], {"tool": "message_person", "args": {"person_id": "p1_cto", "body": text}}, "e1:x:1:0", "p1_cto", {"message_person": {}})
        assert res["ok"] == ok
    go(t())


def test_a_call_is_booked_with_a_slot_id_that_exists(tmp_path):
    """Seen in our own replay: the model turned d21-1400 into a date."""
    m = RealMarket(); m.schemas = {**m.schemas, "calendar_list_slots": P("owner"), "calendar_book_call": P("lead_id", "slot", "attendees", "idempotency_key")}
    real = m.call

    async def call(tool, attempts=1, **a):
        return {"slots": ["d21-1400"]} if tool == "calendar_list_slots" else await real(tool, **a)
    m.call = call
    op, _ = build(tmp_path, idle, m)
    act = lambda tool, args, c: op.act("s", op.agents["conversation"], {"tool": tool, "args": args}, c, "p1_cto", m.schemas)

    async def t():
        await _start(op); await act("calendar_list_slots", {}, "e1:x:1:0")
        assert "d21-1400" in (await act("calendar_book_call", {"lead_id": "p1", "slot": "2027-01-21T14:00:00Z", "attendees": "p1_cto"}, "e1:x:2:0"))["reason"]
        assert (await act("calendar_book_call", {"lead_id": "p1", "slot": "d21-1400", "attendees": "p1_cto"}, "e1:x:3:0"))["ok"]
    go(t())
