"""The final test script, with a fake AI (Ollama isn't needed) and without opening the locked labels."""

import json

from scam_checker.scoring.questions import QUESTION_IDS
from scam_checker.scoring.step1_signals import step1_signals
from scripts import final_test


class FakeAsker:
    def ask(self, prompt):
        return json.dumps(dict.fromkeys(QUESTION_IDS, "no") | {"bank_transfer": "yes"})


def test_step1_details_for_every_locked_example_can_be_read():
    details = {row["id"]: row for row in final_test.read_csv(final_test.STEP1_DETAILS)}
    assert len(details) == 40
    for row in final_test.read_csv(final_test.STEP1_DETAILS):
        step1_signals(final_test.step1_for({"text": "x"}, row))  # no errors


def test_website_details_only_use_the_address():
    report = final_test.step1_for({"text": "x"}, {"link": "https://goticketsuk.com", "seller_source": ""}).link
    assert report.age_days is None and report.on_blocklist is None


def test_wilson_interval():
    assert final_test.wilson(16, 20) == (58.4, 91.9)


def test_practice_dry_run_counts_both_ways(monkeypatch):
    monkeypatch.setattr(final_test, "make_asker", lambda name: FakeAsker())
    monkeypatch.setattr(final_test, "ask_with_retries", lambda asker, prompt: (asker.ask(prompt), 1.0))
    scoring = final_test.ScoringModel.load(final_test.SCORING_FILE)
    examples = [{"id": "P1", "label": "1", "text": "bank transfer only"}, {"id": "P2", "label": "0", "text": "hi"}]
    rows = final_test.run(examples, {}, scoring)
    summary = final_test.summarise(rows, scoring)
    assert summary["examples"] == 2 and summary["valid_percent"] == 100
    assert set(summary) >= {"text_only", "full", "seconds_typical_p50"}


def test_extra_check_examples_have_every_step1_answer_readable(monkeypatch):
    examples = final_test.read_csv(final_test.Path("data/step2/extra_check.csv"))
    assert len(examples) == 20 and {e["label"] for e in examples} == {"0", "1"}
    monkeypatch.setattr(final_test, "make_asker", lambda name: FakeAsker())
    monkeypatch.setattr(final_test, "ask_with_retries", lambda asker, prompt: (asker.ask(prompt), 1.0))
    scoring = final_test.ScoringModel.load(final_test.SCORING_FILE)
    rows = final_test.run(examples, {e["id"]: e for e in examples}, scoring)
    assert any(float(r["step1_points"]) != 0 for r in rows)


def test_blind_test_2_needs_a_lock_and_runs_only_once(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(final_test, "OUT", tmp_path)
    monkeypatch.setattr(final_test, "BLIND2_LOCK", tmp_path / "lock.json")
    with pytest.raises(SystemExit, match="Lock first"):
        final_test.blind_test_2(lock=False)
    (tmp_path / "blind_test_2_results.csv").write_text("done")
    with pytest.raises(SystemExit, match="only run once"):
        final_test.blind_test_2(lock=False)
