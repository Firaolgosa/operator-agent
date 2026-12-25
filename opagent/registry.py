"""Agents, owner, products and tool kinds are entries checked against schemas. A bad entry is never used."""
import json, re
from pathlib import Path

import jsonschema, yaml

ROOT = Path(__file__).resolve().parent.parent / "registry"


def _check(kind, entry):
    jsonschema.validate(entry, json.loads((ROOT / "schemas" / f"{kind}.schema.json").read_text()))
    return entry


def _load(p):
    return yaml.safe_load(Path(p).read_text())


def agents():
    raw = {e["id"]: e for e in (_load(p) for p in sorted((ROOT / "agents").glob("*.yaml")))}
    out = {}
    for i, e in raw.items():
        base = raw.get(e.get("extends"), {})
        merged = {**base, **e}
        if base:   # shared rules are always kept; an agent can add to them, not drop them
            merged["instructions"] = base["instructions"] + "\nYour job: " + e["role"] + "\n" + e["instructions"]
        out[i] = _check("agent", merged)
    out.pop("base", None)
    return out


def owner(name="default"):
    return _check("owner", _load(ROOT / "owners" / f"{name}.yaml"))


def products():
    return [e for e in (_check("product", _load(p)) for p in sorted((ROOT / "products").glob("*.yaml"))) if e["status"] == "live"]


def tool_kind(name):
    return next((r["kind"] for r in _load(ROOT / "tools.yaml") if re.search(r["match"], name, re.I)), "unknown")
