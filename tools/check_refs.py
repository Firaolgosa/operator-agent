"""python tools/check_refs.py   checks the trace lines in AUTONOMY.md and the sizes in CONTEXT.md against traces/."""
import collections, json, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = [json.loads(l) for l in open(ROOT / "traces" / "trace.jsonl")]
WANT = {6: ("kind", "read"), 10: ("kind", "note"), 9: ("kind", "send"), 182: ("kind", "book"), 298: ("outcome", "waiting"), 357: ("reason", "approved by the owner"),
        128: ("rule", "discount"), 239: ("rule", "price"), 147: ("event_id", "c07_ruth-1"), 149: ("note", None), 159: ("note", None), 161: ("tool", "world_channel_send"), 151: ("tool", "world_channel_send"), 485: ("event", "stop"),
        **{n: ("tool", "crm_record_opt_out") for n in (137, 141, 214, 232, 317)}}


def main():
    bad = [n for n, (k, v) in WANT.items() if (R[n - 1].get(k) != v if v else "treated as text" not in json.dumps(R[n - 1]))]
    sizes, context = collections.defaultdict(list), (ROOT / "CONTEXT.md").read_text()
    for r in R:
        if isinstance(r.get("context"), dict):
            sizes[r["agent"]].append(sum(v for v in r["context"].values() if isinstance(v, (int, float))))
    for a, s in sizes.items():
        row = f"| {a} | {len(s)} | {sorted(s)[len(s) // 2]:,} | {max(s):,} |"
        if row not in context:
            bad.append("CONTEXT.md should say " + row)
    text = (ROOT / "AUTONOMY.md").read_text()
    bad += [f"line {n} is not in AUTONOMY.md" for n in WANT if str(n) not in text]
    sys.exit(f"wrong: {bad}" if bad else print(len(WANT), "trace lines and", len(sizes), "context rows agree"))


main()
