"""The check log keeps only the time, models and result: never anything from the listing."""

import csv
from datetime import datetime, timezone

from scam_checker.check_log import FIELDS, log_check, log_line
from scam_checker.scoring.ask_ai import AIAnswers
from scam_checker.scoring.questions import QUESTION_IDS
from scam_checker.scoring.scorer import ScoringModel
from scam_checker.step1 import Step1Result
from scam_checker.step2 import check_listing

PRIVATE_DETAILS = ["Jess Smith", "07123 456789", "jess.smith@example.com", "Taylor Swift", "Wembley", "ticket-deals"]
LISTING = (
    "Hi I'm Jess Smith, selling 2 Taylor Swift tickets for Wembley, £85 each. "
    "Bank transfer only. Call 07123 456789 or email jess.smith@example.com, or see ticket-deals.shop"
)
MODEL = ScoringModel(QUESTION_IDS, dict.fromkeys(QUESTION_IDS, 0.0) | {"bank_transfer": 2.0}, -1.0, 0.5)


def a_check():
    step1 = Step1Result(artist="Taylor Swift", where_found="WhatsApp", cleaned_text=LISTING)
    answers = AIAnswers(answers=dict.fromkeys(QUESTION_IDS, "no") | {"bank_transfer": "yes"}, valid=True)
    return check_listing(step1, answers, MODEL)


def test_log_line_has_only_the_fixed_fields():
    line = log_line(a_check(), 12.34, now=datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc))
    assert list(line) == FIELDS
    assert line["time_utc"] == "2026-12-03 18:00:00"
    assert line["risk"] == "High" and line["warning"] == "yes" and line["seconds"] == "12.3"


def test_no_personal_details_or_listing_text_are_written(tmp_path):
    log_file = tmp_path / "logs" / "checks.csv"
    check = a_check()
    log_check(check, 9.0, path=log_file)
    log_check(check, 3.5, path=log_file)
    saved = log_file.read_text(encoding="utf-8")
    for detail in PRIVATE_DETAILS + ["Bank transfer", "£85"]:
        assert detail not in saved
    rows = list(csv.DictReader(saved.splitlines()))
    assert len(rows) == 2 and list(rows[0]) == FIELDS


def test_a_logging_problem_never_stops_the_check(tmp_path):
    blocked = tmp_path / "not_a_folder"
    blocked.write_text("a file where the log folder should be")
    log_check(a_check(), 1.0, path=blocked / "checks.csv")  # no error raised
