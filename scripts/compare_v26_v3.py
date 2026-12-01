"""v2.6 against v3 (text only) on blind test 1: the same 40 posts (20 scams, 20 genuine).

    python scripts/compare_v26_v3.py

Reads two saved results files (nothing is re-run):
  data/step2/v26_blind_test_1_predictions.csv   v2.6, run in the old repo (run_v26_blind_test.py)
  outputs/final_test_results.csv                v3 text only, from blind test 1

Prints the table and saves it to outputs/v26_vs_v3_blind_test_1.txt.
McNemar's exact test compares the posts where only one version was right.
Cost per check uses the same figures as v3: £432 missed scam, £20 false alarm, 5% scams.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scam_checker.scoring.scorer import COST_MISSED_SCAM_GBP, REAL_WORLD_SCAM_RATE  # noqa: E402

V26 = Path("data/step2/v26_blind_test_1_predictions.csv")
V3 = Path("outputs/final_test_results.csv")
OUT = Path("outputs/v26_vs_v3_blind_test_1.txt")
COST_FALSE_ALARM_GBP = 20


def read(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return {row["id"]: row for row in csv.DictReader(file)}


def auc(labels: list[int], scores: list[float]) -> float:
    """Chance that a random scam scores higher than a random genuine post (ties count half)."""
    scams = [s for s, y in zip(scores, labels, strict=True) if y == 1]
    genuine = [s for s, y in zip(scores, labels, strict=True) if y == 0]
    wins = sum((a > b) + 0.5 * (a == b) for a in scams for b in genuine)
    return wins / (len(scams) * len(genuine))


def summary(labels: list[int], warned: list[int], scores: list[float]) -> dict[str, str]:
    caught = sum(w and y for w, y in zip(warned, labels, strict=True))
    alarms = sum(w and not y for w, y in zip(warned, labels, strict=True))
    scams, genuine = sum(labels), len(labels) - sum(labels)
    precision = caught / max(caught + alarms, 1)
    recall = caught / scams
    f1 = 2 * precision * recall / max(precision + recall, 1e-9)
    cost = REAL_WORLD_SCAM_RATE * (1 - recall) * COST_MISSED_SCAM_GBP
    cost += (1 - REAL_WORLD_SCAM_RATE) * (alarms / genuine) * COST_FALSE_ALARM_GBP
    correct = caught + genuine - alarms
    return {
        "Scams caught": f"{caught}/{scams} ({recall:.0%})",
        "False alarms": f"{alarms}/{genuine} ({alarms / genuine:.0%})",
        "Precision": f"{precision:.0%}",
        "F1": f"{f1:.0%}",
        "Total correct": f"{correct}/{len(labels)}",
        "AUC": f"{auc(labels, scores):.2f}",
        "Cost per check": f"£{cost:.2f}",
    }


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2**n)


def main() -> None:
    v26, v3 = read(V26), read(V3)
    ids = list(v26)
    assert sorted(ids) == sorted(v3), "the two files must hold the same 40 posts"
    labels = [int(v26[i]["label"]) for i in ids]
    assert labels == [int(v3[i]["label"]) for i in ids], "labels don't match"
    w26 = [int(v26[i]["v26_warning"]) for i in ids]
    w3 = [int(v3[i]["warning_text_only"] == "True") for i in ids]
    s26 = [float(v26[i]["v26_score"]) for i in ids]
    s3 = [float(v3[i]["score_text_only"]) for i in ids]

    a, b = summary(labels, w26, s26), summary(labels, w3, s3)
    only_v3 = sum((x == y) and (z != y) for x, y, z in zip(w3, labels, w26, strict=True))
    only_v26 = sum((z == y) and (x != y) for x, y, z in zip(w3, labels, w26, strict=True))

    lines = [f"v2.6 vs v3 (text only) on blind test 1: the same {len(ids)} posts ({sum(labels)} scams)", ""]
    lines.append(f"{'':16}{'v2.6':>16}{'v3 text only':>16}")
    lines += [f"{name:16}{a[name]:>16}{b[name]:>16}" for name in a]
    lines += [
        "",
        "McNemar's exact test (posts where only one version was right)",
        f"  v3 right, v2.6 wrong: {only_v3}",
        f"  v2.6 right, v3 wrong: {only_v26}",
        f"  p = {mcnemar_exact(only_v3, only_v26):.3f}  (below 0.05 = a real difference in accuracy)",
    ]
    text = "\n".join(lines)
    print(text)
    OUT.write_text(text + "\n", encoding="utf-8")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
