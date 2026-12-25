"""python tools/keep_week.py RUN_DIR   copies what the repository keeps of a run: traces/, memory/, scores. The run's database stays out."""
import json, shutil, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src, week = Path(sys.argv[1]), ROOT / "week"
shutil.rmtree(week, ignore_errors=True)
(week / "traces").mkdir(parents=True)
for n in ("score.json", "messages.json", "run.json", *(f"score-week-{i}.json" for i in range(1, 5))):
    if (src / n).exists():
        shutil.copy(src / n, week / n)
shutil.copytree(src / "memory", week / "memory")
shutil.copy(src / "agent" / "trace.jsonl", week / "traces" / "trace.jsonl")
db = sqlite3.connect(src / "agent" / "state.db")
db.row_factory = sqlite3.Row
for t in ("actions", "approvals", "events"):
    (week / "traces" / f"{t}.json").write_text(json.dumps([dict(r) for r in db.execute(f"SELECT * FROM {t}")], indent=1))
for n in ("memory", "traces"):                                      # the assignment asks for these at the top level
    shutil.rmtree(ROOT / n, ignore_errors=True)
    shutil.copytree(week / n, ROOT / n)
print("kept", week)
