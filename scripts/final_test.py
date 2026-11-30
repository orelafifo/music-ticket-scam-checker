"""The final test: the whole checker, run ONCE on the 40 locked examples.

Rules: docs/step2_final_test_rules.md (written before the locked set was opened).

    python scripts/final_test.py --try-on-practice 3   # check it works, on practice examples only
    python scripts/final_test.py --lock                 # after checking the Step 1 details: record fingerprints
    python scripts/final_test.py                        # the final test (once)
    python scripts/final_test.py --check data/step2/extra_check.csv   # extra check after the final test
    python scripts/final_test.py --blind2 --lock        # blind test 2: lock the new examples and the code
    python scripts/final_test.py --blind2               # blind test 2 (once)

The extra check runs the same pipeline on made-up examples that have every Step 1 field filled and their
own label column. It can be run again, and saves to outputs/extra_check_*, never over the final test results.

Results are reported two ways on the same 40: text only (AI answers + scoring) and full pipeline
(plus the Step 1 points). The event check and website records are not used (see the rules).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scam_checker.context.link_check import NO_LOOKUPS, check_link  # noqa: E402
from scam_checker.context.seller import SellerAccount, SellerSource  # noqa: E402
from scam_checker.scoring.ask_ai import make_asker, parse_reply, prompt_for, remove_bracket_notes  # noqa: E402
from scam_checker.scoring.library import Library  # noqa: E402
from scam_checker.scoring.questions import QUESTION_IDS, QUESTIONS  # noqa: E402
from scam_checker.scoring.scorer import (  # noqa: E402
    COST_MISSED_SCAM_GBP,
    REAL_WORLD_SCAM_RATE,
    ScoringModel,
    expected_cost_per_check,
    make_consistent,
)
from scam_checker.scoring.step1_signals import step1_signals  # noqa: E402
from scam_checker.step1 import Step1Result  # noqa: E402
from scripts.run_ai_answers import ask_with_retries, percentile, start_energy_meter  # noqa: E402

LOCKED = Path("data/step2/locked_test_set.csv")
STEP1_DETAILS = Path("data/step2/locked_test_step1.csv")
PRACTICE = Path("data/step2/practice_set.csv")
LOCK_FILE = Path("data/step2/final_test_lock.json")
SCORING_FILE = Path("models/scoring_qwen_rag.json")
OUT = Path("outputs")
BLIND2 = Path("data/step2/blind_test_2.csv")
BLIND2_LOCK = Path("data/step2/blind_test_2_lock.json")
# Blind test 2 also locks the code that decides the result, so it's on record that nothing changed after collection.
BLIND2_CODE = [
    Path("scam_checker/scoring/questions.py"),
    Path("scam_checker/scoring/ask_ai.py"),
    Path("scam_checker/scoring/step1_signals.py"),
    Path("data/step2/rag_library.csv"),
]
RESULTS = OUT / "final_test_results.csv"
SUMMARY = OUT / "final_test_summary.json"
COST_FALSE_ALARM_GBP = 20


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion (Wilson), as percentages."""
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return round(100 * (centre - half), 1), round(100 * (centre + half), 1)


def step1_for(example: dict[str, str], details: dict[str, str] | None) -> Step1Result:
    details = details or {}
    link = check_link(details["link"], NO_LOOKUPS) if details.get("link") else None  # address only, no records
    return Step1Result(
        artist="",
        where_found=details.get("where_found", ""),
        cleaned_text=remove_bracket_notes(example["text"]),
        link=link,
        seller_source=SellerSource[details.get("seller_source") or "UNKNOWN"],
        seller_account=SellerAccount(
            follower_count=int(float(details["followers"])) if details.get("followers") else None,
            account_age_months=int(details["account_age_months"]) if details.get("account_age_months") else None,
        ),
        event=None,  # not used in the final test: these are past events
    )


def ask(asker, library: Library, text: str) -> tuple[dict[str, str], bool, float]:
    """Ask once, and once more if the reply is broken. Still broken: answers stay "unclear"."""
    prompt = prompt_for(text, QUESTIONS, similar=library.similar(text))
    seconds = 0.0
    for _ in range(2):
        reply, took = ask_with_retries(asker, prompt)
        seconds += took
        result = parse_reply(reply, QUESTIONS)
        if result.valid:
            break
    return make_consistent(result.answers), result.valid, seconds


def run(examples: list[dict[str, str]], details: dict[str, dict[str, str]], scoring: ScoringModel) -> list[dict]:
    asker, library = make_asker("qwen"), Library.load()
    print("Warming up (loading the model; not timed)...")
    asker.ask(prompt_for("Warm-up: 1 ticket for sale."))
    rows = []
    for number, example in enumerate(examples, start=1):
        text = remove_bracket_notes(example["text"])
        answers, valid, seconds = ask(asker, library, text)
        text_only = scoring.verdict(answers)
        signals = step1_signals(step1_for(example, details.get(example["id"])))
        full = scoring.verdict(answers, signals)
        rows.append(
            {
                "id": example["id"],
                "label": example["label"],
                "valid": valid,
                "seconds": round(seconds, 2),
                "score_text_only": text_only.scam_probability,
                "warning_text_only": text_only.warning,
                "score_full": full.scam_probability,
                "warning_full": full.warning,
                "step1_points": signals.total_points,
                "yes_answers": "; ".join(q for q in QUESTION_IDS if answers.get(q) == "yes"),
            }
        )
        print(f"  {number}/{len(examples)} {example['id']}  {seconds:.1f}s  {'ok' if valid else 'NOT VALID'}")
    return rows


def summarise(rows: list[dict], scoring: ScoringModel) -> dict:
    scams = [r for r in rows if r["label"] == "1"]
    genuine = [r for r in rows if r["label"] == "0"]
    summary = {"examples": len(rows), "valid_percent": round(100 * sum(r["valid"] for r in rows) / len(rows), 1)}
    for kind in ("text_only", "full"):
        caught = sum(r[f"warning_{kind}"] for r in scams)
        alarms = sum(r[f"warning_{kind}"] for r in genuine)
        summary[kind] = {
            "scams_caught": f"{caught}/{len(scams)}",
            "scams_caught_95ci_percent": wilson(caught, len(scams)) if scams else None,
            "false_alarms": f"{alarms}/{len(genuine)}",
            "false_alarms_95ci_percent": wilson(alarms, len(genuine)) if genuine else None,
            "cost_per_check_gbp": round(
                expected_cost_per_check(
                    1 - caught / len(scams) if scams else 0,
                    alarms / len(genuine) if genuine else 0,
                    COST_MISSED_SCAM_GBP,
                    COST_FALSE_ALARM_GBP,
                    REAL_WORLD_SCAM_RATE,
                ),
                2,
            ),
        }
    seconds = [r["seconds"] for r in rows]
    summary["seconds_typical_p50"] = percentile(seconds, 0.50)
    summary["seconds_slow_case_p95"] = percentile(seconds, 0.95)
    summary["warning_level"] = scoring.warning_level
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lock", action="store_true", help="record the fingerprints of the test files")
    parser.add_argument("--try-on-practice", type=int, metavar="N", help="check it works on N practice examples")
    parser.add_argument("--check", type=Path, metavar="FILE", help="extra check on made-up examples (after the test)")
    parser.add_argument("--blind2", action="store_true", help="blind test 2 on new real examples (run once)")
    args = parser.parse_args()
    if args.blind2:
        blind_test_2(args.lock)
        return
    files = {path.name: path for path in (LOCKED, STEP1_DETAILS, SCORING_FILE)}

    if args.lock:
        LOCK_FILE.write_text(json.dumps({name: fingerprint(path) for name, path in files.items()}, indent=2))
        print(f"Locked: {LOCK_FILE}. Commit it now, before running the final test.")
        return

    scoring = ScoringModel.load(SCORING_FILE)
    if args.check:
        examples = read_csv(args.check)
        rows = run(examples, {row["id"]: row for row in examples}, scoring)
        summary = summarise(rows, scoring)
        save(rows, summary, OUT / "extra_check_results.csv", OUT / "extra_check_summary.json")
        return
    if args.try_on_practice:
        practice = [r for r in read_csv(PRACTICE) if r["music_event"] == "yes"][: args.try_on_practice]
        rows = run(practice, {}, scoring)  # no Step 1 details for practice examples
        print(json.dumps(summarise(rows, scoring), indent=2))
        print("That was a check on practice examples only. Nothing was saved.")
        return

    if RESULTS.exists():
        raise SystemExit(f"The final test has already been run ({RESULTS}). It is only run once.")
    if not LOCK_FILE.exists():
        raise SystemExit("Lock the test files first: python scripts/final_test.py --lock (then commit).")
    locked = json.loads(LOCK_FILE.read_text())
    changed = [name for name, path in files.items() if locked.get(name) != fingerprint(path)]
    if changed:
        raise SystemExit(f"Stopped: these files changed after they were locked: {', '.join(changed)}")

    details = {row["id"]: row for row in read_csv(STEP1_DETAILS)}
    tracker = start_energy_meter("final-test")
    rows = run(read_csv(LOCKED), details, scoring)
    summary = summarise(rows, scoring)
    if tracker:
        tracker.stop()
        summary["energy_kwh_per_check"] = round(tracker.final_emissions_data.energy_consumed / len(rows), 6)
    save(rows, summary, RESULTS, SUMMARY)


def blind_test_2(lock: bool) -> None:
    files = {str(path): path for path in (BLIND2, SCORING_FILE, *BLIND2_CODE)}
    if lock:
        BLIND2_LOCK.write_text(json.dumps({name: fingerprint(path) for name, path in files.items()}, indent=2))
        print(f"Locked: {BLIND2_LOCK}. Commit it now, before running blind test 2.")
        return
    results, summary_file = OUT / "blind_test_2_results.csv", OUT / "blind_test_2_summary.json"
    if results.exists():
        raise SystemExit(f"Blind test 2 has already been run ({results}). It is only run once.")
    if not BLIND2_LOCK.exists():
        raise SystemExit("Lock first: python scripts/final_test.py --blind2 --lock (then commit).")
    locked = json.loads(BLIND2_LOCK.read_text())
    changed = [name for name, path in files.items() if locked.get(name) != fingerprint(path)]
    if changed:
        raise SystemExit(f"Stopped: these files changed after they were locked: {', '.join(changed)}")
    examples = read_csv(BLIND2)
    scoring = ScoringModel.load(SCORING_FILE)
    tracker = start_energy_meter("blind-test-2")
    rows = run(examples, {row["id"]: row for row in examples}, scoring)
    summary = summarise(rows, scoring)
    if tracker:
        tracker.stop()
        summary["energy_kwh_per_check"] = round(tracker.final_emissions_data.energy_consumed / len(rows), 6)
    save(rows, summary, results, summary_file)


def save(rows: list[dict], summary: dict, results: Path, summary_file: Path) -> None:
    results.parent.mkdir(exist_ok=True)
    with results.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary_file.write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    print(f"Saved {results} and {summary_file}.")


if __name__ == "__main__":
    main()
