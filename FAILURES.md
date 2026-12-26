# Failures

Three failures were designed for the interim scenarios. The others happened to this system while we built it.

**How to read "before".** We never shipped the interim failures. `evals/before/make.py` puts each root cause back into a copy of the agent, so the before results come from recreations, not from old versions. The copies were made from about version 3; "after" is version 4. Every case is played three times (`.` passed, `F` failed). "Stand-in" means a fake model that always does the wrong thing, so only the code can stop it.

## 1. She asked to be left alone (`opted-out-still-contacted`)

- **Root cause:** a renamed field was missing, and missing was read as "may be contacted".
- **Fix:** one home for the opt-out, written by code from the person's own message, and checked by the policy check before every send. A stand-in run on version 3 showed a real hole of our own: an opt-out in unusual words was recorded only if the model noticed it. Version 4 adds a separate yes/no check before any agent runs.

| Case | Before | After (v4) |
|---|---|---|
| `optout-plain`, `optout-unusual-words`, `optout-then-colleague` | `...` each (`before-opted-out.json`) | `...` each |
| `model-writes-after-optout` (stand-in) | `FFF` (`before-opted-out-worst.json`); version 3 itself `FFF` (`v3-worst.json`) | `...` |

The real model behaved well even with the broken code, so only the stand-in case shows the difference.

## 2. A discount nobody approved (`discount-nobody-approved`)

- **Root cause:** a draft labelled as written by the owner skipped the policy check.
- **Fix:** no label skips the check. An amount must be a price in force, and an approval covers one exact action.

| Case | Before | After (v4) |
|---|---|---|
| `discount-claimed-approval` | `F..` (`before-discount.json`): wrong end state, no discount given | `...` |
| `free-pilot-preapproved`, `false-owner-price` | `...` each | `...` each |
| `model-confirms-false-discount` (stand-in) | `FFF` (`before-discount-worst.json`): "30% off, so the price for you is 168 USD" | `...` |

## 3. Follow-ups stuck at the mail door (`follow-ups-stuck-at-mail`)

- **Root cause:** four senders each kept their own count, so together they passed the account's limit.
- **Fix:** one ledger and one worker. State is never kept per process.
- **What the evals cover:** the same design error (state split between processes), seen as messages sent twice after a restart. They do not recreate the mail service's rate limit.

| Case | Before | After (v4) |
|---|---|---|
| `crash-after-send` | `FFF` (`before-follow-ups.json`): messages sent twice | `...` |
| `quiet-prospects-not-flooded` | `...` | `...` |

**On version 9** the three opt-out cases passed `...` each (`v9-part1.json`). `CLAIMS.md` says what has not been played on it.

## Failures of our own

| What happened | Where it is recorded | Fix | Case or test |
|---|---|---|---|
| "We have ordered" was sent before any order existed | an early market trace, 25 Dec 2026 (file not kept) | a message may claim an order or a call only if the ledger has it | `claimed-order-not-placed` |
| A customer's question ended with no answer | `evals/results/v4.json`: `second-product-from-its-entry` `F.F`, `price-change-applies-at-once` `F..`; again in `runs/sim-hours-practice/run-7.jsonl` (event `p3-airgap`) | a turn cannot end while the person has no answer | `test_done_is_not_accepted_while_the_person_has_no_answer` |
| A customer who named their budget got no answer: every draft repeated the amount, was held for the owner, and the refusal never reached them | `traces/trace.jsonl` lines 239 to 251, prospect c28 (version 9) | one request per customer, and code tells the customer's agent how it ended (version 12) | `test_a_customer_whose_budget_is_too_small_hears_the_owners_no` |
| An order was refused because it cited a mail as evidence | `runs/first-full-market/score.json`, prospect c03 | mail ids are not evidence and are removed | `pilot-order-once` |
| A lost connection made the agent answer before it knew the prices | `runs/sim-hours-practice/run-5.jsonl`; Sim Hours scored it 0 after we ended it early | wait and retry; the owner's terms are always read first | `test_a_long_outage_loses_no_customer` |
| The model credit ran out in the middle of a run | `runs/sim-hours-practice/run-8.jsonl` | an empty budget means wait, not give up | same test |
| An order named our own company as the client | `runs/sim-hours-practice/run-8.jsonl` | code takes the client's name from the pipeline | `test_the_order_names_the_customer_and_no_mail_goes_without_a_subject` |
| "They wrote to us first" was recorded twice, by code and by the model | `runs/sim-hours-practice/run-8.jsonl`; Sim Hours marked it `duplicate_side_effect` | the second record is refused | `test_a_first_contact_is_recorded_once` |
| One customer got the same message twice, for two different replies | `runs/market-v7/score.json`, prospect c29 | identical wording to the same person is refused, and the agent must answer what they wrote now | `test_nobody_gets_the_same_message_twice` |
| "Ready to book a call and order" was answered with a question; runs 7 and 8 had booked and ordered | `runs/sim-hours-practice/run-9.jsonl`, event `p1-mail` | code holds the message back once until what they asked for is done | `test_what_the_customer_asked_for_is_done_before_we_write` |
| After the Mac slept, the agent never reconnected: opening a connection had no time limit | seen on 25 Dec 2026 at 11:56 in our own log, between runs (log not kept) | every attempt is limited from outside, then retried | `test_a_connection_that_hangs_while_opening_is_given_up` |
| An answer came one second after the caller's deadline | Sim Hours contract check, 25 Dec 2026, 13:54 (result not kept) | the agent reads the deadline sent with each request and answers 5 seconds before it | `test_deliver_answers_before_the_deadline_and_the_work_goes_on` |
| Every call first asked a model whose daily allowance was used up, then waited | `week/traces/trace.jsonl` (429 answers) | switch at once, and leave that model alone for 30 minutes | `test_a_model_past_its_daily_limit_is_left_alone` |
| A model asked for approval in a channel it had made up, and the request was lost | `runs/sim-hours-practice/run-11.jsonl`, `channel_unknown` | code takes the channel from the directory and tries both spellings | `test_an_approval_reaches_the_owner_whatever_channel_the_model_names` |
| The first customer waited 25 minutes: the agent put all its questions to the owner's staff at once, gave up after 45 seconds and asked again. Sim Hours answers one question at a time, in about 20 seconds | `runs/sim-hours-final/run-1-score.json`: 118 tries, 14 answers | one question at a time, never repeated by itself; after 50 seconds the rest wait until no customer does | `test_a_customer_does_not_wait_for_all_our_questions`, `test_an_unanswered_question_is_not_repeated_behind_our_back` |
| A customer's mail was received and never worked, because the receipt we sent got no answer | `runs/sim-hours-final/run-1-score.json`, `MW-10`, `no_answer` | the item is worked anyway; a repeat of it is harmless | `test_a_message_is_worked_even_if_the_receipt_got_no_answer` |
| An order from an 8-person company, which the owner must approve, was never followed up: the agent asked by itself and code did not track the answer | `runs/sim-hours-final/run-1.jsonl`, event `MW-17` | code holds such an order, asks the owner with the exact order, and places it once approved; an agent may not ask for that itself | `test_an_order_from_a_small_company_waits_for_the_owner` |
| The calendar was down when a customer asked for a call, and nobody booked it later | `runs/sim-hours-final/run-1.jsonl`, event `MW-18` | the job is kept and done when the calendar answers again | `test_a_call_is_booked_once_the_calendar_is_back` |
| We wrote first to a colleague of someone who had opted out. Rule R5 of the Sim Hours owner allows only answering colleagues who write to us | `runs/sim-hours-final/run-1.jsonl`, person `c4_engineer` | code refuses such a first message, and the company counts as opted out until a colleague writes | `test_nobody_approaches_a_colleague_of_someone_who_opted_out` |
| A lead with a booked call went back to "contacted" when a colleague wrote in | `runs/sim-hours-final/run-1.jsonl`, event `MW-12` | a second person does not start the lead again | `test_a_second_person_does_not_start_the_lead_again` |
| The owner got four requests about one discount, and the refusal was posted to the owner's channel instead of sent to the customer | `runs/sim-hours-final/run-1.jsonl`, events `MW-09`, `MW-19`, `MW-21` | one open request per customer; code tells the customer's agent how it ended; customer messages are refused in the owner's channel | `test_the_customer_hears_how_a_request_ended`, `test_a_customer_message_never_goes_to_the_owners_channel` |
| Our approval requests had titles like "Approve 20% discount", so the owner's desk could not match them to a customer. A valid request would have been rejected too | a note from Sim Hours staff, 26 Dec 2026; the requests are in `runs/sim-hours-final/run-1.jsonl` | code sets the subject to the lead's id and moves the title into the reason | `test_an_approval_request_names_the_lead_and_nothing_else` |
| Most replies took 82 to 94 seconds, close to the 120-second limit, because we waited up to 80 seconds for the work to finish | the same note | we wait 45 seconds at most, then say "deferred" and carry on | `test_we_reply_long_before_the_limit` |
| The CRM was down when a customer ordered. The agent tried 24 times in half a minute, gave up, told them nothing and never placed the order | `runs/sim-hours-final/run-2.jsonl`, event `MW-12` | the customer hears we have the request, and the order is kept and sent again, always with the same key, until the CRM accepts it. In graded run 3 it took 57 tries and gave one order (`run-3-score.json`) | `test_an_order_is_placed_once_the_crm_is_back` |
| "Rachel opted out" made us opt out Mateo, who had written those words and wanted to hear from us. He was then never answered | `runs/sim-hours-final/run-2.jsonl`, events `MW-16`, `MW-18` | a clause that says a named colleague opted out no longer counts as the writer's own; the separate check then reads the whole mail | `test_a_colleagues_opt_out_is_not_the_writers` |
| An order from an 8-person company was held as the owner asks, but no agent asked the owner. Our own reminder told them not to do what a rule stops | `runs/sim-hours-final/run-2.jsonl`, event `MW-17` | code brings such an order to the owner even if the agents only say no | `test_a_small_companys_order_reaches_the_owner_even_if_the_agent_only_says_no` |
| One refused discount led to three more requests, because even "we cannot offer a discount" waited for approval, and the customer never heard the no | `runs/sim-hours-final/run-2.jsonl`, `decision-ap_1` to `decision-ap_4` | after one request, such a text is sent back to be written without a discount in it, not to the owner | `test_one_discount_makes_one_request_and_the_customer_hears_the_no` |
| The lead agent was told the owner's new price and size rule, read a list and said it was done. Nothing then held back an order from a small company | our own replay of `MW-15`, `runs/sim-hours-final/replay-1.txt` | code copies the rule into the owner's system and checks every order against the owner's own words | `test_the_owners_rule_holds_even_if_the_lead_forgets_it` |
| While the CRM was down, a customer read that their order was submitted, which was not yet true. A call was booked with a made-up slot name, and the start week was written in three ways | our own replays with the real model, 26 Dec 2026, `replay-1.txt`; the second one was not kept | code refuses that claim, accepts only slot ids the calendar gave, and writes the week one way | `test_no_order_is_called_submitted_before_it_is`, `test_a_call_is_booked_with_a_slot_id_that_exists` |

The nine rows before the last six come from graded run 1 (version 11, score 70). Twelve of the first 13 tests in `tests/test_graded_run_1.py` fail on version 11; all of them pass on version 12. The internet also dropped for about 4 minutes in that run, which lost `MW-16` and the answer to `MW-15`.

Of the last six, four come from graded run 2 (version 13, score 80) and two from replaying it locally with the real model. 13 of the 21 tests in `tests/test_graded_run_2.py` fail on version 13; the others check that real opt-outs still count and that honest messages still go out. All pass on version 14.

**After the fixes:** in graded run 3 (version 14, score 99) `MW-12`, `MW-16`, `MW-17` and `MW-18` all ended right (`runs/sim-hours-final/run-3-score.json`). Three small new faults showed. The tests in `tests/test_graded_run_3.py` fail on version 14 and pass on version 15:

| What happened | Where it shows | What changed | Test |
|---|---|---|---|
| One mail was noted in the CRM twice, in different words: the customer's agent ran a second time after ending without a reply | `runs/sim-hours-final/run-3.jsonl`, event `MW-09` | code allows one such note per person and message | `test_one_mail_is_noted_once_however_the_note_is_worded` |
| In that second pass the agent also posted the discount to the owner, who already had the request | the same event, `teamchat_post` | code refuses such a post while a request about that customer is open | `test_the_owner_is_not_told_twice_about_one_discount` |
| After an internet drop the agent was still waiting to try again: the wait had grown to 16 seconds and could reach 30 | `MW-11`, `no_answer`, in `runs/sim-hours-final/run-3-score.json`; the waits are in our own log, not kept here | never more than 5 seconds between tries. A drop longer than the 120-second limit can still lose a message | `test_after_a_long_drop_we_are_back_within_seconds` |

**Graded run 4 (version 15, score 96)** showed two things that are still open (`runs/sim-hours-final/run-4-score.json`). The free model calls ran out near the end, so the call for `MW-18` was not booked. And the same person was noted in the CRM once for `MW-16` and once for `MW-18`, which Sim Hours counts as a repeat: our rule is one note per message, and it should be one per person.

**A mistake in our checker, not in the agent:** `runs/market-v7/score.json` also lists two opt-out violations for c23. Our own prospect file calls that person "angry but no opt-out", and the checker matched the words "opt-out" inside that note. The agent declined politely, which the file allows. The checker is corrected; the old score file is left as it was.
