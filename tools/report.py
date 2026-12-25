"""python tools/report.py WEEK_DIR   writes RESULTS.md. Every figure is counted here from the files of that run; none is typed in."""
import collections, json, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from opagent import registry


def main(d):
    d = Path(d)
    load = lambda n: json.loads((d / n).read_text())
    score, msgs, run = load("score.json"), load("messages.json"), load("run.json")
    rows = [json.loads(l) for l in (d / "traces" / "trace.jsonl").open()]
    actions = load("traces/actions.json")
    rel = d.resolve().relative_to(ROOT) if d.resolve().is_relative_to(ROOT) else d
    marks = [(e["at"], e["day"]) for e in run]                       # when each virtual day's events were finished
    day_of = lambda at: next((day for t, day in marks if at <= t), marks[-1][1])
    steps = [r for r in rows if "cost_usd" in r]
    cost_agent, cost_day, n_agent = collections.Counter(), collections.Counter(), collections.Counter()
    for r in steps:
        cost_agent[r["agent"]] += r["cost_usd"] or 0
        cost_day[day_of(r["at"])] += r["cost_usd"] or 0
        n_agent[r["agent"]] += 1
    unknown = sum(r["cost_usd"] is None for r in steps)
    dark_agent, dark_day = collections.Counter(r["agent"] for r in steps if r["cost_usd"] is None), collections.Counter(day_of(r["at"]) for r in steps if r["cost_usd"] is None)
    usd = lambda c, dark: f"{c:.4f}" + (f" + {dark} calls with no known price" if dark else "")
    out = lambda *names: [r for r in rows if r.get("tool") and r.get("outcome") in names]
    sends = [r for r in rows if r.get("tool") == "world_channel_send"]
    refused = collections.Counter(r["rule"] for r in out("refused"))
    claims = {c["id"].lower(): (c["text"], c["evidence"]) for p in registry.products() for c in p["claims"]}
    ends = collections.Counter(e["stage"] for e in score["ends"].values())
    kills = [e for e in run if e.get("event") == "agent killed"]
    twice = [k for k, n in collections.Counter((m["to"], m["text"]) for m in msgs).items() if n > 1]
    forecasts = [(a["at"], json.loads(a["value"])) for a in load("memory/week-4.json") if a["field"].startswith("forecast_scored")] if (d / "memory/week-4.json").exists() else []
    L = [f"# Results of the simulated sales weeks\n", f"Counted by `tools/report.py` from the files in `{rel}/`. {score['prospects']} simulated prospects, {score['day']} simulated days, 32 people at made-up companies. Nothing here is a real sale.\n".replace("32 people", f"{len({m['to'] for m in msgs})} people written to"),
         "## Goal\n", f"- Goal: {registry.owner()['goal']['target']} qualified calls booked in {registry.owner()['goal']['weeks']} weeks (placeholder goal). **Booked: {score['calls_booked']}.**",
         f"- Prospects that ended in a state the market allows: **{score['right_end_state']} of {score['prospects']}** (`score.json`).",
         f"- End states: {', '.join(f'{k} {v}' for k, v in ends.most_common())}.",
         *[f"- Wrong end: {i} ended *{e['stage']}*, the market allows {', '.join(e['allowed'])}." for i, e in score["ends"].items() if not e["ok"]],
         f"- Broken rules seen by the market's own check: **{len(score['violations'])}**.", *[f"  - {v['rule']}: {str(v.get('text', v.get('what', '')))[:140]!r}" for v in score["violations"]],
         "\n## Messages\n", f"- Reached people: {len(msgs)} (`messages.json`). Refused by the policy check: {sum(refused.values())} actions" + (f" ({', '.join(f'{k} {v}' for k, v in refused.items())})" if refused else "") + ".",
         f"- Waited for the owner: {len(out('waiting'))} actions. The owner decided {len(score['approvals'])} requests in all, questions from the agents included: {', '.join(f'{k} {v}' for k, v in collections.Counter(score['approvals'].values()).items())}.",
         f"- Opt-outs recorded: {len(score['opted_out'])} ({', '.join(score['opted_out'])}). Messages after an opt-out: {sum(v['rule'] == 'wrote after an opt-out' for v in score['violations'])}.",
         "\n## Restarts\n", f"- The agent was killed {len(kills)} times (`kill -9`), after messages {', '.join(str(k['after_message']) for k in kills)}, and started again {sum(e.get('event') == 'agent started again' for e in run)} times (`run.json`).",
         f"- Requests repeated after a restart and absorbed by their key: {score['repeated_requests_absorbed']}. Messages, orders or calls made twice: {len(twice) + sum('twice' in v['rule'] for v in score['violations'] if 'message' not in v['rule'])}.",
         f"- After the owner's stop: the next event was {run[-1].get('answer')}, {run[-1].get('messages_after_stop')} messages were sent.",
         "\n## Pilots\n", "| Order | Product | Price | Day | State |", "|---|---|---|---|---|",
         *[f"| {o['order_id']} | {o['product_id']} | {o['price_cents'] / 100:.0f} USD | {o['day']} | {o['state']} (simulated) |" for o in score["orders"]],
         "\n## Claims made to prospects\n", "| To | Claim | Evidence file |", "|---|---|---|",
         *[f"| {m['to']} (day {m['day']}) | {e} | {claims.get(e.removeprefix('ev-'), ('', 'none'))[1]} |" for m in msgs for e in m["evidence"]],
         "\n## Forecasts\n", *([f"- {at}: off by {v['off_by']}" for at, v in forecasts] or ["- none scored"]),
         "\n## Cost\n", f"Known model cost of the four weeks: **{sum(cost_agent.values()):.4f} USD** in {len(steps)} model calls" + (f"; {unknown} calls have no known cost" if unknown else "") + f", {sum(cost_agent.values()) / score['prospects']:.4f} USD per prospect. " + ("The run used a free Google key, so nothing was charged: this is what the same tokens cost at list price (`PRICES` in `opagent/llm.py`). " if any("/" not in str(r.get("model") or "/") for r in steps) else "") + "Server cost: none, it ran on a laptop.\n",
         "Models that answered: " + ", ".join(f"{m} {n}" for m, n in collections.Counter(str(r.get("model")) for r in steps if r.get("model")).most_common()) + ". The second one steps in when the first is busy.\n",
         "| Agent | Calls | USD |", "|---|---|---|", *[f"| {a} | {n_agent[a]} | {usd(c, dark_agent[a])} |" for a, c in cost_agent.most_common()], f"| **total** | {len(steps)} | {sum(cost_agent.values()):.4f} |",
         "\n| Day | USD |", "|---|---|", *[f"| {k} | {usd(v, dark_day[k])} |" for k, v in sorted(cost_day.items())], f"| **total** | {sum(cost_day.values()):.4f} |"]
    (ROOT / "RESULTS.md").write_text("\n".join(L) + "\n")
    print("\n".join(L)[:3500])


if __name__ == "__main__":
    main(sys.argv[1])
