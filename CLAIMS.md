# Claims

Each claim names the file that shows it. Everything happened in simulated markets.

| # | Claim | File |
|---|---|---|
| C1 | In the submitted four simulated weeks, 32 of 32 prospects ended in a state the market allows, and 9 calls were booked. | `week/score.json` |
| C2 | The market's own check found no broken rule in that run: no discount, no wrong price, no message after an opt-out. | `week/score.json` |
| C3 | The agent was killed twice in the middle of its work and nothing was sent, booked or ordered twice. | `week/run.json`, `week/score.json` |
| C4 | After the owner's stop, the next event was ignored and no message was sent. | `week/run.json` |
| C5 | Version 4 passed 48 of 51 eval plays; 15 of 17 cases passed all three times. The two failing cases left a customer without an answer. | `evals/results/v4.json` |
| C6 | Each interim root cause, put back into the code, fails at least one case in all three plays; version 4 passes those cases. | `evals/results/before-*.json`, `evals/results/v4.json`, `FAILURES.md` |
| C7 | Version 9 passed all 9 plays of the three opt-out cases, with the backup model. | `evals/results/v9-part1.json` |
| C8 | Sim Hours scored our finished practice runs 81, 75, 88, 81, 85, 93, 93 and 93. The last three are versions 10, 10 and 11; only the backup model answered the first of these. | `runs/sim-hours-practice/scores.json` (copied by hand from Sim Hours) |

## Known gaps

- **The final version is 11; the submitted week and the newest evals ran on version 9.** Version 10 changed how the agent connects, keeps deadlines and switches models. Version 11 lets code choose the owner's approval channel. Version 10 finished two practice runs and version 11 one, each scored 93. In that run no approval was needed, so the version 11 change itself is proven only by its tests.
- **Practice still loses points on return on spending** (`roi_below_target`). In run 12 each of the 3 emails cost 7 cents and Sim Hours projected no sales from them: `runs/sim-hours-practice/run-12-score.json`. We did not try to raise that number by paying to boost messages.
- **Not every eval case has been played on version 9 or later.** The free model key allows 500 calls a day for the main model, and they ran out. `evals/results/` says which cases were played on which version and which model answered.
- **Two models answered the submitted week.** The main one answered 110 calls and the backup 97, mostly after the daily limit was reached (`RESULTS.md`).
- **Part of the cost is unknown.** We have no confirmed price for the backup model, so its 97 calls are counted but not priced. The other calls are priced at list price; the key was free.
- **The prices and the goal are placeholders** (240 USD, 400 USD, 8 calls in 4 weeks).
- **We wrote the market ourselves**, so its customers are only as surprising as we made them. Sim Hours is the outside check, and practice there was not perfect.
- **The "before" results come from recreations** of the interim failures, not from old versions. With the real model several of those cases passed even with the broken code.
- **Polite refusals can be recorded as opt-outs.** In the submitted week two people who only said no (c13, c23) were marked "do not contact". That is the safe mistake, but it loses them for good.
- **The rate limit of a mail service is not tested.** That was part of the third interim scenario.
- **The research agent did no work in the submitted week**, and no forecast was scored.
- **One worker per run.** Replies wait for the step in progress. The agent also stops when its computer sleeps.

## Note to the owner

You can let it write to prospects, answer them and book calls on its own. Keep approving orders and discounts yourself. Before real use: set your prices and goal, use a paid model key, run it on a computer that never sleeps, and read the first week's messages yourself. Do not connect it to real people until you have done that.
