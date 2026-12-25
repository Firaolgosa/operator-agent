"""One JSON answer from any OpenAI-compatible chat service, with a fallback model and a cost record."""
import asyncio, fcntl, json, os, re, tempfile, time
from contextlib import asynccontextmanager

import httpx

# USD per million tokens in, out; used only when the service returns no cost. flash-lite is checked against OpenRouter's charges for the same model.
PRICES = {"3.5-flash-lite": (.30, 2.50), "gpt-4.1-mini": (.40, 1.60), "gpt-4o-mini": (.15, .60), "gpt-5-mini": (.25, 2.0)}


_clients = {}
_resting = {}                # model -> when to ask it again, after it said its daily allowance is used up
REST_S = 1800


@asynccontextmanager
async def _shared():
    """One kept-open connection pool per event loop. A new client per call meant a new name lookup and handshake every time."""
    loop = asyncio.get_running_loop()
    if loop not in _clients:
        _clients.clear()
        _clients[loop] = httpx.AsyncClient(timeout=40, limits=httpx.Limits(max_connections=4, max_keepalive_connections=2, keepalive_expiry=120))
    yield _clients[loop]


async def _pace():
    """LLM_RPM calls a minute at most, counted across every process on this machine. Returns the seconds waited."""
    limit, waited = int(os.environ.get("LLM_RPM") or 0), 0
    while limit:
        with open(os.path.join(tempfile.gettempdir(), "operator-agent-calls.json"), "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            now, text = time.time(), f.read()
            calls = [t for t in json.loads(text or "[]") if now - 60 < t <= now]
            if len(calls) < limit:
                f.seek(0); f.truncate(); f.write(json.dumps(calls + [now]))
                return waited
            pause = calls[0] + 60 - now + .1
        waited += pause
        await asyncio.sleep(pause)
    return waited


async def chat_json(system, user, budget_s=60):
    base, key = os.environ.get("LLM_BASE_URL", "").rstrip("/"), os.environ.get("LLM_API_KEY")
    models = [m for m in (os.environ.get("LLM_MODEL"), os.environ.get("LLM_FALLBACK_MODEL")) if m]
    if not (base and key and models):
        raise RuntimeError("model settings are missing in .env")
    rested = [m for m in models if _resting.get(m, 0) <= time.time()]
    end, i, tries, last = time.time() + budget_s, 0, 0, "" if not rested or rested == models else "daily limit"
    models = rested or models
    async with _shared() as c:
        while time.time() < end:
            end += await _pace()                    # waiting for our turn is not the service being slow
            model, t0 = models[i % len(models)], time.time()
            try:
                r = await c.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json={
                    "model": model, "temperature": 0, "max_tokens": 4000, "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
                if r.status_code == 402:
                    raise RuntimeError("the model budget is used up (HTTP 402); waiting for more")
                if r.status_code in (401, 403):
                    raise RuntimeError(f"the model service refused the key (HTTP {r.status_code})")
                r.raise_for_status()
                d = r.json()
                u = d.get("usage") or {}
                ti, to = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
                price = next((p for k, p in PRICES.items() if k in model), None)
                cost = u.get("cost", (ti * price[0] + to * price[1]) / 1e6 if price else None)   # None: unknown, never 0
                out = json.loads(re.search(r"\{.*\}", d["choices"][0]["message"]["content"], re.S).group(0))
                return out, {"model": model, "tokens_in": ti, "tokens_out": to, "cost_usd": cost, "ms": int((time.time() - t0) * 1000), **({"retried_after": last} if last else {})}
            except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError) as e:
                last = type(e).__name__ + (f" {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else "")
                tries += 1
                if isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429 and "PerDay" in e.response.text:
                    _resting[model] = time.time() + REST_S
                i += not isinstance(e, httpx.TransportError)      # a lost connection is not the model's fault: ask the same one again
                wait = e.response.headers.get("retry-after", "") if isinstance(e, httpx.HTTPStatusError) else ""
                if isinstance(e, httpx.TransportError) or i % len(models) == 0:      # another model is still untried: ask it now
                    await asyncio.sleep(min(int(wait) if wait.isdigit() else 2 ** tries, 15))
    raise RuntimeError(f"no usable model answer: {last}")
