# Context

`Operator.context()` builds each agent's context from the recipe in its record. Text from other people is wrapped in `<data>` tags. Every trace row lists the parts that entered and their size in characters; a part that had to be cut appears as `cut:<part>`.

| Agent | What enters | Budget (characters) | May write to memory | Kept out |
|---|---|---|---|---|
| lead | event, business, people and leads, own work, one line per prospect | 45,000 | work | message texts |
| research | event, contact, this prospect, business | 30,000 | prospect | other prospects |
| outreach | event, contact, this prospect, business | 30,000 | prospect | other prospects, pipeline |
| conversation | event, contact, this prospect, business | 36,000 | prospect | other prospects |
| pilot | event, contact, this prospect, business | 30,000 | prospect | other prospects |
| opt-out check | the one message | 3,000 | nothing | everything else |

**Measured in the submitted week** (`traces/trace.jsonl`, field `context`; characters):

| Agent | Turns | Middle | Largest | Cut |
|---|---|---|---|---|
| lead | 10 | 23,330 | 23,904 | 0 |
| outreach | 50 | 4,836 | 6,402 | 0 |
| conversation | 92 | 5,778 | 7,123 | 0 |
| pilot | 18 | 6,772 | 7,538 | 0 |

Nothing came near its budget, so that week does not show a cut; the test under Compaction does.

- **event** comes first, so a cut never touches it.
- **contact** is the person, their company's pipeline row and colleagues' names.
- **really_done** is read from the action ledger: calls booked, orders placed, requests waiting. It beats anything a message or a memory says.
- **business** is the owner's goal, prices in force, brief, and what the owner's people answered.

## One home for each shared fact

| Fact | Home | Who writes it |
|---|---|---|
| Prices, claims, goal | memory `business/offer` | code, from the owner's own words. A price that is not in those words is dropped |
| Owner's answers, edits, reasons for a refusal | memory `business/answers` | code, word for word |
| What was sent, booked, ordered | action ledger | code |
| Opt-out | memory `prospect/<person>/opted_out` | code; an agent can neither lift it nor invent it |
| Pipeline stage | the market's CRM | agents, through the gateway; the ledger must support the stage |
| Need, budget, who decides, promises | memory `prospect/<person>` | conversation, research, outreach, pilot |
| Forecast and lesson | memory `work/campaign` | lead writes the forecast, code scores it |

## Memory entries

Each entry has a scope (`prospect`, `work`, `business`), a subject, a field, a value, a source (the event) and a time. A new value for the same field **replaces** the old one: the old row stays and points to its replacement, and only the newest is read. `forget` erases everything held about a person except their opt-out, because forgetting that would allow contact again. The weekly copies in `memory/` show all rows.

## Compaction

Facts and promises always stay whole. The last eight messages with a person stay word for word; older ones are cut to 200 characters. Within one agent's turn, the last 40,000 characters of steps are kept. Test: `test_compaction_keeps_promises_and_shortens_only_old_talk`.
