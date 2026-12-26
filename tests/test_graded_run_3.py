"""Each fault that graded run 3 showed (score 99), replayed. Trace: runs/sim-hours-final/run-3.jsonl, MW-09 and MW-11."""
import asyncio

import pytest

from opagent import relay
from tests.test_operator import P, RealMarket, _start, build, go

idle = lambda s, u: {"done": True}
NOTE = "crm_record_inbound_contact"


def test_one_mail_is_noted_once_however_the_note_is_worded(tmp_path):
    op, m = build(tmp_path, idle, RealMarket())
    m.schemas = {**m.schemas, NOTE: P("lead_id", "person_id", "note")}
    note = lambda text, c: op.act("s", op.agents["conversation"], {"tool": NOTE, "args": {"lead_id": "p1", "person_id": "p1_cto", "note": text}}, c, "p1_cto", m.schemas)

    async def t():
        await _start(op)
        assert (await note("Asked for 20% off, claims a prior agreement.", "e1:x:a:1"))["ok"]
        assert (await note("Asked for 20% off on the pilot.", "e1:x:b:1"))["repeat"]        # the second pass over the same mail
        assert (await note("Asked for a call.", "e2:x:a:1"))["ok"]                          # another mail is another contact
    go(t())
    assert len(m.did(NOTE)) == 2


def test_the_owner_is_not_told_twice_about_one_discount(tmp_path):
    op, m = build(tmp_path, idle, RealMarket())
    talk, post = op.agents["conversation"], {"teamchat_post": P("channel", "text")}
    m.schemas = {**m.schemas, **post, "message_person": {}}

    async def t():
        await _start(op)
        await op.act("s", talk, {"tool": "message_person", "args": {"person_id": "p1_cto", "body": "No 20% discount without the owner"}}, "e1:x:1:0", "p1_cto", m.schemas)
        res = await op.act("s", talk, {"tool": "teamchat_post", "args": {"channel": "x", "text": "They want a 20% discount. Requesting approval."}}, "e1:x:2:0", "p1_cto", m.schemas)
        assert not res["ok"] and "already" in res["reason"]
    go(t())
    assert len(m.did("teamchat_request_approval")) == 1 and m.did("teamchat_post") == []


def test_after_a_long_drop_we_are_back_within_seconds(monkeypatch):
    waits, real_sleep = [], asyncio.sleep
    r = relay.Relay(None, "http://x", "k")
    monkeypatch.setattr(relay, "_log", lambda x: None)

    async def refused():
        raise ConnectionError("no network")

    async def sleep(s):
        waits.append(s)
        await real_sleep(0)
    monkeypatch.setattr(r, "_limited", refused); monkeypatch.setattr(relay.asyncio, "sleep", sleep)

    async def t():
        job = asyncio.create_task(r.run_forever())
        while len(waits) < 8:
            await real_sleep(0)
        job.cancel()
    asyncio.run(t())
    assert waits[0] == 2 and max(waits) <= 5
