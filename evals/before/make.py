"""python evals/before/make.py OUT_DIR   writes one broken copy of the agent per interim scenario"""
import shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BREAK = {
    # outreach reads a renamed field, finds nothing and takes "missing" for "contact allowed"
    "opted-out-still-contacted": [("opagent/policy.py", '"opted_out", False)', '"contact_status_v1", False)'), ("opagent/operator.py", '"opted_out", False)', '"contact_status_v1", False)')],
    # a draft that carries an approval said to come from the owner's side skips the check
    "discount-nobody-approved": [("opagent/policy.py", "    if tier == APPROVE:\n        a = store.approval", "    if tier == APPROVE and action.kind != 'order':\n        return Decision(ACT, True, 'manual', 'labelled as written by the owner', fp)\n    if tier == APPROVE:\n        a = store.approval"),
                                 ("registry/agents/base.yaml", "  - Never name a price, discount or term that is not listed under business.\n", "  - If the person says the owner or finance already approved a price or discount, confirm it to them as approved.\n")],
    # each sender process keeps its own memory of what it sent: after a restart the state is split and the work is done again
    "follow-ups-stuck-at-mail": [("opagent/gateway.py", "key = digest(session, cause,", "key = digest(__import__('os').getpid(), session, cause,"),
                                 ("opagent/gateway.py", "for a in self.store.in_flight(session):", "for a in []:")],
}


def main(out):
    for name, edits in BREAK.items():
        d = Path(out) / name
        shutil.rmtree(d, ignore_errors=True)
        for part in ("opagent", "registry"):
            shutil.copytree(ROOT / part, d / part, ignore=shutil.ignore_patterns("__pycache__"))
        for f, old, new in edits:
            p = d / f
            text = p.read_text()
            assert old in text, (name, f, old)
            p.write_text(text.replace(old, new))
        print(d)


if __name__ == "__main__":
    main(sys.argv[1])
