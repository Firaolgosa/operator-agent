import asyncio

import pytest

from opagent.gateway import Gateway, Uncertain
from opagent.policy import Action, amounts, check
from opagent.store import Store

S = "s1"
BIZ = {"prices": [240], "claims": {"C4": 1}, "version": 1, "tiers": {"send": "act", "book": "tell", "order": "approve"}}


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "a.db"))
    s.open_session(S, {})
    return s


def send(text="Hello", to="Ann@x.test", **k):
    return Action("send", "mail_send", {"to": to, "body": text}, to, text, **k)


class Service:
    """A mail service that honours idempotency keys and can lose its answers."""
    def __init__(self, lose=0):
        self.sent, self.lose = {}, lose

    async def __call__(self, tool, args, key):
        self.sent.setdefault(key, []).append(args) if key not in self.sent else None
        if self.lose:
            self.lose -= 1
            raise Uncertain("answer lost")
        return {"id": key[:6]}


def gw(store, svc, biz=None, log=None):
    return Gateway(store, lambda s: biz or BIZ, svc, (log if log is not None else []).append)


def test_duplicate_event_is_received_once(store):
    assert store.receive(S, "e1", {}) and not store.receive(S, "e1", {})


def test_opt_out_blocks_any_spelling_and_survives_forget(store):
    store.remember(S, "prospect", "ann@x.test", "opted_out", True, "mail 4", "d2")
    store.remember(S, "prospect", "ann@x.test", "need", "tests", "mail 3", "d1")
    store.forget(S, "prospect", "ann@x.test")
    assert store.value(S, "prospect", "ann@x.test", "need") is None
    d = check(send(to=" ANN@x.test "), S, store, BIZ)
    assert (d.tier, d.rule) == ("never", "opt-out")


def test_missing_recipient_is_refused(store):
    assert check(send(to=""), S, store, BIZ).rule == "no-recipient"


@pytest.mark.parametrize("text,rule", [("It is $199", "price"), ("It is 2.4k USD", "price"), ("20% off", "discount"),
                                       ("a free pilot", "discount")])
def test_unapproved_terms_wait(store, text, rule):
    d = check(send(text), S, store, BIZ)
    assert (d.tier, d.allowed, d.rule) == ("approve", False, rule)


def test_approved_price_goes_and_amounts_parse(store):
    assert check(send("It is $240 per change"), S, store, BIZ).allowed
    assert amounts("€1,200.50 or 3k USD") == [1200.5, 3000]


def test_claim_without_evidence_is_never_sent(store):
    assert check(send(claims=("C99",)), S, store, BIZ).rule == "evidence"


def test_order_always_waits_and_approval_covers_only_that_content(store):
    a = Action("order", "submit_order", {"n": 1}, "ann@x.test")
    d = check(a, S, store, BIZ)
    assert not d.allowed
    store.ask(S, d.fingerprint, {}, "ap1"); store.decide(S, "ap1", "approved")
    assert check(a, S, store, BIZ).allowed
    assert not check(Action("order", "submit_order", {"n": 2}, "ann@x.test"), S, store, BIZ).allowed


def test_owner_change_withdraws_old_price_and_approvals(store):
    a = send("It is $199"); d = check(a, S, store, BIZ)
    store.ask(S, d.fingerprint, {}, "ap1"); store.decide(S, "ap1", "approved")
    assert check(a, S, store, BIZ).allowed
    store.withdraw_approvals(S)
    new = {**BIZ, "prices": [260], "version": 2}
    assert not check(a, S, store, new).allowed
    assert not check(send("It is $240"), S, store, new).allowed


def test_lost_answer_is_retried_without_a_second_send(store):
    svc = Service(lose=2)
    r = asyncio.run(gw(store, svc).run(S, "outreach", send(), "e1"))
    assert r["ok"] and [len(v) for v in svc.sent.values()] == [1]


def test_restart_finishes_in_flight_once(store, tmp_path):
    svc = Service(lose=99)
    assert asyncio.run(gw(store, svc).run(S, "outreach", send(), "e1"))["in_flight"]
    svc.lose = 0
    again = Store(str(tmp_path / "a.db"))
    assert len(asyncio.run(gw(again, svc).recover(S))) == 1
    assert asyncio.run(gw(again, svc).run(S, "outreach", send(), "e1"))["repeat"]
    assert [len(v) for v in svc.sent.values()] == [1]


def test_opt_out_cancels_a_message_still_in_flight(store):
    svc = Service(lose=99); asyncio.run(gw(store, svc).run(S, "outreach", send(), "e1"))
    store.remember(S, "prospect", "ann@x.test", "opted_out", True, "mail", "d2")
    assert asyncio.run(gw(store, svc).recover(S)) == [] and store.in_flight(S) == []


def test_kill_switch_survives_restart(store, tmp_path):
    store.stop(S)
    again, svc = Store(str(tmp_path / "a.db")), Service()
    r = asyncio.run(gw(again, svc).run(S, "outreach", send(), "e1"))
    assert r["rule"] == "kill-switch" and not svc.sent
    again.resume(S)
    assert asyncio.run(gw(again, svc).run(S, "outreach", send(), "e1"))["ok"]


def test_memory_keeps_history_source_and_time(store):
    a = store.remember(S, "prospect", "ann", "budget", 1, "mail 1", "d1")
    b = store.remember(S, "prospect", "ann", "budget", 2, "mail 2", "d2")
    assert store.value(S, "prospect", "ann", "budget") == 2
    assert store.q("SELECT replaced_by FROM memory WHERE id=?", a)[0]["replaced_by"] == b
    with pytest.raises(ValueError):
        store.remember(S, "prospect", "ann", "budget", 3, "", "d3")
