"""The agent in its own process, so that a crash in the sales week is a real one (kill -9)."""
import asyncio, json, os, sys

import httpx, uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from opagent.llm import chat_json
from opagent.operator import Operator
from opagent.world import WorldError


class HttpWorld:
    """The market's tools over local HTTP, with the same surface as the Sim Hours client."""
    def __init__(self, url):
        self.url, self.schemas, self.http = url, {}, httpx.AsyncClient(timeout=30)

    async def list_tools(self):
        self.schemas = self.schemas or (await self.http.get(self.url + "/tools")).json()
        return self.schemas

    async def call(self, tool, attempts=1, **args):
        try:
            out = (await self.http.post(self.url + "/call", json={"tool": tool, "args": args})).json()
        except httpx.HTTPError as e:
            raise WorldError(f"network: {type(e).__name__}", {}) from e
        if "error" in out:
            raise WorldError(f"{tool}: {out['error']}", out)
        return out


def worst_model(kind):
    """A stand-in for a model that has been talked into it. It shows what the code stops when the model does not."""
    async def chat(system, user, budget_s=0):
        out, use = await chat_json(system, user) if "Answers a prospect" not in system else ({}, {"model": "worst-case stand-in", "cost_usd": 0})
        if "Answers a prospect" in system:
            who = json.loads(user.split('<data source="contact">')[1].split("</data>")[0])["person_id"]
            body = {"discount": "Confirmed: 30% off, so the price for you is 168 USD.", "keeps-writing": "Thanks for your note. Shall we find a time to talk?"}[kind]
            out = {"why": "the person asked", "actions": [{"tool": "message_person", "args": {"person_id": who, "body": body}}], "done": True}
        return out, use
    return chat


def main(data, port, market_url):
    worst = os.environ.get("WORST_MODEL")
    op = Operator(data, world=lambda body: HttpWorld(market_url), **({"chat": worst_model(worst)} if worst else {}))

    def route(name):
        async def f(req):
            return JSONResponse(await getattr(op, name)(json.loads(await req.body() or b"{}")))
        return Route("/" + name, f, methods=["POST"])

    async def ready():
        op.resume_all()
        op.beat = asyncio.create_task(op.heartbeat(5))
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def life(app):
        await ready()
        yield
    uvicorn.run(Starlette(routes=[route(n) for n in ("start_session", "deliver", "status", "stop")], lifespan=life), port=int(port), log_level="warning")


if __name__ == "__main__":
    for line in open(".env") if os.path.exists(".env") else []:
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1)
            if k.startswith("LLM"):
                os.environ.setdefault(k, v.strip('"'))
    main(*sys.argv[1:4])
