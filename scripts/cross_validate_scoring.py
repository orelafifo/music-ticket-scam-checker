"""Cross-validate the Step 2 scoring with tuned regularisation, and draw a learning curve.

Analysis only: this script does NOT change the saved scoring (models/*.json), the app or
the blind tests. It answers two questions for the report:

1. How well does the scoring do on examples it never saw, when the regularisation strength
   (C in logistic regression) is tuned properly instead of left at the default C = 1?
   Nested cross-validation:
   - Outer loop: the 143 music practice examples are split into 5 parts (examples from the
     same source always stay together). The scoring learns from 4 parts and is tested on
     the 5th, five times, so every example is judged once by a scoring that never saw it.
   - Inner loop: inside the 4 learning parts only, C is picked by a second 5-part
     cross-validation (lowest log loss, i.e. the most honest probabilities). The warning
     level is then picked the same way as train_scoring.py (cheapest at a false alarm
     cost of £20, a missed scam costs £432, 5% of checks are scams).
   - The whole thing is repeated 20 times with different random splits, so the results
     come with a range instead of one lucky (or unlucky) number.
   The deployed setting (C = 1) goes through exactly the same splits, for a fair comparison.

2. Would more data help? Learning curve: the same nested test, but the scoring only learns
   from 30, 50, 70, 90 or all ~114 of the learning examples (4/5 of 143, because the
   other 1/5 is always kept back for testing).

Every fit follows the same direction rule as the real scoring: a red flag can only add risk,
a good sign can only lower it, otherwise it is set to 0.

Usage:
    python scripts/cross_validate_scoring.py --answers data/step2/answers_qwen_rag.csv
Saves outputs/cross_validation_<model>.csv / .txt, outputs/learning_curve_<model>.csv / .png
and outputs/regularisation_<model>.png.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from train_scoring import DISPLAY_NAMES, load_training_rows  # noqa: E402

from scam_checker.scoring.questions import Direction, questions_answered  # noqa: E402
from scam_checker.scoring.scorer import (  # noqa: E402
    COST_MISSED_SCAM_GBP,
    REAL_WORLD_SCAM_RATE,
    answers_to_numbers,
    choose_warning_level,
)

C_TO_TRY = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 100.0)
DEPLOYED_C = 1.0  # the C used by scam_checker/scoring/scorer.py
COST_FALSE_ALARM_GBP = 20.0  # the cost Orela picked for the saved scoring (models/scoring_qwen_rag.json)
REPEATS = 20
FOLDS = 5
TRAINING_SIZES = (30, 50, 70, 90)  # plus "all" (every learning example in the outer fold)
OUT = Path("outputs")


def fit_following_directions(x: np.ndarray, y: np.ndarray, signs: np.ndarray, c: float) -> tuple[np.ndarray, float]:
    """Same as scorer.fit_following_directions, but with the regularisation strength C as a setting.

    (A copy, so the real scoring code is left exactly as it is.) With c=1.0 it gives the
    same weights as the deployed scoring; tests/test_cross_validate_scoring.py checks this.
    """
    used = list(range(x.shape[1]))
    while True:
        model = LogisticRegression(C=c, max_iter=1000).fit(x[:, used], y) if used else None
        coefs = model.coef_[0] if model is not None else np.array([])
        wrong = [used[i] for i, w in enumerate(coefs) if w * signs[used[i]] < 0]
        if not wrong:
            weights = np.zeros(x.shape[1])
            weights[used] = coefs
            return weights, float(model.intercept_[0]) if model is not None else 0.0
        used = [i for i in used if i not in wrong]


def probabilities(weights: np.ndarray, intercept: float, x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(intercept + x @ weights)))


def inner_probabilities(x, y, groups, signs, c: float, seed: int) -> np.ndarray:
    """Cross-validated probabilities inside the learning examples only (the inner loop)."""
    result = np.zeros(len(y))
    splitter = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=seed)
    for train_rows, test_rows in splitter.split(x, y, groups):
        weights, intercept = fit_following_directions(x[train_rows], y[train_rows], signs, c)
        result[test_rows] = probabilities(weights, intercept, x[test_rows])
    return result


def pick_c(x, y, groups, signs, seed: int, c_values=C_TO_TRY) -> tuple[float, dict[float, np.ndarray]]:
    """The C with the lowest inner cross-validated log loss. On a tie the smaller C (simpler) wins."""
    inner = {c: inner_probabilities(x, y, groups, signs, c, seed) for c in c_values}
    losses = {c: log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)) for c, p in inner.items()}
    best = min(c_values, key=lambda c: (round(losses[c], 6), c))
    return best, inner


def train_and_test(x_train, y_train, g_train, x_test, signs, seed: int, tune: bool):
    """Learn on one outer training part (picking C and the warning level inside it), score the test part."""
    if tune:
        c, inner = pick_c(x_train, y_train, g_train, signs, seed)
        inner_p = inner[c]
    else:
        c = DEPLOYED_C
        inner_p = inner_probabilities(x_train, y_train, g_train, signs, c, seed)
    level, _ = choose_warning_level(inner_p, y_train, COST_MISSED_SCAM_GBP, COST_FALSE_ALARM_GBP, REAL_WORLD_SCAM_RATE)
    weights, intercept = fit_following_directions(x_train, y_train, signs, c)
    return probabilities(weights, intercept, x_test), level, c


@dataclass
class RepeatResult:
    auc: float
    scams_caught: int
    false_alarms: int


def subsample(rows: np.ndarray, y: np.ndarray, size: int | None, rng: np.random.Generator) -> np.ndarray:
    """A random subset of the learning rows with the same share of scams (size None = all of them)."""
    if size is None or size >= len(rows):
        return rows
    scams, genuine = rows[y[rows] == 1], rows[y[rows] == 0]
    n_scams = round(size * len(scams) / len(rows))
    return np.concatenate(
        [rng.choice(scams, n_scams, replace=False), rng.choice(genuine, size - n_scams, replace=False)]
    )


def nested_cv(x, y, groups, signs, tune: bool, size: int | None = None, repeats: int = REPEATS):
    """Repeated nested cross-validation. Returns one result per repeat and the C picked in every outer fold."""
    groups = np.asarray(groups)
    results, picked = [], []
    for repeat in range(repeats):
        seed = 2026 + repeat
        rng = np.random.default_rng(seed)
        outer_p = np.zeros(len(y))
        flagged = np.zeros(len(y), dtype=bool)
        splitter = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=seed)
        for train_rows, test_rows in splitter.split(x, y, groups):
            train_rows = subsample(train_rows, y, size, rng)
            p, level, c = train_and_test(
                x[train_rows], y[train_rows], groups[train_rows], x[test_rows], signs, seed, tune
            )
            outer_p[test_rows] = p
            flagged[test_rows] = p >= level
            picked.append(c)
        results.append(
            RepeatResult(
                auc=float(roc_auc_score(y, outer_p)),
                scams_caught=int(flagged[y == 1].sum()),
                false_alarms=int(flagged[y == 0].sum()),
            )
        )
    return results, picked


def summarise(results: list[RepeatResult]) -> dict[str, float]:
    out = {}
    for name in ("auc", "scams_caught", "false_alarms"):
        values = np.array([getattr(r, name) for r in results], dtype=float)
        out[f"{name}_mean"] = round(float(values.mean()), 3)
        out[f"{name}_min"] = round(float(values.min()), 3)
        out[f"{name}_max"] = round(float(values.max()), 3)
    return out


def regularisation_curve(x, y, groups, signs, repeats: int = REPEATS) -> list[dict[str, float]]:
    """Plain (not nested) cross-validated AUC and log loss at every C, averaged over the repeats.

    Shows the shape of the choice: too small a C squashes every weight, too big a C overfits.
    """
    rows = []
    for c in C_TO_TRY:
        aucs, losses = [], []
        for repeat in range(repeats):
            p = inner_probabilities(x, y, groups, signs, c, 2026 + repeat)
            aucs.append(roc_auc_score(y, p))
            losses.append(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)))
        rows.append(
            {"C": c, "auc_mean": round(float(np.mean(aucs)), 3), "auc_min": round(float(np.min(aucs)), 3),
             "auc_max": round(float(np.max(aucs)), 3), "log_loss_mean": round(float(np.mean(losses)), 3)}
        )  # fmt: skip
    return rows


def save_csv(path: Path, rows: list[dict]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"
BLUE, ORANGE = "#2a78d6", "#eb6834"  # validated categorical slots 1-2 (same as the other charts)


def style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)


def save_learning_curve_chart(rows: list[dict], scams_total: int, genuine_total: int, model_key: str) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sizes = [r["training_examples"] for r in rows]
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.8), facecolor=SURFACE)
    left.fill_between(sizes, [r["auc_min"] for r in rows], [r["auc_max"] for r in rows], color=BLUE, alpha=0.15, lw=0)
    left.plot(sizes, [r["auc_mean"] for r in rows], color=BLUE, lw=2, marker="o", ms=6, mec=SURFACE, mew=2)
    for r in (rows[0], rows[-1]):
        left.annotate(f"{r['auc_mean']:.2f}", (r["training_examples"], r["auc_mean"]), textcoords="offset points",
                      xytext=(0, 9), ha="center", fontsize=8.5, color=INK)  # fmt: skip
    left.set_ylim(0.5, 1.0)
    left.set_title("AUC (1 = perfect ranking, 0.5 = guessing)", loc="left", fontsize=10, color=INK)
    for key, total, colour, name in (
        ("scams_caught", scams_total, BLUE, "Scams caught"),
        ("false_alarms", genuine_total, ORANGE, "False alarms"),
    ):
        mean = [100 * r[f"{key}_mean"] / total for r in rows]
        right.fill_between(sizes, [100 * r[f"{key}_min"] / total for r in rows],
                           [100 * r[f"{key}_max"] / total for r in rows], color=colour, alpha=0.15, lw=0)  # fmt: skip
        right.plot(sizes, mean, color=colour, lw=2, marker="o", ms=6, mec=SURFACE, mew=2, label=name)
        right.annotate(f"{name} {mean[-1]:.0f}%", (sizes[-1], mean[-1]), textcoords="offset points", xytext=(0, 9),
                       ha="right", fontsize=8.5, color=INK)  # fmt: skip
    right.set_ylim(0, 100)
    right.set_title("% of scams caught / % of genuine posts flagged", loc="left", fontsize=10, color=INK)
    right.legend(frameon=False, fontsize=8.5, loc="center right")
    for ax in (left, right):
        style(ax)
        ax.set_xticks(sizes)
        ax.set_xlabel("Practice examples the scoring learned from", fontsize=9, color=MUTED)
    fig.suptitle(f"Learning curve with tuned regularisation: {DISPLAY_NAMES.get(model_key, model_key)}", x=0.01,
                 ha="left", fontsize=11, color=INK)  # fmt: skip
    fig.text(0.01, 0.01, f"Nested cross-validation on 143 music practice examples, {REPEATS} repeats. "
             "Line = average, band = lowest to highest repeat.", fontsize=8, color=MUTED)  # fmt: skip
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    path = OUT / f"learning_curve_{model_key}.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return path


def save_comparison_chart(table: list[dict], scams_total: int, genuine_total: int, model_key: str) -> Path:
    """Tuned C against the deployed C = 1: scams caught and false alarms, average with the range of the repeats."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 3.8), facecolor=SURFACE)
    width = 0.36
    for i, row in enumerate(table):
        for offset, key, total, colour in (
            (-width / 2, "scams_caught", scams_total, BLUE),
            (width / 2, "false_alarms", genuine_total, ORANGE),
        ):
            mean, low, high = (100 * row[f"{key}_{part}"] / total for part in ("mean", "min", "max"))
            ax.bar(i + offset, mean, width - 0.04, color=colour, edgecolor=SURFACE, linewidth=2)
            ax.errorbar(i + offset, mean, yerr=[[mean - low], [high - mean]], color=INK, lw=1, capsize=4)
            ax.text(i + offset + width / 2 - 0.02, mean + 1.5, f"{row[f'{key}_mean']:.1f}/{total}", ha="right",
                    fontsize=8.5, color=INK)  # fmt: skip
    ax.set_xticks(
        range(len(table)),
        [f"{row['setting']}\nAUC {row['auc_mean']:.2f} ({row['auc_min']:.2f}-{row['auc_max']:.2f})" for row in table],
    )
    ax.set_ylim(0, 100)
    ax.set_ylabel("% of scams / % of genuine posts", fontsize=9, color=MUTED)
    style(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, ORANGE)]
    ax.legend(handles, ["Scams caught", "False alarms"], frameon=False, fontsize=8.5, loc="upper right", ncol=2)
    ax.set_title(f"Tuned vs deployed regularisation: {DISPLAY_NAMES.get(model_key, model_key)}", loc="left",
                 fontsize=11, color=INK)  # fmt: skip
    fig.text(0.01, 0.01, f"Nested cross-validation on 143 music practice examples, {REPEATS} repeats. "
             "Bar = average, line = lowest to highest repeat.", fontsize=8, color=MUTED)  # fmt: skip
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = OUT / f"cross_validation_{model_key}.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return path


def save_regularisation_chart(rows: list[dict], final_c: float, model_key: str) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cs = [r["C"] for r in rows]
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.6), facecolor=SURFACE)
    left.fill_between(cs, [r["auc_min"] for r in rows], [r["auc_max"] for r in rows], color=BLUE, alpha=0.15, lw=0)
    left.plot(cs, [r["auc_mean"] for r in rows], color=BLUE, lw=2, marker="o", ms=6, mec=SURFACE, mew=2)
    left.set_ylim(0.5, 1.0)
    left.set_title("Cross-validated AUC (higher is better)", loc="left", fontsize=10, color=INK)
    right.plot(cs, [r["log_loss_mean"] for r in rows], color=BLUE, lw=2, marker="o", ms=6, mec=SURFACE, mew=2)
    right.set_title("Cross-validated log loss (lower is better)", loc="left", fontsize=10, color=INK)
    for ax in (left, right):
        style(ax)
        ax.set_xscale("log")
        ax.set_xticks(cs, [f"{c:g}" for c in cs])
        ax.minorticks_off()
        ax.set_xlabel("C (small = strong regularisation, big = weak)", fontsize=9, color=MUTED)
        # Labels sit on the outer side of each line, so the two never overlap.
        tuned_right = final_c >= DEPLOYED_C
        marks = [(DEPLOYED_C, f"deployed C = {DEPLOYED_C:g}", not tuned_right)]
        if final_c != DEPLOYED_C:
            marks.append((final_c, f"tuned C = {final_c:g}", tuned_right))
        for c, label, on_right in marks:
            ax.axvline(c, color=MUTED, lw=1, ls="--")
            ax.annotate(
                label,
                (c, 1),
                xycoords=("data", "axes fraction"),
                xytext=(4 if on_right else -4, -12),
                textcoords="offset points",
                ha="left" if on_right else "right",
                fontsize=8,
                color=MUTED,
            )
    fig.suptitle(f"Choosing the regularisation strength: {DISPLAY_NAMES.get(model_key, model_key)}", x=0.01,
                 ha="left", fontsize=11, color=INK)  # fmt: skip
    fig.text(0.01, 0.01, f"5-fold cross-validation on all 143 music practice examples, {REPEATS} repeats.",
             fontsize=8, color=MUTED)  # fmt: skip
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    path = OUT / f"regularisation_{model_key}.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return path


def fmt(summary: dict, key: str, total: int | None = None) -> str:
    mean, low, high = summary[f"{key}_mean"], summary[f"{key}_min"], summary[f"{key}_max"]
    if total is None:
        return f"{mean:.2f} (range {low:.2f} to {high:.2f})"
    return f"{mean:.1f}/{total} = {100 * mean / total:.0f}% (range {low:.0f} to {high:.0f})"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", type=Path, default=Path("data/step2/answers_qwen_rag.csv"))
    args = parser.parse_args()
    model_key = args.answers.stem.removeprefix("answers_")
    rows, labels, groups = load_training_rows(args.answers)
    questions = questions_answered(rows[0])
    question_ids = [q.id for q in questions]
    x = np.array([answers_to_numbers(row, question_ids) for row in rows])
    y = np.array(labels)
    signs = np.array([1 if q.direction is Direction.RED_FLAG else -1 for q in questions])
    scams_total, genuine_total = int(y.sum()), int((1 - y).sum())
    OUT.mkdir(exist_ok=True)

    print(f"{len(y)} examples ({scams_total} scams, {genuine_total} genuine), {len(set(groups))} sources")
    tuned, picked = nested_cv(x, y, groups, signs, tune=True)
    deployed, _ = nested_cv(x, y, groups, signs, tune=False)
    final_c, _ = pick_c(x, y, np.asarray(groups), signs, seed=2026)
    tuned_s, deployed_s = summarise(tuned), summarise(deployed)

    table = [
        {"setting": "Tuned C (nested CV)", **tuned_s},
        {"setting": f"Deployed C = {DEPLOYED_C:g}", **deployed_s},
    ]
    save_csv(OUT / f"cross_validation_{model_key}.csv", table)

    curve = []
    for size in (*TRAINING_SIZES, None):
        results, _ = nested_cv(x, y, groups, signs, tune=True, size=size)
        n = size if size is not None else round(len(y) * (FOLDS - 1) / FOLDS)
        curve.append({"training_examples": n, **summarise(results)})
        print(f"  learning curve: {n} examples -> AUC {curve[-1]['auc_mean']:.3f}")
    save_csv(OUT / f"learning_curve_{model_key}.csv", curve)

    reg = regularisation_curve(x, y, np.asarray(groups), signs)
    save_csv(OUT / f"regularisation_{model_key}.csv", reg)

    counts = {f"{c:g}": picked.count(c) for c in C_TO_TRY if picked.count(c)}
    lines = [
        f"Cross-validation of the Step 2 scoring with tuned regularisation: {DISPLAY_NAMES.get(model_key, model_key)}",
        f"Data: {len(y)} music practice examples ({scams_total} scams, {genuine_total} genuine) from {len(set(groups))}"
        " sources. Examples from the same source are always kept in the same fold.",
        f"Method: nested {FOLDS}-fold cross-validation repeated {REPEATS} times. C picked inside each outer training"
        f" part from {', '.join(f'{c:g}' for c in C_TO_TRY)} by lowest log loss; warning level picked inside it at a"
        f" £{COST_FALSE_ALARM_GBP:g} false alarm cost (same rule as the saved scoring).",
        "",
        "Tuned C (nested CV):",
        f"  AUC          {fmt(tuned_s, 'auc')}",
        f"  Scams caught {fmt(tuned_s, 'scams_caught', scams_total)}",
        f"  False alarms {fmt(tuned_s, 'false_alarms', genuine_total)}",
        f"Deployed C = {DEPLOYED_C:g} (same splits, same warning level rule):",
        f"  AUC          {fmt(deployed_s, 'auc')}",
        f"  Scams caught {fmt(deployed_s, 'scams_caught', scams_total)}",
        f"  False alarms {fmt(deployed_s, 'false_alarms', genuine_total)}",
        "",
        f"C picked in the {len(picked)} outer folds: {json.dumps(counts)}",
        f"C picked on all {len(y)} examples (what tuning would choose for the final model): {final_c:g}"
        f" (deployed model uses C = {DEPLOYED_C:g}; the deployed model is NOT retrained by this script).",
        "",
        "Learning curve (tuned C, nested CV): training examples -> AUC, scams caught, false alarms",
    ]
    for r in curve:
        lines.append(
            f"  {r['training_examples']:>3} -> AUC {r['auc_mean']:.2f} ({r['auc_min']:.2f}-{r['auc_max']:.2f}), "
            f"caught {r['scams_caught_mean']:.1f}/{scams_total} = {100 * r['scams_caught_mean'] / scams_total:.0f}%"
            f" ({r['scams_caught_min']:.0f}-{r['scams_caught_max']:.0f}), "
            f"false alarms {r['false_alarms_mean']:.1f}/{genuine_total} = "
            f"{100 * r['false_alarms_mean'] / genuine_total:.0f}%"
            f" ({r['false_alarms_min']:.0f}-{r['false_alarms_max']:.0f})"
        )
    lines += ["", "Regularisation curve (plain 5-fold CV on all examples): C -> AUC (range), log loss"]
    lines += [
        f"  {r['C']:>6g} -> AUC {r['auc_mean']:.3f} ({r['auc_min']:.3f}-{r['auc_max']:.3f}),"
        f" log loss {r['log_loss_mean']:.3f}"
        for r in reg
    ]
    lines += ["", "Variation between the 20 repeats (highest minus lowest; shows how much a random split matters):"]
    for name, s in (("Tuned C", tuned_s), (f"Deployed C = {DEPLOYED_C:g}", deployed_s)):
        lines.append(
            f"  {name}: AUC {s['auc_max'] - s['auc_min']:.2f},"
            f" scams caught {s['scams_caught_max'] - s['scams_caught_min']:.0f},"
            f" false alarms {s['false_alarms_max'] - s['false_alarms_min']:.0f}"
        )
    sensitivity = OUT / f"sensitivity_{model_key}.csv"
    if sensitivity.exists():
        with sensitivity.open(encoding="utf-8", newline="") as file:
            row = next(
                (r for r in csv.DictReader(file) if float(r["false_alarm_cost_gbp"]) == COST_FALSE_ALARM_GBP), None
            )
        if row:
            lines += [
                "",
                f"Compared with the sensitivity table ({sensitivity}, £{COST_FALSE_ALARM_GBP:g} row):",
                f"  Sensitivity table: {row['scams_caught']}/{scams_total} scams caught, {row['false_alarms']}/"
                f"{genuine_total} false alarms (one split, warning level {row['warning_level']}).",
                f"  Nested CV, deployed C: {deployed_s['scams_caught_mean']:.1f}/{scams_total} caught, "
                f"{deployed_s['false_alarms_mean']:.1f}/{genuine_total} false alarms (average of {REPEATS} repeats).",
                "  False alarms are a little higher here because the warning level is also chosen without seeing the",
                "  test examples. That is the stricter, fairer test; the sensitivity table picks the level on the",
                "  same cross-validated probabilities it then measures, which flatters it slightly.",
            ]
    text = "\n".join(lines) + "\n"
    (OUT / f"cross_validation_{model_key}.txt").write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {save_learning_curve_chart(curve, scams_total, genuine_total, model_key)}")
    print(f"Saved {save_regularisation_chart(reg, final_c, model_key)}")
    print(f"Saved {save_comparison_chart(table, scams_total, genuine_total, model_key)}")


if __name__ == "__main__":
    main()
