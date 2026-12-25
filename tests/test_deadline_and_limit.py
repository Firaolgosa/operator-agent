import asyncio, time
from contextlib import asynccontextmanager

import httpx

from opagent import llm
from opagent.operator import Operator


def test_deliver_answers_before_the_deadline_and_the_work_goes_on(tmp_path, monkeypatch):
    async def t():
        op, done = Operator(str(tmp_path), owner="sim-hours-market"), asyncio.Event()

        async def slow(s):
            await asyncio.sleep(0.6)
            done.set()
        monkeypatch.setattr(op, "_work", slow)
        t0 = time.time()
        out = await op.deliver({"run_id": "r", "event_id": "e1", "kind": "x", "payload": {}}, 0.2)
        assert time.time() - t0 < 0.5 and out == {"event_id": "e1", "status": "deferred"}
        await asyncio.wait_for(done.wait(), 2)
    asyncio.run(t())


def test_a_model_past_its_daily_limit_is_left_alone(monkeypatch):
    asked, naps = [], []

    def answer(req):
        m = "main" if b'"main"' in req.content else "spare"
        asked.append(m)
        if m == "main":
            return httpx.Response(429, text="quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}], "usage": {}})

    @asynccontextmanager
    async def shared():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as c:
            yield c

    async def nap(s):
        naps.append(s)
    for k, v in {"LLM_BASE_URL": "http://x", "LLM_API_KEY": "k", "LLM_MODEL": "main", "LLM_FALLBACK_MODEL": "spare"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("LLM_RPM", raising=False)
    monkeypatch.setattr(llm, "_resting", {}); monkeypatch.setattr(llm, "_shared", shared); monkeypatch.setattr(llm.asyncio, "sleep", nap)
    first = asyncio.run(llm.chat_json("s", "u"))[1]
    second = asyncio.run(llm.chat_json("s", "u"))[1]
    assert asked == ["main", "spare", "spare"] and naps == []
    assert first["retried_after"] == "HTTPStatusError 429" and second["retried_after"] == "daily limit"
    llm._resting["main"] = time.time() - 1          # rested long enough: ask it again
    asyncio.run(llm.chat_json("s", "u"))
    assert asked[3:] == ["main", "spare"]
