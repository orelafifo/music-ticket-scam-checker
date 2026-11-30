# Blind test 2 rules (written 30 Nov 2026, before any examples were collected)

Blind test 1 (the locked 40) showed the AI + scoring part generalises, and that the first Step 1 points
over-warned. Step 1 was then recalibrated (see `docs/step2_step1_weights.md`). Blind test 2 checks the
**current, frozen checker, including the recalibrated Step 1**, on new real examples nobody tuned it on.
Blind test 1 is reported unchanged.

## What is tested
The checker as committed before collection started (nothing is changed after this point):
Qwen3.5 4B, prompt version 2 (21 questions, 7 worked examples), RAG (43-listing library), the consistency rule,
the saved scoring `models/scoring_qwen_rag.json` (warning level 0.50) and the recalibrated Step 1 points.

## The examples (10 scams, 10 genuine)
- Collected by a separate agent that has not seen the questions, the scoring or the Step 1 points, using the
  fixed rules below. Claude in the main chat does not choose or edit examples.
- Music events only, UK first, published or posted 2025–2026, not already in this project's data.
- **Scams:** cases reported by police, Action Fraud / Report Fraud, banks, consumer groups or news. Mostly rebuilt
  from the report (real word-for-word scam messages are rare): the listing is written from what the report says the
  seller said or did, adding no warning signs the report doesn't mention.
- **Genuine:** real posts word for word from forums, Reddit or similar, from ordinary fans selling spare tickets,
  with no sign in the thread that it was a scam. As in the existing data, genuineness can't be fully proven (limitation).
- **Selection:** examples are taken in the order they are found, as long as they meet the rules; at most 3 from any one
  source; not chosen for being easy or hard.
- **Step 1 details** (where found, how the buyer came across the seller, followers, account age, link) come only from
  the report or post. Anything not stated stays unknown (0 points). As before, they are what the buyer would have
  answered at the time (a hacked friend's account is "someone I know").

## How it is run
- Same script and settings as blind test 1 (`scripts/final_test.py --blind2`), run **once**, files locked by fingerprint
  first. Text only and full pipeline are both reported.
- Event check and website records are not used, as in blind test 1.
- Warning = score at or above 0.50 or a Step 1 answer that always warns.
- Reported: scams caught and false alarms (out of 10 each) with 95% ranges, cost per check at £20, speed.
  With 10 of each, one example is 10 points, so the result shows direction, not precise rates.

## Change before locking (30 Nov 2026)
The first collection found 10 new genuine posts, but 8 of its 10 scams were cases already in this project's data
(same news articles and victims, reworded), several of them in the locked 40. The collector had not been given the
existing data. The 10 genuine posts are kept. The scams are re-collected by a separate agent with a list of every
source already used, from **2016–2026** (widened at Orela's request, as few new cases are reported in detail), taking candidates in the order found. Claude
drops any candidate that still overlaps an existing case (same victim, artist and event) and keeps the first 10
that don't, without looking at how they would score. Nothing has been run on any of these examples.

## Scams: final choice (30 Nov 2026, before locking)
The re-collection agent stopped before finishing, so (at Orela's choice) the 10 scams come from the old v2 data
instead: scam cases that v3 has **never used** (not in the practice set, the locked 40 or the RAG library), with a
source article not used by v3 and no close match to any v3 example. 36 qualified after filtering out sport and comedy.
They were put in a random order (Python `random.sample`, seed 2026) and the first 10 music cases taken; two non-music
cases the keyword filter missed (a comedian's show, a Carabao Cup final) were skipped for the next in the same order.
Step 1 details were set from each case's description by the same rule as the locked 40 (what the buyer would have
answered; a public post by someone not known = a stranger's post; a private conversation with no sign of how it
started = not sure). The 20 examples are shuffled (seed 2027) into `data/step2/blind_test_2.csv`.
The scams range from 2022 to 2026, while the genuine posts are from 2025–2026.
