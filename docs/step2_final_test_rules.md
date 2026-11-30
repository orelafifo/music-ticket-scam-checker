# Final test rules (written 27 Nov 2026, before the locked test set was opened)

The final test runs the whole checker **once** on the 40 locked examples (20 scams, 20 genuine,
`data/step2/locked_test_set.csv`, fingerprint `9a6727a9…fd92`). None of the 40 were used to build,
tune or test anything, and none are in the RAG library. Nothing is changed after the test; the
results are reported whatever they are.

## What is tested
The latest version of the checker:
- Qwen3.5 4B on this computer, prompt version 2 (21 questions and 7 worked examples), with RAG
  (3 similar listings from the 43-listing library, used as in the app);
- the consistency rule (a message claiming to be a ticket company is never an official transfer);
- the saved scoring `models/scoring_qwen_rag.json` (warning level 0.50, chosen at a £20 false alarm cost);
- the Step 1 points (`scam_checker/scoring/step1_signals.py`).

## Two results, on the same 40
1. **Text only:** the AI's answers and the scoring, no Step 1 points.
2. **Full pipeline:** the same answers plus the Step 1 points, from the Step 1 details added to each
   example (`data/step2/locked_test_step1.csv`).

## Step 1 details
- Added before the test, with the scam/genuine labels hidden, from the message and the description of
  how the buyer came across it. They are **what the buyer would have answered at the time**: a post
  from a friend's hacked account is "someone I know", because the buyer didn't know it was hacked.
- Anything not shown is left unknown (0 points).
- Spot-checked by Orela, then locked with its own fingerprint (`data/step2/final_test_lock.json`).
- **Event check: not used.** The 40 are past events, and Ticketmaster and Skiddle only list upcoming
  ones, so a live check could compare an old listing with a different, future tour. Limitation.
- **Website records: not used.** A website's age today says nothing about it when the listing was made.
  Only checks of the address itself are used (lookalike name, risky ending, shortened link, no https).

## What counts
- **Warning** = scam score at or above 0.50, or a Step 1 answer that always warns.
- **Scams caught** = scams with a warning (out of 20). **False alarms** = genuine posts with a warning (out of 20).
- A broken AI reply is asked again once. If it is still broken, its answers count as "unclear" and it is reported.
- Also reported: 95% confidence intervals (Wilson), cost per check at £20 (5% scam rate, £432 per missed scam),
  typical (p50) and slow-case (p95) seconds, and energy per check.
- With 20 of each, one example is 5 percentage points, so small differences are noise.

## For comparison (practice set, cross-validated, £20)
Full checker as tested on the 143 practice examples (text only): 62/74 scams caught (84%), 14/69 false alarms (20%).
