"""The experience rating keeps only the time, the face picked and the risk shown."""

import csv
from datetime import datetime, timezone

import pytest

from scam_checker.experience_log import FIELDS, log_rating, rating_line, rating_summary


def test_rating_line_has_only_the_fixed_fields():
    line = rating_line("good", "Low", now=datetime(2026, 12, 16, 11, 0, tzinfo=timezone.utc))
    assert list(line) == FIELDS
    assert line == {"time_utc": "2026-12-16 11:00:00", "rating": "good", "risk_shown": "Low"}


def test_unknown_rating_is_refused():
    with pytest.raises(ValueError):
        rating_line("Jess Smith 07123 456789", "High")


def test_unknown_risk_is_saved_as_unknown():
    assert rating_line("okay", "anything else")["risk_shown"] == "Unknown"


def test_ratings_are_added_and_counted(tmp_path):
    log_file = tmp_path / "logs" / "experience.csv"
    for rating in ("good", "good", "bad"):
        log_rating(rating, "High", path=log_file)
    rows = list(csv.DictReader(log_file.read_text(encoding="utf-8").splitlines()))
    assert [row["rating"] for row in rows] == ["good", "good", "bad"]
    assert rating_summary(log_file) == {"good": 2, "okay": 0, "bad": 1}


def test_summary_of_no_log_is_all_zero(tmp_path):
    assert rating_summary(tmp_path / "missing.csv") == {"good": 0, "okay": 0, "bad": 0}
