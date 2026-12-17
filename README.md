# 🎟️ Music Ticket Scam Checker (v3)

[![Tests](https://github.com/orelafifo/music-ticket-scam-checker/actions/workflows/tests.yml/badge.svg)](https://github.com/orelafifo/music-ticket-scam-checker/actions/workflows/tests.yml)

A prototype that checks screenshots of music ticket listings and chats for signs of a scam.
It is designed to sit inside a banking app, so people can check before they pay a stranger for tickets.

> **Status:** Complete. All three steps are built, and the checker was frozen after two blind tests
> on examples it had never seen (results in `outputs/`, e.g. `final_test_summary.json` and `report_metrics.txt`).

## Demo videos

- [Scam listing, checked in developer mode](https://1drv.ms/v/c/dffa0ce008b3d696/IQDBuw0rVHSpSZadyIiveK_4Af_ZYa1ePWFH6VIHQzeREFE?e=AYF2Au) (also shows the cleaned text and what Step 1 hands to Step 2)
- [Genuine listing, checked in standard mode](https://1drv.ms/v/c/dffa0ce008b3d696/IQAL4aHMdiAEQ6H0g7EbKQ58AYm3PtkZ139ts00y9DLawOw?e=KbJgoz) (what a user sees)

---

## How the checker works

| Step | What happens | Status |
|---|---|---|
| **1. Read and clean** | Read the text in the screenshot on this computer, then remove names, numbers, timestamps and app clutter | ✅ Built |
| **2. Ask questions** | Qwen3.5 4B on this computer answers 21 fixed yes/no questions, e.g. "Does it ask for a bank transfer?", with 3 similar checked listings in the prompt (RAG) | ✅ Built |
| **3. Score** | Logistic regression turns the answers, plus the Step 1 answers, into a verdict with reasons | ✅ Built |

The AI model only *reads* the text. It never makes the final decision.

---

## What Step 1 does

In the order the user sees it in the app:

1. **Asks for the artist first**, with suggestions as you type. This stops the artist's name being removed by mistake.
2. **Asks where you found the tickets** (WhatsApp, Instagram, TikTok, X, Facebook, a forum, a website or other). Choosing **Other** lets you type the answer. Choosing **A website** asks for the link and checks whether the site looks fake or dodgy (see below).
3. **Shows a tip:** "Try to capture ONLY the listing or chat", then takes the screenshot and lets you **crop** it.
4. **Reads the text on this computer** with Qwen3.5 4B, an AI model that can read images, run by the free Ollama app. Nothing is sent online. The model is only asked to copy the text out; it never judges it. Big screenshots are shrunk first, and the same screenshot is never read twice.
5. **Removes personal details straight away**, before anything is shown or saved:
   - the top bar (where the other person's name and number sit) and the typing bar, trimmed off automatically before the model sees them (unless you crop the screenshot yourself)
   - timestamps ("14:32", "2h", "Yesterday") and app words ("Reply", "Like", "Seen", "Typing…", "Online")
   - emails, @handles, phone numbers, sort codes, account numbers and card numbers
   - WhatsApp display names after a "~" at the start of a line (WhatsApp's mark for senders not in your contacts), even ordinary words like "~ Me"
   - X display names on a post's header line ("Megan @megs_tix · 2h")
   - people's names, found by spaCy and by the Qwen AI model working together (a name either one finds is removed), except the artist you typed (small spelling differences are allowed, so "Taylor Swfit" still counts as Taylor Swift). The AI catches names spaCy misses, like "hi jess", and usernames shown without an @, as on Instagram and TikTok. It can only point at names: anything it returns that isn't in the text is ignored. Qwen also spots group chat, channel and page titles (e.g. a WhatsApp group's name), which become [title].
6. **Never removes warning signs**: payment and platform words (PayPal, Revolut, Monzo, Ticketmaster, Twickets, AXS…) and big venue names are always kept, because Step 2 needs them.
7. **Shows the cleaned text** that will be checked.
8. **Checks the event** in the background: reads the venue and date from the listing and looks them up on Ticketmaster and Skiddle, then shows a one-line confirmation. A mismatch is always a warning; "couldn't check" never counts against the seller.
9. **Asks how you came across the seller**, with quick-pick buttons or your own words, and turns the answer into a category.
10. **Asks for the seller's follower count and account age**, with an N/A option. N/A means "unknown", never "suspicious".

### Website check (the link is never opened)

| Check | What it looks for |
|---|---|
| Known sites | Is it a recognised ticket, resale or social site? |
| Copycat address | Does it imitate a real site, e.g. "ticketrnaster-uk.com"? |
| Shortened or insecure link | Does it hide the real address (bit.ly) or lack https? |
| Risky address ending | Endings often used by scam sites, e.g. .shop or .xyz (a weak sign on its own) |
| Website age | When the address was registered (public RDAP registry) |
| Security certificate age | When the site's first padlock certificate was issued (public crt.sh logs) |
| Google's scam list | Is it on Google Safe Browsing's list of scam and dangerous sites? (optional key, see below) |

Only the website's address (e.g. `ticket-deals.shop`) is sent to these services, never the full link, because the rest of a link can contain an ID tied to the person checking. If a lookup fails, it is skipped and never counts against the website.

At the end the app shows exactly what Step 2 will receive.

---

## Set up (once)

You need Python 3.10 to 3.13. In the VS Code terminal, inside this folder, run each line one at a time.

Create a private Python environment for this project:

```bash
python3 -m venv .venv
```

Switch it on (do this every time you open a new terminal):

```bash
source .venv/bin/activate
```

Install everything the app needs:

```bash
pip install -r requirements-dev.txt
```

Install **Ollama**, the free app that runs the reading model on your computer: download it from [ollama.com](https://ollama.com), open it, and it will sit in your menu bar.

Then download the model (once, about 4 GB). Qwen3.5 4B reads the screenshots and answers the Step 2 questions:

```bash
ollama pull qwen3.5:4b
```

Qwen2.5-VL 3B (`ollama pull qwen2.5vl:3b`) is only needed to re-run the Step 2 model comparison.

Ollama needs to be open whenever you use the app.

### Optional: keys in `.env`

Copy `.env.example` to a new file called `.env` and add any keys you have. The app works without them; the matching check just says "not checked".

- `TICKETMASTER_API_KEY`, `SKIDDLE_API_KEY`: free keys for the event check ([developer.ticketmaster.com](https://developer.ticketmaster.com), [skiddle.com/api/join.php](https://www.skiddle.com/api/join.php))
- `GOOGLE_SAFE_BROWSING_KEY`: Google's scam list, see below

#### Google's scam list

The website check can also ask Google Safe Browsing whether a site is a known scam. It needs a free key:

1. Go to [console.cloud.google.com](https://console.cloud.google.com), create a project and turn on the **Safe Browsing API**.
2. Under **APIs & Services → Credentials**, create an **API key**.
3. Paste it into `.env` after `GOOGLE_SAFE_BROWSING_KEY=`.

The `.env` file is never uploaded to GitHub. Google's free key is for non-commercial use; a bank would use Google's paid version (Web Risk).

## Run the app

```bash
streamlit run app.py
```

It opens in your browser with four pages: **Why it matters** (UK ticket fraud figures, with sources), **Check a listing** (the checker), **How it works** and **Spot the scam** (the warning signs, for users). The sidebar shows whether Ollama is ready before you upload anything. The checker's code is in `app_pages/check.py`.

To try it without a real screenshot, upload `examples/fake_whatsapp_chat.png` and type **Dave** as the artist. Everything in that image is made up.

Users see only that their screenshot was read and cleaned. To see the cleaned text, what the model read before cleaning, and exactly what Step 1 hands to Step 2 (for building and testing only; users never see this), start it in developer mode:

```bash
streamlit run app.py -- --debug
```

## Step 2: compare the AI models

Run in this order (Ollama open). Each script explains itself with `--help`.

```bash
python scripts/run_ai_answers.py --model qwen      # then --model qwen25
python scripts/train_scoring.py --answers data/step2/answers_qwen.csv   # sensitivity table
python scripts/compare_models.py                   # charts and winner in outputs/
```

The rules for picking the winner were written before testing: [`docs/step2_judging_rules.md`](docs/step2_judging_rules.md).

To check how much the small practice set limits the scoring (no Ollama needed, about 3 minutes):

```bash
python scripts/cross_validate_scoring.py --answers data/step2/answers_qwen_rag.csv
```

It tunes the regularisation strength (C) with nested cross-validation, repeats it 20 times, and draws a learning curve.
Results go to `outputs/cross_validation_qwen_rag.txt` and the `learning_curve_` and `regularisation_` charts. It is
analysis only: the saved scoring in `models/` is not changed.

## Run the tests

The quick tests take a few seconds:

```bash
pytest
```

The slow test uses the real reading model on the example screenshot (Ollama must be open):

```bash
pytest -m slow
```

Every push to GitHub also runs the code-style checks (ruff) and the quick tests automatically, using GitHub Actions (`.github/workflows/tests.yml`). The badge at the top of this page shows whether the latest run passed.

---

## Folder map

```
app.py                         Starts the Streamlit app and links its four pages
app_pages/
  home.py                      Why it matters: UK ticket fraud figures, with sources
  check.py                     Check a listing: the checker's screens and buttons (no checking logic)
  how_it_works.py              How it works
  spot_the_scam.py             Spot the scam: warning signs for users
scam_checker/
  step1.py                     Runs Step 1 from start to finish
  step2.py                     Runs Steps 2 and 3 in the app: questions with RAG, then the verdict
  local_ai.py                  Talks to the Qwen model through Ollama (used for reading and for names)
  advice.py                    Next steps shown with the verdict
  prompt_injection.py          Flags text that tries to give the AI orders (shown in developer mode)
  check_log.py                 Privacy-safe check log (time, models, result; never the text)
  experience_log.py            Saves the anonymous 'How was your experience?' face (time, face, risk shown)
  screenshot/
    image_prep.py              Open, crop, trim the app bars, shrink and fingerprint the image
    ocr.py                     Read text with Qwen3.5 4B through Ollama; remember results so nothing is read twice
  privacy/
    cleaner.py                 Runs every cleaning stage and counts what was removed
    clutter.py                 Timestamps and app words
    patterns.py                Emails, @handles, phone, bank and card numbers
    names.py                   Removes names (spaCy plus the AI), keeping the artist
    ai_names.py                Asks the Qwen model which words are people's names
    protected_words.py         Words that are never removed (payment, platform, venue)
  context/
    artists.py                 Artist suggestions and forgiving name matching
    where_found.py             The "Where did you find the tickets?" options
    link_check.py              Checks whether a website looks fake, without opening it
    website_records.py         Public-record lookups: registration date, certificates, Google's scam list
    known_sites.py             Known ticket, resale and social sites, and risky address endings
    seller.py                  How you met the seller, followers and account age
    event_details.py           Reads the venue and date from the listing
    event_check.py             Checks them on Ticketmaster and Skiddle
  scoring/                     Step 2
    questions.py               The 21 yes/no questions, each with a source
    ask_ai.py                  Asks the AI model the questions
    library.py                 Finds the 3 most similar hand-checked listings for the prompt (RAG)
    step1_signals.py           Points for the Step 1 answers (fixed, from evidence)
    scorer.py                  Logistic regression, warning level by cost, reasons
    compare.py                 Picks the winning model using the judging rules
data/artist_suggestions.txt    Artists suggested while typing (add more any time)
data/step2/                    200 tagged examples: practice set, locked test set, AI answers
examples/                      A made-up screenshot for demos and tests
scripts/                       Example screenshot, evidence, and the Step 2 scripts
docs/                          Removal example, Step 2 questions, Step 1 points, judging rules
tests/                         Automatic tests
```

## Privacy by design

- **Text is read on this computer.** No screenshot or listing text is sent online. Only the artist's name (and the month) goes to Ticketmaster and Skiddle for the event check.
- **Removal happens straight after reading,** inside one function, so the uncleaned text is never shown or saved.
- **The app only counts what it removed** ("1 × phone number"). It never keeps the removed details.
- **Remembered reading results belong to one visitor only.** If the app is put online, one person's screenshot is never kept where another visitor could reach it.
- **The experience rating is anonymous.** After each check the user can tap a good, okay or bad face. Only the time, the face and the risk level shown are saved, in `logs/experience.csv` on this computer. It is a satisfaction measure only and is never used to score listings or train the model.
- **Links are never opened.** Only the website's address is checked against public records, and only the address is sent, never the full link.

See [`docs/redaction_example.md`](docs/redaction_example.md) for a real before-and-after run. To recreate it (Ollama must be open):

```bash
python scripts/make_redaction_example.py
```

## Earlier version (v2)

v3 replaced an earlier version, v2, which is kept for reference at
[orelafifo/ticket-scam-checker](https://github.com/orelafifo/ticket-scam-checker) (final version v2.6).
v2 used rules and a supervised model with a small sentence-meaning model (MiniLM), but no large
language model. It asked the user many questions and needed far more real scam examples than were
available, so v3 was rebuilt around a local large language model that answers fixed yes/no questions.

Both versions were run on the same 40 unseen posts (v3's blind test 1, v3 text only):

| | v2.6 | v3 |
|---|---|---|
| Scams caught | 11/20 | 15/20 |
| False alarms | 1/20 | 5/20 |
| Total correct | 30/40 | 30/40 |
| AUC | 0.80 | 0.91 |

The overall accuracy is the same (McNemar's exact test, p = 1.0). To rerun the comparison:
`python scripts/compare_v26_v3.py` (reads `data/step2/v26_blind_test_1_predictions.csv`, writes
`outputs/v26_vs_v3_blind_test_1.txt`).

## Known limits

- **False alarms on genuine listings.** On blind test 2 (20 unseen posts, the frozen checker) it caught 7/10 scams and warned on 3/10 genuine listings. If 5% of listings were scams, about 1 in 9 warnings would be a real scam (`outputs/real_scam_share.txt`). An earlier run on blind test 1 warned on 13/20 genuine listings, because the Step 1 answers gave points for normal resale situations (e.g. a stranger's public post) and counted one situation twice. That was fixed before the checker was frozen (`docs/step2_step1_weights.md`).
- **Small test sets.** The blind tests have 40 and 20 examples, so the results have wide ranges (blind test 2 AUC 0.77, 95% range 0.55 to 0.96), and v3 is not significantly better than v2.6 on the same 40 posts (McNemar p = 1.0).
- **Limited training data.** The scoring learned from 143 music examples. 68 of the 100 scams were rebuilt from news stories rather than quoted word for word, and 33 genuine posts were written for the project (`data/step2/README.md`).
- **Personal details can still be missed.** spaCy and Qwen together find names, but an unusual name or a username without an @ can slip through. The app bars are only trimmed automatically when the user doesn't crop.
- **The AI can misread the screenshot.** Qwen3.5 4B copies the text out of the image and can misread or skip small or stylised text. Users don't see the cleaned text (only developer mode shows it), so they can't spot a misreading.
- **Runs on one computer only.** It needs the Ollama app and a 4 GB model on the same machine, and a check takes about 13 seconds, so it can't be put online as it is.
- **UK and English only.** Names are found with spaCy's English model, and the event check searches UK events on Ticketmaster and Skiddle.
