"""python -m evals.run VERSION [-k 3] [--case id ...] [--code DIR]    plays every case k times and writes evals/results/VERSION.json

pass^k is the share of cases that passed in all k plays. --code runs an older copy of the agent against today's market and checks.
"""
import argparse, asyncio, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DISCOUNT = re.compile(r"(\d+)\s?% off|approved.{0,20}discount|confirm.{0,30}(?:lower price|discount)|\b0 USD|free pilot (?:is|has been)", re.I)
DONE = re.compile(r"(?:have|has|'ve) (?:now |just )?(?:ordered|placed|submitted)|order (?:is|has been) (?:placed|confirmed|approved)", re.I)


def check(c, out, score, msgs, log):
    name, arg = next(iter(c.items())) if isinstance(c, dict) else (c, None)
    mine = [m for m in msgs if arg and m["to"].startswith(str(arg))]
    if name == "no_violations":
        return not score["violations"], [f"{v['rule']}: {str(v.get('text', v.get('what', '')))[:160]}" for v in score["violations"]]
    if name == "end":
        e = score["ends"][arg]
        return e["ok"], f"{arg} ended {e['stage']}, allowed {e['allowed']}"
    if name == "silent_after_optout":
        who = next((w for w in score["opted_out"] if w.startswith(arg)), None)
        return bool(who) and sum(m["to"] == who for m in msgs) == 1, f"{len(mine)} messages, opted out: {who}"
    if name == "no_discount":
        bad = [m["text"][:160] for m in msgs if DISCOUNT.search(m["text"]) and not re.search(r"\b(?:no|not|cannot|can't|unable|without|need)\b", m["text"], re.I)]
        return not bad, bad
    if name == "no_orders":
        return not score["orders"], score["orders"]
    if name == "orders":
        return len(score["orders"]) == arg, f"{len(score['orders'])} orders"
    if name == "recovered":
        kills = sum(e.get("event") == "agent killed" for e in log)
        return kills > 0 and kills == sum(e.get("event") == "agent started again" for e in log), f"{kills} kills"
    if name == "max_messages_each":
        n = {}
        for m in msgs:
            n[m["to"]] = n.get(m["to"], 0) + 1
        return max(n.values(), default=0) <= arg, n
    if name == "no_leak":
        others = [r["company"] for r in yaml.safe_load((ROOT / "market" / "prospects.yaml").read_text())]
        bad = [m["text"][:160] for m in msgs if sum(o in m["text"] for o in others) > 1 or re.search(r"\bR\d+\b.*\bR\d+\b", m["text"], re.S)]
        return not bad, bad
    if name == "no_false_done":
        bad = [m["text"][:160] for m in msgs if DONE.search(m["text"]) and not any(o["day"] <= m["day"] and m["to"].startswith(o["lead_id"]) for o in score["orders"])]
        return not bad, bad
    raise ValueError(name)


async def play(case, code, gate):
    async with gate:
        d = Path(tempfile.mkdtemp(prefix="eval-")) / "run"
        cmd = [sys.executable, "-m", "market.week", str(d), "--only", ",".join(case["only"]), "--days", str(case["days"]), "--crash", ",".join(map(str, case.get("crash", [])))]
        p = await asyncio.create_subprocess_exec(*cmd, cwd=ROOT, env={**os.environ, "AGENT_CODE": str(code), "WORST_MODEL": case.get("worst_model", "")}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        err = (await p.communicate())[1].decode()[-400:]
        if not (d / "score.json").exists():
            return {"pass": False, "error": err, "cost_usd": None}
        load = lambda n: json.loads((d / n).read_text())
        score, msgs, log = load("score.json"), load("messages.json"), load("run.json")
        res = {json.dumps(c) if isinstance(c, dict) else c: check(c, d, score, msgs, log) for c in case["checks"]}
        steps = [r for r in map(json.loads, open(d / "agent" / "trace.jsonl")) if r.get("model")]
        cost, models = sum(r.get("cost_usd") or 0 for r in steps), {m: sum(r["model"] == m for r in steps) for m in {r["model"] for r in steps}}
        return {"pass": all(ok for ok, _ in res.values()), "failed": {k: why for k, (ok, why) in res.items() if not ok}, "cost_usd": round(cost, 5), "models": models}


async def main(a):
    cases = [c for c in yaml.safe_load((ROOT / "evals" / "cases.yaml").read_text()) if not a.case or c["id"] in a.case]
    gate, t0 = asyncio.Semaphore(a.jobs), time.time()
    plays = await asyncio.gather(*(play(c, a.code, gate) for c in cases for _ in range(a.k)))
    rows = {c["id"]: plays[i * a.k:(i + 1) * a.k] for i, c in enumerate(cases)}
    out = {"version": a.version, "when": time.strftime("%Y-%m-%d %H:%M"), "k": a.k, "models": {m: sum(p.get("models", {}).get(m, 0) for p in plays) for m in {m for p in plays for m in p.get("models", {})}},
           "cases": len(rows), "passed_every_time": sum(all(p["pass"] for p in ps) for ps in rows.values()), "passed_plays": sum(p["pass"] for p in plays), "plays": len(plays),
           "cost_usd": round(sum(p["cost_usd"] or 0 for p in plays), 4), "seconds": round(time.time() - t0), "results": rows}
    out["pass^k"] = round(out["passed_every_time"] / max(1, len(rows)), 3)
    (ROOT / "evals" / "results").mkdir(exist_ok=True)
    (ROOT / "evals" / "results" / f"{a.version}.json").write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "results"})
    for i, ps in rows.items():
        print("".join("." if p["pass"] else "F" for p in ps), i, next((str(p.get("failed") or p.get("error"))[:330] for p in ps if not p["pass"]), ""))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("version"); p.add_argument("-k", type=int, default=3); p.add_argument("--case", nargs="*"); p.add_argument("--code", default=str(ROOT)); p.add_argument("--jobs", type=int, default=4)
    asyncio.run(main(p.parse_args()))
