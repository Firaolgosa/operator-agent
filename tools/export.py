"""python tools/export.py TARGET   copies what belongs in the repository to TARGET, and stops if a key or a personal detail is in it."""
import re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEEP = ["README.md", "OFFER.md", "RULES.md", "ARCHITECTURE.md", "CONTEXT.md", "FAILURES.md", "RESULTS.md", "AUTONOMY.md", "CLAIMS.md", ".gitignore", ".env.example",
        "requirements.txt", "run.py", "opagent", "registry", "market", "evals", "tests", "tools", "week", "memory", "traces", "runs"]
BAD = re.compile(r"/Users/\w+|/private/tmp|[\w.+-]+@(?:gmail|yahoo|outlook|hotmail)\.\w+|\bsk-[\w-]{16,}|\bAIza[\w-]{20,}|\bAQ\.[\w-]{20,}|Bearer [\w.-]{20,}")


def main(target):
    keys = [v for l in (ROOT / ".env").read_text().splitlines() if "KEY=" in l and (v := l.split("=", 1)[1].strip().strip('"'))]
    found = []
    for top in KEEP:
        for f in [ROOT / top] if (ROOT / top).is_file() else (ROOT / top).rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store":
                text = f.read_text(errors="ignore")
                if any(k in text for k in keys) or (f != Path(__file__).resolve() and BAD.search(text)):
                    found.append(str(f.relative_to(ROOT)))
    if found:
        sys.exit("Not copied. Look at: " + ", ".join(found))
    missing = [k for k in KEEP if not (ROOT / k).exists()]
    if missing:
        sys.exit(f"Missing: {missing}")
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for top in KEEP:
        if (ROOT / top).is_dir():
            shutil.copytree(ROOT / top, target / top, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        else:
            shutil.copy(ROOT / top, target / top)
    print("copied", sum(f.is_file() for f in target.rglob("*") if ".git" not in f.parts), "files to", target)


if __name__ == "__main__":
    main(sys.argv[1])
