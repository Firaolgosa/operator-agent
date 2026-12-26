"""python tools/measure_split.py   counts, from the submitted week in traces/ and week/, what the choices in ARCHITECTURE.md did."""
import collections, json, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = [json.loads(l) for l in open(ROOT / "traces" / "trace.jsonl")]
load = lambda p: json.loads((ROOT / p).read_text())


def main():
    size, calls, did, came, answered = collections.defaultdict(list), collections.Counter(), collections.Counter(), {}, {}
    for r in R:
        event = r.get("event_id") or str(r.get("cause", "")).split(":")[0]
        if isinstance(r.get("context"), dict):
            size[r["agent"]].append(sum(v for v in r["context"].values() if isinstance(v, (int, float))))
        calls[r.get("agent")] += bool(r.get("model"))
        if r.get("tool"):
            did[r["agent"], r["tool"], r.get("outcome")] += 1
        if r.get("event") == "deliver" and (r.get("body") or {}).get("kind") == "mail.received":
            came.setdefault(event, r["at"])
        if r.get("tool") == "world_channel_send" and r.get("outcome") == "done" and event in came:
            answered.setdefault(event, r["at"] - came[event])
    waits = sorted(answered.values())
    print("middle context, characters:", {a: sorted(s)[len(s) // 2] for a, s in size.items()})
    print("model calls:", {a: n for a, n in calls.items() if n}, "total", sum(calls.values()))
    print("orders put forward, by agent:", {k[0]: n for k, n in did.items() if k[1] == "crm_submit_delivery_order" and k[2] == "waiting"},
          "placed:", len(load("week/score.json")["orders"]))
    print("customer mails:", len(came), "answered with a message:", len(waits), "seconds, middle", round(statistics.median(waits)), "longest", round(waits[-1]))
    print("marked left unanswered:", [(i + 1, r["event_id"]) for i, r in enumerate(R) if r.get("flag") == "left unanswered"])
    print("research calls:", calls["research"])


if __name__ == "__main__":
    main()
