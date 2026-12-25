import asyncio

import pytest

from opagent import relay


@pytest.mark.parametrize("stubborn", [False, True])
def test_a_connection_that_hangs_while_opening_is_given_up(monkeypatch, tmp_path, stubborn):
    monkeypatch.setattr(relay, "OPEN_S", 0.05); monkeypatch.setattr(relay, "CHECK_S", 0.01); monkeypatch.setattr(relay, "_log", lambda x: None)
    tries, real_sleep, real_wait = [], asyncio.sleep, asyncio.wait
    r = relay.Relay(None, "http://x", "k")

    async def hang():
        tries.append(1)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            if stubborn:                        # a connection that will not even close
                await real_sleep(0.5)
            raise
    monkeypatch.setattr(r, "_connection", hang)
    monkeypatch.setattr(relay.asyncio, "sleep", lambda s: real_sleep(0))
    monkeypatch.setattr(relay.asyncio, "wait", lambda ts, timeout=None: real_wait(ts, timeout=min(timeout, 0.05)))

    async def t():
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(r.run_forever(), 0.6)
    asyncio.run(t())
    assert len(tries) >= 3


def test_deliver_is_told_how_long_the_caller_will_wait():
    got = []

    class Op:
        async def deliver(self, a, wait_s=None):
            got.append(wait_s)
            return {}
    r, now = relay.Relay(Op(), "http://x", "k"), relay.time.time()
    call = {"tool": "deliver", "args": {"event_id": "e"}}
    asyncio.run(r.dispatch("call", {**call, "deadline_ms": (now + 60) * 1000}))
    asyncio.run(r.dispatch("call", call))
    assert 53 < got[0] <= 55 and got[1] is None
