"""Privacy-safe log of each check: when it ran, which models, the result and how long it took.

Never logged: the screenshot, the listing text, the artist, names, links or the AI's
answers. Only these fixed fields can be written, and each is a time, a model name,
a number or a fixed word, so a log line can't be traced back to what was checked
(UK GDPR data minimisation). The log stays on this computer (logs/ is in .gitignore).
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from .local_ai import LOCAL_MODEL
from .step2 import SCORING_FILE, STEP2_MODEL, CheckResult

LOG_FILE = Path("logs/checks.csv")
FIELDS = [
    "time_utc",
    "reading_model",
    "questions_model",
    "scoring_file",
    "score_percent",
    "risk",
    "warning",
    "seconds",
]


def log_line(check: CheckResult, seconds: float, now: datetime | None = None) -> dict[str, str]:
    """The one line saved for a check. Only the result is taken from it, never the text."""
    now = now or datetime.now(timezone.utc)
    return {
        "time_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "reading_model": LOCAL_MODEL,
        "questions_model": STEP2_MODEL,
        "scoring_file": SCORING_FILE.name,
        "score_percent": str(int(check.score_percent)),
        "risk": check.risk if check.risk in {"High", "Medium", "Low"} else "Unknown",
        "warning": "yes" if check.verdict.warning else "no",
        "seconds": f"{seconds:.1f}",
    }


def log_check(check: CheckResult, seconds: float, path: Path = LOG_FILE) -> None:
    """Add one line to the log. Logging must never stop a check, so any problem is ignored."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            if new_file:
                writer.writeheader()
            writer.writerow(log_line(check, seconds))
    except OSError:
        pass
