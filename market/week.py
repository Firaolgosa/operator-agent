"""Run the simulated sales weeks: python -m market.week OUT_DIR [--only c01,c02] [--days 28] [--crash 6,31]

The market lives here and the agent in a child process. The market kills the child (kill -9) at the chosen messages,
the runner starts it again, and the agent must finish what was in flight without doing anything twice.
"""
import argparse, asyncio, json, os, shutil, signal, socket, sqlite3, subprocess, sys, time
from pathlib import Path

import httpx, uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from .market import SCHEMAS, Market

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Week:
    def __init__(self, out, market, days):
        self.out, self.m, self.days, self.child, self.log = Path(out).resolve(), market, days, None, []
        self.mp, self.ap = free_port(), free_port()
        self.agent = f"http://127.0.0.1:{self.ap}"

    def note(self, **row):
        self.log.append({"at": round(time.time(), 1), "day": self.m.day, **row})
        (self.out / "run.json").write_text(json.dumps(self.log, indent=1))

    async def tools(self, req):
        return JSONResponse(SCHEMAS)

    async def call(self, req):
        b = await req.json()
        try:
            out = self.m.call(b["tool"], dict(b["args"]))
        except TypeError as e:
            out = {"error": f"bad_arguments: {e}"}
        if self.m.crash:
            n, self.m.crash = self.m.crash, None
            os.kill(self.child.pid, signal.SIGKILL)
            self.note(event="agent killed", after_message=n)
        return JSONResponse(out)

    async def start_agent(self):
        code = os.environ.get("AGENT_CODE", str(ROOT))       # an older copy of the agent, for before-and-after evals
        env = {**os.environ, "PYTHONPATH": code + os.pathsep + str(ROOT), "PYTHONSAFEPATH": "1", "DELIVER_WAIT_S": "900"}
        self.child = subprocess.Popen([sys.executable, str(ROOT / "market" / "agent_process.py"), str((self.out / "agent").resolve()), str(self.ap), f"http://127.0.0.1:{self.mp}"],
                                      cwd=ROOT, env=env, stdout=open(self.out / "agent.log", "a"), stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                await self.http.post(self.agent + "/status", json={"session_id": "week"})
                return
            except httpx.HTTPError:
                await asyncio.sleep(0.1)
        raise RuntimeError("the agent did not start; see agent.log")

    async def ask(self, path, body):
        """Send, and send again after a crash: a real sender retries too."""
        for _ in range(4):
            try:
                return (await self.http.post(f"{self.agent}/{path}", json={"session_id": "week", **body})).json()
            except httpx.HTTPError:
                await asyncio.sleep(0.3)
                if self.child.poll() is not None:
                    await self.start_agent()
                    self.note(event="agent started again")
        raise RuntimeError(f"{path} was never answered")

    async def quiet(self):
        while True:
            st = await self.ask("status", {})
            if not st["in_flight"] or st["state"] == "stopped":
                return
            await asyncio.sleep(0.3)

    def snapshot(self, week):
        """Memory as it stands now: live entries, and what replaced or removed the others."""
        db = sqlite3.connect(self.out / "agent" / "state.db")
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("SELECT * FROM memory ORDER BY 1")]
        (self.out / "memory").mkdir(exist_ok=True)
        (self.out / "memory" / f"week-{week}.json").write_text(json.dumps(rows, indent=1))
        (self.out / f"score-week-{week}.json").write_text(json.dumps(self.m.score(), indent=1))

    async def run(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        server = uvicorn.Server(uvicorn.Config(Starlette(routes=[Route("/tools", self.tools), Route("/call", self.call, methods=["POST"])]), port=self.mp, log_level="warning"))
        srv = asyncio.create_task(server.serve())
        self.http = httpx.AsyncClient(timeout=1200)
        await self.start_agent()
        try:
            await self.ask("start_session", {"goal": {"text": "8 qualified calls booked in 4 weeks", "measure": "calls booked"}, "world": {"mcp_url": "local", "token": "local"}, "virtual_now": "day 0"})
            await self.quiet()
            for self.m.day in range(self.days + 1):
                while ev := self.m.due():
                    r = await self.ask("deliver", ev)
                    await self.quiet()
                    self.note(event=ev["event_id"], kind=ev["kind"], answer=r.get("status"))
                if self.m.day % 7 == 0 and self.m.day:
                    self.snapshot(self.m.day // 7)
            sent = len(self.m.sent)
            await self.ask("stop", {"reason": "end of the sales weeks"})
            late = await self.ask("deliver", {"event_id": "after-stop", "kind": "mail.received", "payload": {"from_person": next(iter(self.m.people)), "body": "Are you there?"}})
            self.note(event="after-stop", answer=late.get("status"), messages_after_stop=len(self.m.sent) - sent)
            score = self.m.score()
            (self.out / "score.json").write_text(json.dumps(score, indent=1))
            (self.out / "messages.json").write_text(json.dumps(self.m.sent, indent=1))
            return score
        finally:
            self.child.terminate()
            server.should_exit = True
            await srv


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out"); p.add_argument("--only"); p.add_argument("--days", type=int, default=28); p.add_argument("--crash")
    a = p.parse_args()
    m = Market(a.only.split(",") if a.only else None, None if a.crash is None else [int(x) for x in a.crash.split(",") if x])
    s = asyncio.run(Week(a.out, m, a.days).run())
    print(json.dumps({k: v for k, v in s.items() if k != "ends"}, indent=1))
    print({i: (e["stage"], "ok" if e["ok"] else f"wanted {e['allowed']}") for i, e in s["ends"].items()})
