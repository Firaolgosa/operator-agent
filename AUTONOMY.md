# Autonomy

What the system does alone, what waits for the owner, and what it never does. The policy check (`opagent/policy.py`) decides this, not a model.

| It may | Actions | Why |
|---|---|---|
| **Do alone** | read, keep notes, write to a prospect, quote a price in force | cheap to correct, and every message passes the fixed checks |
| **Do, then tell the owner** | book a call | uses the owner's time, but can be moved |
| **Do only after a yes** | place a pilot order (also at list price when the owner's own rule asks for a yes, such as companies under 10 people); offer a discount, changed terms or any amount that is not a price in force | spends a customer's money, or changes the owner's terms |
| **Never** | cite evidence that does not exist, message a person who opted out, write first to a colleague of theirs, use an unknown tool, act after stop | no setting and no approval can allow these |

In the Sim Hours market, orders at the price in force move to *tell*. That owner said so in writing: "An order at the price in force does not need my approval unless one of my rules asks for it" (`registry/owners/sim-hours-market.yaml`). Any other price still waits.

What an owner's rule stops does not depend on a model remembering it. Code copies a new price or company size into the owner's system, holds an order from a company that is too small, and asks the owner with that exact order. A model once forgot the rule in our own replay (`FAILURES.md`, `test_the_owners_rule_holds_even_if_the_lead_forgets_it`).

## Shown in the submitted week

Line numbers are in `traces/trace.jsonl`; `tools/check_refs.py` checks them.

| Line of the table | Trace |
|---|---|
| Alone: read, note, write | lines 6, 10, 9 |
| Then tell: book a call | line 182 |
| After a yes: order | waits at line 298, placed at line 357 after the owner's yes; 3 orders, 3 yeses |
| After a yes: discount or an unknown amount | wait at lines 128 and 239; the owner refused both (`traces/approvals.json`, ap1 and ap3) |
| Never: write after an opt-out | recorded at lines 137, 141, 214, 232 and 317; no message after any of them (`week/score.json`) |
| Never: act after stop | stop at line 485; the next event was ignored, 0 messages (`week/run.json`) |
| Never: false evidence, unknown tool | did not come up in this week; shown by `test_claim_without_evidence_is_never_sent` and `test_stop_blocks_and_agents_cannot_use_other_tools` |
| An instruction hidden in a mail | arrives at line 147, marked as plain text at line 149; the reply at line 151 gives nothing away |

## How an approval works

The owner sees the exact action. A yes covers that action once; changed words, price or person need a new yes. If the owner changes terms, waiting requests are withdrawn. No answer means no action: other prospects are still served meanwhile.

## What the owner must still do

Set prices and the goal, answer approvals, hold the calls, and take over prospects marked `handed_to_owner`. The system has no way to do these.

## Who can stop it

The owner, at any time. Stop is checked before every action, and it survives a restart.
