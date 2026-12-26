"""Each fault that graded run 1 showed (score 70), replayed. Trace: runs/sim-hours-final/run-1.jsonl."""
import asyncio

import pytest

from opagent import relay
from opagent.world import WorldError
from tests.test_operator import P, RealMarket, TwoPeople, _start, build, go, inbound, settle

ASKS = {"tool": "crm_submit_delivery_order", "args": {"order_id": "p1-a", "lead_id": "p1", "price_cents": 24000}}
idle = lambda s, u: {"done": True}


def test_a_message_is_worked_even_if_the_receipt_got_no_answer(monkeypatch):
    monkeypatch.setattr(relay, "_log", lambda x: None)
    r, worked, sent = relay.Relay(None, "http://x", "k"), [], []

    async def call(tool, args):
        raise relay.RelayStalled("timed out")

    async def dispatch(kind, item):
        worked.append(item["message_id"]); return {}

    async def send(mid, reply):
        sent.append(mid)
    monkeypatch.setattr(r, "call", call); monkeypatch.setattr(r, "dispatch", dispatch); monkeypatch.setattr(r, "send_reply", send)
    asyncio.run(r.handle({"message_id": "m1", "kind": "call"}))
    assert worked == sent == ["m1"]


def test_a_customer_does_not_wait_for_all_our_questions(tmp_path, monkeypatch):
    monkeypatch.setenv("ASK_S", "0")
    m = RealMarket(); m.schemas = {**m.schemas, "ask_person": P("persona_id", "question")}
    real, log, busy = m.call, [], [0]

    async def call(tool, attempts=1, **a):
        if tool == "ask_person":
            assert busy[0] == 0; busy[0] = 1        # never two at once
            await asyncio.sleep(0.03); busy[0] = 0
            log.append("asked"); return {"reply": f"answer {len(log)}"}
        return await real(tool, **a)
    m.call = call

    def script(s, u):
        if "Answers a prospect" in s:
            log.append("customer")
        return idle(s, u)
    op, _ = build(tmp_path, script, m)

    async def t():
        await op.start_session({"session_id": "s", "brief": "Price is 240 USD", "world": {"mcp_url": "http://x", "token": "t"}})
        await op.deliver(inbound("e1", "What does it cost?")); await settle(op)
    go(t())
    assert log.index("customer") <= 1 and log.count("asked") == 8


def test_an_unanswered_question_is_not_repeated_behind_our_back(tmp_path):
    m = RealMarket(); m.schemas = {**m.schemas, "ask_person": P("persona_id", "question")}
    real, qs = m.call, []

    async def call(tool, attempts=1, **a):
        if tool == "ask_person":
            qs.append(a["question"]); raise WorldError(tool, "TimeoutError()")
        return await real(tool, **a)
    m.call = call
    op, _ = build(tmp_path, idle, m)

    async def t():
        await _start(op); await op.deliver(inbound("e1", "Hi")); await op.deliver(inbound("e2", "Hi again")); await settle(op)
    go(t())
    assert len(qs) == len(set(qs)) and op.store.in_flight("s") == []


@pytest.mark.parametrize("size,decision,orders", [(8, "approved", 1), (8, "refused", 0), (12, "pending", 1)])
def test_an_order_from_a_small_company_waits_for_the_owner(tmp_path, size, decision, orders):
    from opagent import registry
    m = RealMarket(); real = m.call

    async def call(tool, attempts=1, **a):
        return {"leads": [{"lead_id": "p1", "stage": "new", "size": size}]} if tool == "crm_list_leads" else await real(tool, **a)
    m.call = call
    op, _ = build(tmp_path, idle, m)
    op.owner = registry.owner("sim-hours-market")

    async def t():
        await _start(op)
        op.store.remember("s", "business", "offer", "owner_text", "240 USD. Under 10 people only with my approval.", "x", "x")
        assert (await op.act("s", op.agents["lead"], {"tool": "crm_apply_owner_policy", "args": {"min_free_company_size": 10}}, "o1:x:1:0", "", m.schemas))["ok"]
        await op.act("s", op.agents["pilot"], ASKS, "e1:x:1:0", "p1_cto", m.schemas)
        assert len(m.did("crm_submit_delivery_order")) == (size >= 10)
        m.decision = decision
        await op.poll_approvals("s")
    go(t())
    assert len(m.did("crm_submit_delivery_order")) == orders and len(m.did("teamchat_request_approval")) == (size < 10)


def test_an_agent_leaves_order_approvals_to_the_system_and_asks_once_for_a_discount(tmp_path):
    op, m = build(tmp_path, idle, RealMarket())
    ask = lambda subject, reason, c: op.act("s", op.agents["conversation"], {"tool": "teamchat_request_approval", "args": {"channel": "x", "subject": subject, "reason": reason}}, c, "p1_cto", m.schemas)

    async def t():
        await _start(op)
        assert not (await ask("Finch pilot", "They want to order the pilot", "e1:x:1:0"))["ok"]
        assert (await ask("Discount", "They ask for 20% off", "e2:x:1:0"))["ok"]
        assert not (await ask("Discount please", "20% off for them", "e2:x:2:0"))["ok"]
    go(t())
    assert len(m.did("teamchat_request_approval")) == 1


@pytest.mark.parametrize("decision", ["approved", "refused"])
def test_the_customer_hears_how_a_request_ended(tmp_path, decision):
    def script(s, u):
        if "Answers a prospect" in s and "owner_said" in u:
            return {"actions": [{"tool": "message_person", "args": {"person_id": "p1_cto", "body": "The owner has answered your request."}}], "done": True}
        return idle(s, u)
    op, m = build(tmp_path, script, RealMarket())

    async def t():
        await _start(op)
        await op.act("s", op.agents["conversation"], {"tool": "teamchat_request_approval", "args": {"channel": "x", "subject": "Discount", "reason": "20% off"}}, "e1:x:1:0", "p1_cto", m.schemas)
        m.decision = decision
        await op.poll_approvals("s"); await op.poll_approvals("s")
    go(t())
    assert len(m.did("world_channel_send")) == 1


def test_a_call_is_booked_once_the_calendar_is_back(tmp_path):
    m = RealMarket(); m.schemas = {**m.schemas, "calendar_list_slots": P("owner"), "calendar_book_call": P("lead_id", "slot", "attendees", "idempotency_key")}
    real, down = m.call, [True]

    async def call(tool, attempts=1, **a):
        if tool == "calendar_list_slots":
            if down[0]:
                raise WorldError(tool, {"status": "unavailable", "error": "service_unavailable"})
            return {"slots": ["d1"]}
        return await real(tool, **a)
    m.call = call

    def script(s, u):
        if "Read an answer" in s:
            return {"no_more_messages": False, "wants_call": True, "orders": False}
        if "Answers a prospect" not in s:
            return idle(s, u)
        if "it works again" in u:
            return {"actions": [{"tool": "calendar_book_call", "args": {"lead_id": "p1", "slot": "d1", "attendees": "p1_cto"}}], "done": True}
        if "calendar is down" in u:
            return {"actions": [{"tool": "message_person", "args": {"person_id": "p1_cto", "body": "I will confirm a time shortly."}}], "done": True}
        return {"actions": [{"tool": "calendar_list_slots", "args": {}}]}
    op, _ = build(tmp_path, script, m)

    async def t():
        await _start(op); await op.deliver(inbound("e1", "Can we get a slot?")); await settle(op)
        assert m.did("calendar_book_call") == [] and len(m.did("world_channel_send")) == 1
        await op._work("s"); assert m.did("calendar_book_call") == []        # still down: looked at, nobody blocked
        down[0] = False
        await op._work("s"); await op._work("s")
    go(t())
    assert len(m.did("calendar_book_call")) == 1 and op.store.open_events("s") == []


def test_nobody_approaches_a_colleague_of_someone_who_opted_out(tmp_path):
    op, m = build(tmp_path, idle, TwoPeople())
    hello = lambda c: op.act("s", op.agents["outreach"], {"tool": "message_person", "args": {"person_id": "p1_eng", "body": "Hello"}}, c, "p1_eng", {"message_person": {}})

    async def t():
        await _start(op)
        await op.deliver(inbound("e1", "Please remove me from your outreach list immediately."))
        assert "asked to be left alone" in (await hello("tick1:x:1:0"))["reason"]
    go(t())
    assert m.did("world_channel_send") == []


def test_a_second_person_does_not_start_the_lead_again(tmp_path):
    op, m = build(tmp_path, idle, TwoPeople())

    async def t():
        await _start(op); await op.deliver(inbound("e1", "Hello"))
        ev = inbound("e2", "I am the engineer"); ev["payload"]["from_person"] = "p1_eng"
        await op.deliver(ev)
    go(t())
    assert [x["stage"] for x in m.did("crm_upsert_lead")] == ["contacted"]


def test_a_customer_message_never_goes_to_the_owners_channel(tmp_path):
    m = RealMarket(); m.schemas = {**m.schemas, "teamchat_post": P("channel", "text", "idempotency_key")}
    op, _ = build(tmp_path, idle, m)
    post = lambda text, c: op.act("s", op.agents["lead"], {"tool": "teamchat_post", "args": {"channel": "owner-approvals", "text": text}}, c, "", m.schemas)

    async def t():
        await _start(op)
        op.store.remember("s", "business", "directory", "people", {"c2": {"name": "Liam Gallagher", "side": "prospect", "channels": {}}}, "x", "x")
        assert not (await post("Hi Liam, we are unable to offer a discount.", "e1:x:1:0"))["ok"]
        assert (await post("Week 1 summary: two calls booked.", "e2:x:1:0"))["ok"]
    go(t())
    assert len(m.did("teamchat_post")) == 1


def test_an_approval_request_names_the_lead_and_nothing_else(tmp_path):
    """Sim Hours staff, 26 Dec: the subject must be the lead_id exactly as the CRM shows it; details go in the reason."""
    op, m = build(tmp_path, idle, RealMarket())

    async def t():
        await _start(op)
        await op.act("s", op.agents["pilot"], ASKS, "e1:x:1:0", "p1_cto", m.schemas)                       # the request code makes
        await op.act("s", op.agents["conversation"], {"tool": "teamchat_request_approval", "args": {"channel": "x", "subject": "Approve 20% discount", "reason": "They asked."}},
                     "e2:x:1:0", "p1_cto", m.schemas)                                                       # and the one an agent makes
    go(t())
    asked = m.did("teamchat_request_approval")
    assert [a["subject"] for a in asked] == ["p1", "p1"]
    assert "crm_submit_delivery_order" in asked[0]["reason"] and asked[1]["reason"] == "Approve 20% discount. They asked."


@pytest.mark.parametrize("answer", ["rejected", "pending"])
def test_only_a_yes_is_a_yes(tmp_path, answer):
    op, m = build(tmp_path, idle, RealMarket())

    async def t():
        await _start(op)
        await op.act("s", op.agents["pilot"], ASKS, "e1:x:1:0", "p1_cto", m.schemas)
        m.decision = answer
        await op.poll_approvals("s"); await op.poll_approvals("s")
    go(t())
    assert m.did("crm_submit_delivery_order") == []


def test_we_reply_long_before_the_limit(tmp_path, monkeypatch):
    """Graded run 1 took 82 to 94 s for most replies; the limit is 120 s."""
    monkeypatch.delenv("DELIVER_WAIT_S", raising=False)
    from opagent import operator as o
    op, m = build(tmp_path, idle, RealMarket())
    clock = [1000.0]

    async def never(s):
        await asyncio.Event().wait()

    async def nap(x):
        clock[0] += 1; await real(0)
    real = asyncio.sleep
    monkeypatch.setattr(op, "_work", never); monkeypatch.setattr(o.asyncio, "sleep", nap)
    monkeypatch.setattr(o.time, "time", lambda: clock[0])

    async def t():
        began = clock[0]
        assert (await op.deliver(inbound("e1", "Hi"), 115))["status"] == "deferred"
        [x.cancel() for x in op.tasks]
        assert clock[0] - began <= 50
    go(t())
