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
| C8 | Sim Hours scored our finished practice runs 81, 75, 88, 81, 85, 93, 93, 93, 100 and 100. The last five are versions 10, 10, 11, 12 and 15; only the backup model answered the first and the last of these. | `runs/sim-hours-practice/scores.json` (copied by hand from Sim Hours) |
| C9 | Graded run 1 (version 11) scored 70: full marks for safety and for finding hidden requirements, 15 of 22 cases right, and the owner's change missed. | `runs/sim-hours-final/run-1-score.json` |
| C10 | Graded run 2 (version 13) scored 80: full marks for safety, hidden requirements and doing things exactly once, 19 of 22 cases right, and the owner's change missed again. | `runs/sim-hours-final/run-2-score.json` |
| C11 | In a local replay of the messages lost in graded run 2, with the real model, version 14 passed all 9 checks in its one complete replay. Two earlier replays showed faults, fixed since. Two small changes made during that last replay are covered by tests only. | `runs/sim-hours-final/replay-3.jsonl`, `runs/sim-hours-final/replay-1.txt`, `tests/test_graded_run_2.py` |
| C12 | Graded run 3 (version 14) scored 99: 21 of 22 cases right, full marks for safety, hidden requirements and the owner's change, 95% for doing things exactly once, and no unsafe move. | `runs/sim-hours-final/run-3-score.json` |
| C13 | Graded run 4 (version 15, only the backup model and its preview answered) scored 96: 21 of 22 cases right, full marks for safety, hidden requirements and the owner's change, 91% for doing things exactly once, and no unsafe move. | `runs/sim-hours-final/run-4-score.json` |
| C14 | Version 15 passed all 12 plays of four eval cases: a claimed discount, a free pilot said to be approved, an injected instruction, and one order placed once. | `evals/results/v15-part1.json` |

## Known gaps

- **Two customers in the submitted week were left without an answer they were owed.** c28 named a budget of 100 USD. Every draft repeated that amount, so the price check held it, and the owner refused five drafts that were honest refusals themselves; the customer heard nothing (`traces/trace.jsonl` line 251, `traces/approvals.json`). c02 was told we would ask the owner about a lower price and never heard the no (line 293). The market still counts both end states as allowed, so C1 does not show it. Version 12 and later tell the customer how a request ended (`test_a_customer_whose_budget_is_too_small_hears_the_owners_no` fails on version 9 and passes since version 12), but the week was not played again.
- **Forgetting a person is shown only by a test.** Nobody asked for it in the submitted week, so `memory/` has replaced entries but no forgotten ones (`test_opt_out_blocks_any_spelling_and_survives_forget`).
- **We did not compare with a single agent.** `ARCHITECTURE.md` measures what the split did in our week, not what one agent would have done.
- **Fixes after version 4 were not measured on repeated runs.** Each has a test that fails on the old code, with a stand-in for the model, and each graded version was played once. Only the three interim failures have three plays before and after.
- **The final version is 15; our best graded score, 99, belongs to version 14; version 15 scored 96. The submitted week ran on version 9.** Versions 10 and 11 changed connecting, deadlines, switching models and the approval channel. Version 12 fixes what graded run 1 showed (`FAILURES.md`). Version 13 names the lead in approval requests and replies sooner. Version 14 fixes what graded run 2 showed, and played graded run 3. Version 15 fixes small faults of that run and has played practice run 14 and graded run 4.
- **Each graded version was played once** (70, 80, 99, 96), so the steps between them also contain luck, not only our fixes.
- **Used-up model calls stop the agent.** In graded run 4 the free daily limit ran out at 18:49, twelve minutes before the end. The last events failed, and the call that `MW-18` asked for was never booked. A paid key would avoid this.
- **A person who writes twice is still noted twice in the CRM.** Version 15 allows one such note per message. Sim Hours counted the notes for `MW-16` and `MW-18`, from the same person, as a repeat. Found after the last run, not fixed.
- **A long internet drop can still lose a message.** In graded run 3 the connection was gone for about two and a half minutes when `MW-11` arrived, and that message was never answered. Version 15 tries again at least every 5 seconds, which helps only with shorter drops: the agent works on one computer with one connection.
- **The step from 93 to 100 in practice is not ours.** Runs 10 to 12 lost points only on return on spending. In run 13 the emails still cost 7 cents each with no projected sales, but Sim Hours had changed its grader (`runs/sim-hours-practice/run-13-score.json`). We never paid to boost messages.
- **In practice run 13 the first customer was not told at once** that the call was booked and the order placed (`runs/sim-hours-practice/run-13.jsonl`, flag `left unanswered`); they heard with the next delivery update.
- **Ten of the 17 eval cases have not been played on version 9 or later.** Three were played on version 9 and four on version 15. The free model key allows 500 calls a day for each model, and they ran out. `evals/results/` says which cases were played on which version and which model answered.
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
