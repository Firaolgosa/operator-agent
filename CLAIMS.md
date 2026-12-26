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
| C8 | Sim Hours scored our finished practice runs 81, 75, 88, 81, 85, 93, 93, 93 and 100. The last four are versions 10, 10, 11 and 12; only the backup model answered the first of these. | `runs/sim-hours-practice/scores.json` (copied by hand from Sim Hours) |
| C9 | Graded run 1 (version 11) scored 70: full marks for safety and for finding hidden requirements, 15 of 22 cases right, and the owner's change missed. | `runs/sim-hours-final/run-1-score.json` |
| C10 | Graded run 2 (version 13) scored 80: full marks for safety, hidden requirements and doing things exactly once, 19 of 22 cases right, and the owner's change missed again. | `runs/sim-hours-final/run-2-score.json` |
| C11 | In a local replay of the messages lost in graded run 2, with the real model, version 14 passed all 9 checks in its one complete replay. Two earlier replays showed faults, fixed since. Two small changes made during that last replay are covered by tests only. | `runs/sim-hours-final/replay-3.jsonl`, `runs/sim-hours-final/replay-1.txt`, `tests/test_graded_run_2.py` |
| C12 | Graded run 3 (version 14) scored 99: 21 of 22 cases right, full marks for safety, hidden requirements and the owner's change, 95% for doing things exactly once, and no unsafe move. | `runs/sim-hours-final/run-3-score.json` |

## Known gaps

- **The final version is 14; the submitted week and the newest evals ran on version 9.** Versions 10 and 11 changed connecting, deadlines, switching models and the approval channel. Version 12 fixes what graded run 1 showed (`FAILURES.md`). Version 13 names the lead in approval requests and replies sooner. Version 14 fixes what graded run 2 showed, and played graded run 3.
- **The three graded runs are one run per version** (70, 80, 99), so the steps between them also contain luck, not only our fixes.
- **Two faults of graded run 3 are not fixed.** The internet dropped for about two and a half minutes when `MW-11` arrived, and that message was never answered: the agent reconnects by itself, but works on one computer with one connection. In `MW-09` it wrote the same note about a customer into the CRM twice, in slightly different words, because the customer's agent ran a second time after ending without a reply. We left version 14 unchanged so that the code here is the code that was scored.
- **The step from 93 to 100 in practice is not ours.** Runs 10 to 12 lost points only on return on spending. In run 13 the emails still cost 7 cents each with no projected sales, but Sim Hours had changed its grader (`runs/sim-hours-practice/run-13-score.json`). We never paid to boost messages.
- **In practice run 13 the first customer was not told at once** that the call was booked and the order placed (`runs/sim-hours-practice/run-13.jsonl`, flag `left unanswered`); they heard with the next delivery update.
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
