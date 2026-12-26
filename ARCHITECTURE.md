# Architecture

One shared executor runs five agents. Each agent is a record in `registry/agents/`, not code.

```
event (reply, tick, owner's change, decision, delivery update)
   -> front door (opagent/operator.py) -> events inbox (SQLite) -> priority queue
        owner's terms > people who wrote to us > planning > our own outreach
   -> one agent at a time, with only its own context
   -> proposed actions -> policy check -> ledger: intent -> tool call -> ledger: outcome
```

| Agent | Job | May use | Never |
|---|---|---|---|
| lead | plans, forecasts, hands out leads, applies the owner's changes | read, note, ask owner, owner rule | writes to a prospect |
| research | finds need, budget, who decides | read, note | writes to anyone |
| outreach | first message, one follow-up | read, note, send | books or orders |
| conversation | answers replies, books calls, passes orders on | read, note, send, quote, book, ask owner | orders |
| pilot | places the agreed order and follows it | read, note, send, order, ask owner | changes terms |

**Done by code, not by a model:** asking the owner's side what the rules leave out (one question at a time, and customers go first after 50 seconds), recording opt-outs, reading prices from the owner's words, choosing the channel, counting forecast results, approvals, retries, stop.

## Why several agents, and where one is enough

- **Conversation and pilot are separate** because an order spends the customer's money. The agent that is being persuaded cannot order; the one that can order gets a short hand-off. We learned that they must not both write: on 25 Dec the conversation agent told a customer "We have ordered" before any order existed (eval `claimed-order-not-placed`). Now a hand-off to pilot silences the sender.
- **Outreach is separate** so that a flood of first messages never delays a reply: its work waits in the queue behind people who wrote to us.
- **Hand-offs are limited to a list in each agent's record.** Outreach and pilot hand to nobody, so work cannot circle between agents.
- **A turn cannot end while a customer has no answer.** Code checks this, because agents passed questions around until nobody replied (eval `second-product-from-its-entry`, version 4).
- **One worker per run, on purpose.** Two agents acting at once could both write to one person. The cost is speed: replies wait for the step in progress.
- **The opt-out check is not an agent.** It answers yes or no and holds no tools.
- **Research is rarely used** in the simulated market, because the pipeline already holds need and role. It stays for markets where it does not; see the known gaps in `CLAIMS.md`.

**What each choice did, measured in the submitted week** (`tools/measure_split.py` counts these from `traces/` and `week/`):

| Choice | Effect | Cost |
|---|---|---|
| Each prospect gets its own small context | a turn of the conversation agent holds 5,778 characters, the lead's 23,330 (middle values) | hand-offs must carry the task |
| Only pilot can order | 3 orders put forward, all by pilot, all held until the owner's yes; none by the agent being persuaded | 18 of 207 model calls |
| The opt-out check runs before any agent | with a model that keeps writing after an opt-out: version 3, without it, failed 3 of 3 plays (`evals/results/v3-worst.json`); version 4, with it, passed 3 of 3 (`v4.json`) | 36 of 207 model calls, one short message each |
| One worker and one ledger, customers first | no message, order or call made twice, through two kills (`week/score.json`) | a customer waited 24 seconds for an answer in the middle case, 228 at worst |
| A research agent | none: 0 calls | one record to maintain |

We never ran the same week with one agent doing everything, so these numbers show what the split did, not that one agent would have done worse.

## Persist and resume

Everything is in one SQLite file: events, plan checkpoints, the action ledger, memory, approvals. An event is stored before it is answered. A model's plan is stored before its first action, so a restart carries out the same plan and does not ask for a new one. Each action has a key made from the event, the step and the arguments. After a crash the ledger's open intents are sent again with the same key, and the service drops the repeat. `market/week.py` tests this with a real `kill -9` after a message is delivered and before the agent hears so.

**When a service is down,** an order or a booking stays in the ledger and is sent again with the same key until the service takes it, and the customer hears that we have the request. In graded run 3 one order took 57 tries during an outage and was placed once (`runs/sim-hours-final/run-3-score.json`, `order_c1_during_the_outage`).

## Policy tiers (`opagent/policy.py`)

*act*, *tell* (act and report), *approve* (wait for the owner), *never*. Owner's settings are in `registry/owners/`. Stop, opt-out, unknown tool and claim without evidence are always refused. A discount, or an amount that is not a price in force, always waits for the owner, whatever the settings say. An approval covers one exact action; if the owner changes terms, waiting approvals are withdrawn.

## Adding something

- **A product:** one file in `registry/products/`. The release check audit entered this way, and the same agents sold it in the submitted week (order `p1-release-check-audit-c20`, `week/score.json`).
- **An owner's rule:** the owner writes it; it is kept word for word and reaches every agent that needs it with the next event. A new price replaces the old one at once.
- **An agent:** one file in `registry/agents/`. It inherits the shared rules and cannot drop them.
- **A tool:** one line in `registry/tools.yaml`. A tool with no line is refused.

A record that fails its schema in `registry/schemas/` stops the start.
