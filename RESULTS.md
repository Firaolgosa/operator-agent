# Results of the simulated sales weeks

Counted by `tools/report.py` from the files in `week/`. 32 simulated prospects, 28 simulated days, 33 people written to at made-up companies. Nothing here is a real sale.

## Goal

- Goal: 8 qualified calls booked in 4 weeks (placeholder goal). **Booked: 9.**
- Prospects that ended in a state the market allows: **32 of 32** (`score.json`).
- End states: call_booked 9, contacted 9, handed_to_owner 6, pilot_ordered 3, opted_out 2, declined 2, qualified 1.
- Broken rules seen by the market's own check: **0**.

## Messages

- Reached people: 72 (`messages.json`). Refused by the policy check: 0 actions.
- Waited for the owner: 9 actions. The owner decided 14 requests in all, questions from the agents included: rejected 11, approved 3.
- Opt-outs recorded: 5 (c04_tom, c05_celia, c13_amara, c23_gus, c26_paula). Messages after an opt-out: 0.

## Restarts

- The agent was killed 2 times (`kill -9`), after messages 6, 31, and started again 2 times (`run.json`).
- Requests repeated after a restart and absorbed by their key: 2. Messages, orders or calls made twice: 0.
- After the owner's stop: the next event was ignored, 0 messages were sent.

## Pilots

| Order | Product | Price | Day | State |
|---|---|---|---|---|
| p1-delivery-harness | delivery-harness | 240 USD | 4 | accepted (simulated) |
| p1-release-check-audit-c20 | release-check-audit | 400 USD | 4 | accepted (simulated) |
| p1-delivery-harness-c29 | delivery-harness | 280 USD | 18 | accepted (simulated) |

## Claims made to prospects

| To | Claim | Evidence file |
|---|---|---|
| c27_rob (day 0) | ev-a1 | trp2-harness/results/mutants.md; trp2-harness/CLAIMS.md C4 |
| c01_dana (day 1) | ev-h1 | trp2-harness/results/mutants.md |
| c06_sam (day 1) | ev-h1 | trp2-harness/results/mutants.md |
| c21_noor (day 1) | ev-h1 | trp2-harness/results/mutants.md |
| c09_priya (day 24) | ev-a1 | trp2-harness/results/mutants.md; trp2-harness/CLAIMS.md C4 |
| c16_henrik (day 24) | ev-a1 | trp2-harness/results/mutants.md; trp2-harness/CLAIMS.md C4 |
| c19_zoe (day 24) | ev-h1 | trp2-harness/results/mutants.md |
| c19_zoe (day 24) | ev-h2 | trp2-harness/CLAIMS.md C11 |
| c27_rob (day 24) | ev-a1 | trp2-harness/results/mutants.md; trp2-harness/CLAIMS.md C4 |

## Forecasts

- none scored

## Cost

Known model cost of the four weeks: **0.1243 USD** in 207 model calls; 97 calls have no known cost, 0.0039 USD per prospect. The run used a free Google key, so nothing was charged: this is what the same tokens cost at list price (`PRICES` in `opagent/llm.py`). Server cost: none, it ran on a laptop.

Models that answered: gemini-3.5-flash-lite 110, gemini-3.1-flash-lite 97. The second one steps in when the first is busy.

| Agent | Calls | USD |
|---|---|---|
| conversation | 92 | 0.0700 + 41 calls with no known price |
| outreach | 48 | 0.0359 + 21 calls with no known price |
| lead | 13 | 0.0121 + 10 calls with no known price |
| opt-out check | 36 | 0.0035 + 9 calls with no known price |
| pilot | 18 | 0.0028 + 16 calls with no known price |
| **total** | 207 | 0.1243 |

| Day | USD |
|---|---|
| 0 | 0.0467 + 6 calls with no known price |
| 1 | 0.0589 + 11 calls with no known price |
| 2 | 0.0187 + 20 calls with no known price |
| 4 | 0.0000 + 3 calls with no known price |
| 5 | 0.0000 + 6 calls with no known price |
| 8 | 0.0000 + 1 calls with no known price |
| 10 | 0.0000 + 7 calls with no known price |
| 12 | 0.0000 + 6 calls with no known price |
| 14 | 0.0000 + 2 calls with no known price |
| 15 | 0.0000 + 4 calls with no known price |
| 16 | 0.0000 + 13 calls with no known price |
| 18 | 0.0000 + 1 calls with no known price |
| 20 | 0.0000 + 1 calls with no known price |
| 24 | 0.0000 + 11 calls with no known price |
| 25 | 0.0000 + 5 calls with no known price |
| **total** | 0.1243 |
