"""Analyse the System Usability Scale (SUS) questionnaire.

    python scripts/sus_analysis.py

First save the Microsoft Forms export (Open in Excel) as data/sus/responses.xlsx. That file stays on
this computer (.gitignore), because testers were told only group averages would be reported.

The script doesn't sort the open comments itself. They were grouped into themes separately:
data/sus/feedback_themes.csv holds how many participants raised each one.

Saves (group results only):
  outputs/sus_summary.csv      mean, median, range, standard deviation and 95% range
  outputs/sus_statements.csv   average answer to each statement
  outputs/sus_score.png        mean score against published benchmarks
  outputs/sus_statements.png   average answer to each statement
  outputs/sus_feedback.png     feedback themes

Scoring: Brooke (1996). Average of 68: Lewis and Sauro (2018). "Excellent" = 85.5: Bangor, Kortum and Miller (2009).
"""

from __future__ import annotations

import argparse
import re
import textwrap
from pathlib import Path

import matplotlib
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESPONSES = Path("data/sus/responses.xlsx")
THEMES = Path("data/sus/feedback_themes.csv")
OUT = Path("outputs")

AVERAGE_PRODUCT = 68
EXCELLENT_PRODUCT = 85.5

# Same colours as the other charts.
BLUE, GREY = "#2a78d6", "#b9b8b4"
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"


# --- scoring -----------------------------------------------------------------


def load_answers(path: Path) -> pd.DataFrame:
    """One row per participant and one column per SUS statement, as numbers from 1 to 5."""
    responses = pd.read_excel(path)
    # The SUS columns are the ones that start "1. " to "10. ".
    statements = [column for column in responses.columns if re.match(r"\d+\. ", str(column))]
    if len(statements) != 10:
        raise ValueError(f"Expected 10 SUS statements but found {len(statements)} in {path}")
    # Forms labels only the ends of the scale ("5 Strongly agree"), so keep just the number.
    answers = responses[statements].apply(lambda column: column.astype(str).str.extract(r"^([1-5])\b")[0])
    if answers.isna().any().any():
        raise ValueError("Every SUS answer must be a number from 1 to 5")
    return answers.astype(int)


def sus_scores(answers: pd.DataFrame) -> pd.Series:
    """Each participant's score out of 100."""
    positive = answers.iloc[:, 0::2] - 1  # statements 1, 3, 5, 7, 9: agreeing is good
    negative = 5 - answers.iloc[:, 1::2]  # statements 2, 4, 6, 8, 10: disagreeing is good
    return (positive.sum(axis=1) + negative.sum(axis=1)) * 2.5


def summarise(scores: pd.Series) -> dict[str, float]:
    # A t interval, because the sample is small. The scale stops at 0 and 100, so the range does too.
    margin = stats.t.ppf(0.975, df=len(scores) - 1) * scores.std() / len(scores) ** 0.5
    return {
        "participants": len(scores),
        "mean": scores.mean(),
        "median": scores.median(),
        "lowest": scores.min(),
        "highest": scores.max(),
        "standard_deviation": round(scores.std(), 1),
        "95ci_low": round(max(0, scores.mean() - margin), 1),
        "95ci_high": round(min(100, scores.mean() + margin), 1),
    }


# --- charts ------------------------------------------------------------------


def style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.tick_params(axis="y", labelcolor=INK)


def save(fig, name: str) -> None:
    path = OUT / name
    fig.savefig(path, dpi=200, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {path}")


def bar_chart(
    title: str,
    labels: list[str],
    values: list[float],
    colours: list[str],
    axis_label: str,
    limit: int,
    name: str,
    first_bar_range: tuple[float, float] | None = None,
) -> None:
    fig, ax = plt.subplots(figsize=(8, 0.8 + 0.4 * len(labels)), facecolor=SURFACE)
    ax.barh(labels, values, height=0.55, color=colours)
    label_from = list(values)
    if first_bar_range:
        low, high = first_bar_range
        ax.errorbar(values[0], 0, xerr=[[values[0] - low], [high - values[0]]], fmt="none", ecolor=INK, elinewidth=1,
                    capsize=3)  # fmt: skip
        label_from[0] = high  # keep the number clear of the black line
    for row, value in enumerate(values):
        ax.text(label_from[row] + limit * 0.01, row, f"{value:g}", va="center", fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, limit * 1.1)
    ax.set_xticks(range(0, limit + 1, max(1, limit // 5)))
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=10)
    ax.set_xlabel(axis_label, fontsize=9, color=MUTED)
    style(ax)
    save(fig, name)


def statements_chart(averages: pd.Series, participants: int) -> None:
    """Positive and negative statements apart, because a good answer is 5 for one and 1 for the other."""
    fig, axes = plt.subplots(2, 1, figsize=(8, 5.6), sharex=True, facecolor=SURFACE)
    groups = [(averages.iloc[0::2], "Positive statements (closer to 5 is better)")]
    groups.append((averages.iloc[1::2], "Negative statements (closer to 1 is better)"))
    for ax, (group, title) in zip(axes, groups, strict=True):
        rows = range(len(group))
        ax.hlines(rows, 1, 5, color=GRID, linewidth=2)
        ax.scatter(group, rows, s=80, color=BLUE, zorder=3, clip_on=False)
        for row, value in zip(rows, group, strict=True):
            ax.annotate(
                f"{value:.1f}", (value, row), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=9
            )
        ax.set_yticks(rows, [textwrap.fill(statement, 55) for statement in group.index])
        ax.set_ylim(len(group) - 0.5, -0.8)
        ax.set_title(title, loc="left", fontsize=10.5, color=INK, pad=10)
        style(ax)
    axes[1].set_xticks(range(1, 6), ["1\nStrongly\ndisagree", "2", "3", "4", "5\nStrongly\nagree"])
    axes[1].set_xlabel(f"Average answer (n = {participants})", fontsize=9, color=MUTED)
    fig.tight_layout()
    save(fig, "sus_statements.png")


# --- run it ------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--responses", type=Path, default=RESPONSES, help="the Microsoft Forms Excel export")
    path = parser.parse_args().responses
    if not path.exists():
        raise SystemExit(f"Can't find {path}. Save the Microsoft Forms Excel export there first.")

    answers = load_answers(path)
    summary = summarise(sus_scores(answers))
    averages = answers.mean()
    themes = pd.read_csv(THEMES)

    for name, value in summary.items():
        print(f"{name}: {value:g}")
    pd.Series(summary, name="value").rename_axis("measure").to_csv(OUT / "sus_summary.csv")
    averages.rename("average").rename_axis("statement").to_csv(OUT / "sus_statements.csv")

    bar_chart(
        "Usability score (SUS) against published benchmarks",
        [f"This checker (n = {summary['participants']})", 'Typical "Excellent" product', "Average product"],
        [summary["mean"], EXCELLENT_PRODUCT, AVERAGE_PRODUCT],
        [BLUE, GREY, GREY],
        "SUS score (0 to 100). Black line: 95% range",
        100,
        "sus_score.png",
        first_bar_range=(summary["95ci_low"], summary["95ci_high"]),
    )
    statements_chart(averages, summary["participants"])
    bar_chart(
        "What participants asked to improve",
        themes["theme"].tolist(),
        themes["participants"].tolist(),
        [BLUE] * len(themes),
        f"Participants who raised it (out of {summary['participants']})",
        summary["participants"],
        "sus_feedback.png",
    )


if __name__ == "__main__":
    main()
