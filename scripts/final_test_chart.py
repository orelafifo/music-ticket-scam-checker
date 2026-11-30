"""Charts for the final blind test (run after scripts/final_test.py).

    python scripts/final_test_chart.py
    python scripts/final_test_chart.py --name extra_check   # the extra check after the final test
    python scripts/final_test_chart.py --name blind_test_2  # blind test 2

Saves:
  outputs/final_test_results.png         scams caught and false alarms, text only vs full pipeline, with 95% ranges
  outputs/final_test_genuine_scores.png  each genuine post's score, text only and with the Step 1 points
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path("outputs")
TITLES = {
    "final_test": "Final blind test: 40 locked examples (20 scams, 20 genuine), run once",
    "extra_check": "Extra check after the final test: 20 made-up examples, every Step 1 field filled",
    "blind_test_2": "Blind test 2: 20 new real examples (10 scams, 10 genuine), run once",
}
# Same colours as the other Step 2 charts: validated categorical slots 1-2, text in ink colours.
TEXT_ONLY, FULL = "#2a78d6", "#eb6834"
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"
NAMES = {"text_only": "Text only (AI answers + scoring)", "full": "Full pipeline (+ Step 1 points)"}
COLOURS = {"text_only": TEXT_ONLY, "full": FULL}


def style(ax, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=10)
    ax.set_facecolor(SURFACE)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)


def results_chart(summary: dict, name: str) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.6), facecolor=SURFACE)
    groups = [("scams_caught", "Scams caught"), ("false_alarms", "False alarms")]
    height, gap = 0.34, 0.04
    for row, (key, _) in enumerate(groups):
        for offset, kind in ((-1, "text_only"), (1, "full")):
            hits, total = (int(x) for x in summary[kind][key].split("/"))
            percent = 100 * hits / total
            low, high = summary[kind][f"{key}_95ci_percent"]
            y = row + offset * (height + gap) / 2
            ax.barh(y, percent, height=height, color=COLOURS[kind], label=NAMES[kind] if row == 0 else None)
            ax.errorbar(percent, y, xerr=[[percent - low], [high - percent]], fmt="none", ecolor=INK, elinewidth=1,
                        capsize=3)  # fmt: skip
            ax.text(high + 1.5, y, f"{hits}/{total} ({percent:.0f}%)", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(groups)), [label for _, label in groups], color=INK, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 118)
    ax.set_xticks(range(0, 101, 20), [f"{x}%" for x in range(0, 101, 20)])
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    style(ax, TITLES[name])
    ax.set_xlabel("Black lines: 95% range (with 20 of each, one example is 5 points)", fontsize=8.5, color=MUTED)
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.2), ncol=2, fontsize=8.5, frameon=False, labelcolor=INK)
    path = OUT / f"{name}_results.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    return path


def genuine_scores_chart(rows: list[dict], warning_level: float, name: str) -> Path:
    genuine = sorted((r for r in rows if r["label"] == "0"), key=lambda r: float(r["score_text_only"]))
    pushed = sum(1 for r in genuine if r["warning_text_only"] == "False" and r["warning_full"] == "True")
    fig, ax = plt.subplots(figsize=(8, 0.3 * len(genuine) + 1.6), facecolor=SURFACE)
    for y, row in enumerate(genuine):
        before, after = 100 * float(row["score_text_only"]), 100 * float(row["score_full"])
        ax.plot([before, after], [y, y], color=GRID, linewidth=2, zorder=1)
        ax.scatter(before, y, s=46, color=TEXT_ONLY, edgecolor=SURFACE, linewidth=1.5, zorder=2,
                   label=NAMES["text_only"] if y == 0 else None)  # fmt: skip
        ax.scatter(after, y, s=46, color=FULL, edgecolor=SURFACE, linewidth=1.5, zorder=3,
                   label=NAMES["full"] if y == 0 else None)  # fmt: skip
    ax.axvline(100 * warning_level, color=INK, linestyle="--", linewidth=1)
    ax.text(100 * warning_level + 1, len(genuine) - 0.3, f"Warning level {warning_level:.0%}", fontsize=8.5,
            color=INK, va="top")  # fmt: skip
    ax.set_yticks(range(len(genuine)), [r["id"] for r in genuine], fontsize=8, color=MUTED)
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 20), [f"{x}%" for x in range(0, 101, 20)])
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    style(ax, f"Genuine posts: the Step 1 points pushed {pushed} of {len(genuine)} over the warning level")
    ax.set_xlabel("Scam score", fontsize=9, color=MUTED)
    ax.legend(loc="lower right", fontsize=8.5, frameon=False, labelcolor=INK)
    path = OUT / f"{name}_genuine_scores.png"
    fig.savefig(path, dpi=200, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", choices=list(TITLES), default="final_test")
    name = parser.parse_args().name
    summary = json.loads((OUT / f"{name}_summary.json").read_text())
    with (OUT / f"{name}_results.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    for path in (results_chart(summary, name), genuine_scores_chart(rows, summary["warning_level"], name)):
        print(f"Saved {path}")


if __name__ == "__main__":
    main()
