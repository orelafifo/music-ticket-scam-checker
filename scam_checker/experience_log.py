"""Anonymous "How was your experience?" ratings, asked after each check.

A satisfaction measure only: the rating is never used to score listings or to train
the scoring model. Only three fixed fields are saved: the time, the face picked
(good, okay or bad) and the risk level the check showed. Nothing from the listing,
no names and no free text, so a rating can't be traced back to a person (UK GDPR
data minimisation). The log stays on this computer (logs/ is in .gitignore).
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

EXPERIENCE_FILE = Path("logs/experience.csv")
RATINGS = ("good", "okay", "bad")
FIELDS = ["time_utc", "rating", "risk_shown"]


def rating_line(rating: str, risk_shown: str, now: datetime | None = None) -> dict[str, str]:
    """The one line saved for a rating. Anything other than the fixed words is refused."""
    if rating not in RATINGS:
        raise ValueError(f"Unknown rating: {rating!r}")
    now = now or datetime.now(timezone.utc)
    return {
        "time_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "rating": rating,
        "risk_shown": risk_shown if risk_shown in {"High", "Medium", "Low"} else "Unknown",
    }


def log_rating(rating: str, risk_shown: str, path: Path = EXPERIENCE_FILE) -> None:
    """Add one rating to the log. A rating must never break the app, so file problems are ignored."""
    line = rating_line(rating, risk_shown)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            if new_file:
                writer.writeheader()
            writer.writerow(line)
    except OSError:
        pass


def rating_summary(path: Path = EXPERIENCE_FILE) -> dict[str, int]:
    """How many of each face were picked, for the report's satisfaction figure."""
    counts = dict.fromkeys(RATINGS, 0)
    if not path.exists():
        return counts
    with path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row.get("rating") in counts:
                counts[row["rating"]] += 1
    return counts
