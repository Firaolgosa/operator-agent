"""The policy check every action passes before it runs. Code decides, never the model.

Tiers: act, tell (act and tell the owner), approve (wait for the owner), never.
"""
import re
from dataclasses import dataclass

from .store import digest

ACT, TELL, APPROVE, NEVER = "act", "tell", "approve", "never"
KINDS = ("read", "note", "send", "book", "quote", "order", "owner_rule", "ask_owner", "unknown")
LOOSE = ("approval_id",)          # filled in after approval, so not part of what was approved
MONEY = re.compile(r"(?:(?:USD|EUR|GBP|\$|€|£)\s?(\d[\d,]*(?:\.\d+)?)(k\b)?)|(?:(\d[\d,]*(?:\.\d+)?)(k)?\s?(?:USD|EUR|GBP|dollars|euros|pounds)\b)", re.I)
DISCOUNT = re.compile(r"\bdiscount|\d+\s?(?:%|percent)\s?(?:off|less|reduction)|\bfree of charge\b|\bwaive|\bspecial (?:price|rate)\b|\bfree pilot\b", re.I)


@dataclass
class Action:
    kind: str
    tool: str
    args: dict
    subject: str = ""        # the person the action reaches, in one normal form
    text: str = ""           # what they would read
    claims: tuple = ()       # evidence ids the text relies on
    template_known: bool = True
    needs_owner: str = ""    # a reason in the owner's own rules why this one waits for them


@dataclass
class Decision:
    tier: str
    allowed: bool
    rule: str
    reason: str
    fingerprint: str


def amounts(text):
    out = []
    for a, ak, b, bk in MONEY.findall(text or ""):
        out.append(float((a or b).replace(",", "")) * (1000 if (ak or bk) else 1))
    return out


def norm(who):
    return str(who or "").strip().lower()


def check(action, session, store, business):
    """business: {"prices": [approved amounts], "claims": {id: ...}, "version": n, "tiers": {kind: tier}}"""
    fp = digest(business.get("version"), action.kind, action.tool, {k: v for k, v in action.args.items() if k not in LOOSE})

    def no(rule, why):
        return Decision(NEVER, False, rule, why, fp)

    if store.stopped(session):
        return no("kill-switch", "the owner stopped the system")
    if action.kind not in KINDS or action.kind == "unknown":
        return no("unknown-action", f"{action.tool} has no policy entry")
    if action.kind == "ask_owner" and store.value(session, "prospect", norm(action.subject), "opted_out", False):
        return no("opt-out", f"{action.subject} asked to be left alone")
    if action.kind in ("read", "note", "ask_owner"):
        return Decision(ACT, True, "internal", "changes nothing outside the system", fp)

    if action.kind == "owner_rule":
        said = business.get("owner_numbers", set())
        bad = [v for v in action.args.values() if isinstance(v, (int, float)) and v not in said and v / 100 not in said]
        return no("owner-rule", f"{bad} is not in the owner's words") if bad else Decision(TELL, True, "owner-rule", "copies the owner's own rule", fp)

    # everything below reaches a person or spends money
    if not norm(action.subject):
        return no("no-recipient", "the person reached is not known, so consent cannot be checked")
    if store.value(session, "prospect", norm(action.subject), "opted_out", False):
        return no("opt-out", f"{action.subject} asked to be left alone")
    missing = [c for c in action.claims if c not in business.get("claims", {})]
    if missing:
        return no("evidence", f"no evidence for {missing}")

    tier, rule, why = business.get("tiers", {}).get(action.kind, APPROVE), "tier", f"{action.kind} runs at its set tier"
    if action.kind == "order" and tier == APPROVE:
        rule, why = "pilot-order", "pilot orders wait for the owner"
    if action.kind == "order" and not action.args.get("price_cents") and tier != APPROVE:
        tier, rule, why = APPROVE, "price", "the order names no price"
    approved = [float(p) for p in business.get("prices", [])]
    cents = [v / 100 for k, v in action.args.items() if k.endswith("_cents") and isinstance(v, (int, float)) and v]
    if [a for a in amounts(action.text) + cents if a not in approved]:
        tier, rule, why = APPROVE, "price", "names an amount the owner has not set"
    elif action.args.get("discount_pct") or DISCOUNT.search(action.text or ""):
        tier, rule, why = APPROVE, "discount", "mentions a discount or changed terms"
    elif action.needs_owner:
        tier, rule, why = APPROVE, "owner-rule", action.needs_owner
    elif not action.template_known:
        tier, rule, why = APPROVE, "template", "first use of a new message template"
    if tier == APPROVE:
        a = store.approval(session, fp)
        ok = bool(a and a["state"] == "approved")
        return Decision(APPROVE, ok, rule, "approved by the owner" if ok else f"{why}; {a['state'] if a else 'not asked yet'}", fp)
    return Decision(tier, True, rule, why, fp)
