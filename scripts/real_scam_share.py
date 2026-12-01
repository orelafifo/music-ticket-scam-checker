"""What share of warnings would be real scams if only 5% of listings checked are scams (Bayes' theorem).

    python scripts/real_scam_share.py

The tests use about as many scams as genuine posts, but in real life scams are rare (5% assumed, the same
rate used to choose the warning level). Bayes' theorem turns "how often the checker catches scams" and
"how often it wrongly warns about genuine posts" into "how often a warning is right" at that real-world rate.
This is the positive predictive value (PPV), or precision at a 5% base rate.

Example, 1,000 real listings, 50 scams and 950 genuine, a checker that catches 75% and wrongly warns on 25%:
    real warnings  = 50 x 0.75  = 37.5
    false warnings = 950 x 0.25 = 237.5
    share of warnings that are real scams = 37.5 / (37.5 + 237.5) = 14%

Reads the saved results only; it doesn't run or change the checker.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scam_checker.scoring.scorer import REAL_WORLD_SCAM_RATE  # noqa: E402

OUT = Path("outputs")


def real_scam_share(caught_rate: float, false_alarm_rate: float, scam_rate: float = REAL_WORLD_SCAM_RATE) -> float:
    """Bayes' theorem: P(scam | warning) = P(warning | scam) P(scam) / P(warning)."""
    real_warnings = caught_rate * scam_rate  # P(warning | scam) x P(scam)
    false_warnings = false_alarm_rate * (1 - scam_rate)  # P(warning | genuine) x P(genuine)
    if real_warnings + false_warnings == 0:
        return 0.0
    return real_warnings / (real_warnings + false_warnings)


def rate(fraction: str) -> float:
    """'15/20' -> 0.75"""
    hits, total = (int(x) for x in fraction.split("/"))
    return hits / total


def rows() -> list[tuple[str, str, str]]:
    """(test, scams caught, false alarms) for every saved result."""
    found = []
    with (OUT / "sensitivity_qwen_rag.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["false_alarm_cost_gbp"] == "20":  # the cost the warning level was chosen at
                found.append(
                    (
                        "Practice, 143 (cross-validated, not blind)",
                        f"{row['scams_caught']}/{row['scams_total']}",
                        f"{row['false_alarms']}/{row['genuine_total']}",
                    )
                )
    tests = [
        ("final_test", "Blind test 1, 40"),
        ("extra_check", "Extra check, 20 (not blind)"),
        ("blind_test_2", "Blind test 2, 20"),
    ]
    for key, name in tests:
        path = OUT / f"{key}_summary.json"
        if not path.exists():
            continue
        summary = json.loads(path.read_text())
        for kind, label in (("text_only", "text only"), ("full", "full pipeline")):
            found.append((f"{name}, {label}", summary[kind]["scams_caught"], summary[kind]["false_alarms"]))
    return found


def main() -> None:
    print(f"Share of warnings that would be real scams if {REAL_WORLD_SCAM_RATE:.0%} of listings are scams\n")
    print(f"{'Test':52} {'Caught':>8} {'False alarms':>13} {'Real scams':>11}")
    for test, caught, alarms in rows():
        share = real_scam_share(rate(caught), rate(alarms))
        print(f"{test:52} {caught:>8} {alarms:>13} {share:>10.1%}")


if __name__ == "__main__":
    main()
