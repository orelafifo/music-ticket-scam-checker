"""Extra metrics for the report, from the saved results (the checker is not run or changed).

    python scripts/report_metrics.py

1. Baselines: cost per check of v3 against two simple alternatives, at a 5% scam rate:
     do nothing (never warn)   = every scam missed       = 5% x £432
     warn on everything        = every genuine post flagged = 95% x £20
   and the money v3 saves per 1,000 checks compared with doing nothing.
2. AUC for each test: the chance that a random scam gets a higher score than a random genuine post,
   at any warning level, not only the chosen 50%. 0.5 = guessing, 1.0 = perfect.
   Its 95% range comes from 2,000 bootstrap resamples (seed 2026).

Saves:
  outputs/report_metrics.csv              baselines, savings and AUC per test
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from scam_checker.scoring.questions import Direction, questions_answered  # noqa: E402
from scam_checker.scoring.scorer import (  # noqa: E402
    COST_MISSED_SCAM_GBP,
    REAL_WORLD_SCAM_RATE,
    ScoringModel,
    answers_to_numbers,
    cross_validated_probabilities,
)
from scripts.train_scoring import load_training_rows  # noqa: E402

OUT = Path("outputs")
ANSWERS = Path("data/step2/answers_qwen_rag.csv")
SCORING = Path("models/scoring_qwen_rag.json")
COST_FALSE_ALARM_GBP = 20
SERIES = [
    "Practice, 143 (cross-validated, not blind)",
    "Blind test 1, text only",
    "Blind test 1, full pipeline",
    "Blind test 2 (text only = full pipeline)",
]


def practice_scores(scoring: ScoringModel) -> tuple[np.ndarray, np.ndarray]:
    """Cross-validated scores: each practice example scored by a model that never saw it."""
    rows, labels, groups = load_training_rows(ANSWERS)
    questions = questions_answered(rows[0])
    x = np.array([answers_to_numbers(row, [q.id for q in questions]) for row in rows])
    signs = np.array([1 if q.direction is Direction.RED_FLAG else -1 for q in questions])
    del scoring
    return np.array(labels), cross_validated_probabilities(x, np.array(labels), groups, signs)


def test_scores(name: str, kind: str) -> tuple[np.ndarray, np.ndarray]:
    with (OUT / f"{name}_results.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    return np.array([int(r["label"]) for r in rows]), np.array([float(r[f"score_{kind}"]) for r in rows])


def bootstrap_auc(y: np.ndarray, scores: np.ndarray, resamples: int = 2000) -> tuple[float, float]:
    rng, aucs = np.random.default_rng(2026), []
    for _ in range(resamples):
        pick = rng.integers(0, len(y), len(y))
        if len(set(y[pick])) == 2:  # a resample needs both scams and genuine posts
            aucs.append(roc_auc_score(y[pick], scores[pick]))
    return round(float(np.percentile(aucs, 2.5)), 2), round(float(np.percentile(aucs, 97.5)), 2)


def cost_per_check(caught_rate: float, false_alarm_rate: float) -> float:
    missed = REAL_WORLD_SCAM_RATE * (1 - caught_rate) * COST_MISSED_SCAM_GBP
    return missed + (1 - REAL_WORLD_SCAM_RATE) * false_alarm_rate * COST_FALSE_ALARM_GBP


def main() -> None:
    scoring = ScoringModel.load(SCORING)
    level = scoring.warning_level
    data = [
        practice_scores(scoring),
        test_scores("final_test", "text_only"),
        test_scores("final_test", "full"),
        test_scores("blind_test_2", "full"),
    ]

    do_nothing = cost_per_check(0, 0)
    warn_all = cost_per_check(1, 1)
    table = []
    for name, (y, scores) in zip(SERIES, data, strict=True):
        auc = roc_auc_score(y, scores)
        low, high = bootstrap_auc(y, scores)
        warned = scores >= level
        caught, alarms = warned[y == 1].mean(), warned[y == 0].mean()
        cost = cost_per_check(caught, alarms)
        table.append(
            {
                "test": name,
                "auc": round(auc, 2),
                "auc_95_range": f"{low:.2f}-{high:.2f}",
                "scams_caught": f"{caught:.0%}",
                "false_alarms": f"{alarms:.0%}",
                "cost_per_check_gbp": round(cost, 2),
                "do_nothing_gbp": round(do_nothing, 2),
                "warn_on_everything_gbp": round(warn_all, 2),
                "saved_per_1000_checks_vs_do_nothing_gbp": round(1000 * (do_nothing - cost)),
            }
        )

    with (OUT / "report_metrics.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(f"Saved {OUT / 'report_metrics.csv'}\n")
    short = ["Practice (not blind)", "Blind test 1, text only", "Blind test 1, full pipeline", "Blind test 2"]
    print("Table 1: AUC (0.5 = guessing, 1.0 = perfect)\n")
    print(f"{'Test':30} {'AUC':>5} {'95% range':>11}")
    for name, row in zip(short, table, strict=True):
        print(f"{name:30} {row['auc']:>5.2f} {row['auc_95_range']:>11}")
    print(f"\nTable 2: Cost per check and money saved (5% scam rate, warning level {level:.0%})\n")
    print(f"{'Test':30} {'Cost per check':>15} {'Saved per 1,000 checks':>23}")
    print(f"{'Do nothing (never warn)':30} {'£' + format(do_nothing, '.2f'):>15} {'-':>23}")
    warn_all_saved = "£" + format(round(1000 * (do_nothing - warn_all)), ",")
    print(f"{'Warn on everything':30} {'£' + format(warn_all, '.2f'):>15} {warn_all_saved:>23}")
    for name, row in zip(short, table, strict=True):
        cost = "£" + format(row["cost_per_check_gbp"], ".2f")
        saved = "£" + format(row["saved_per_1000_checks_vs_do_nothing_gbp"], ",")
        print(f"{name:30} {cost:>15} {saved:>23}")


if __name__ == "__main__":
    main()
