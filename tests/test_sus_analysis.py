"""SUS scoring, checked against scores worked out by hand (made-up answers)."""

import pandas as pd
import pytest

from scripts.sus_analysis import load_answers, summarise, sus_scores


def test_scores_match_hand_worked_examples():
    answers = pd.DataFrame(
        [
            [5, 1, 5, 1, 5, 1, 5, 1, 5, 1],  # best possible
            [1, 5, 1, 5, 1, 5, 1, 5, 1, 5],  # worst possible
            [3] * 10,  # neutral throughout
            [4, 2, 4, 1, 4, 2, 5, 1, 4, 2],  # odd 16 + even 17 = 33, x 2.5
        ]
    )
    assert sus_scores(answers).tolist() == [100, 0, 50, 82.5]


def test_summary_range_stays_on_the_scale():
    summary = summarise(pd.Series([90.0, 100.0, 100.0]))
    assert summary["participants"] == 3
    assert summary["95ci_high"] == 100


def write_export(path, answers):
    columns = {f"{number}. Statement {number}": [answer] for number, answer in enumerate(answers, 1)}
    pd.DataFrame({"ID": [1], **columns, "(Optional) Comments": ["2 things"]}).to_excel(path, index=False)
    return path


def test_reads_forms_labels_as_numbers(tmp_path):
    export = write_export(tmp_path / "r.xlsx", ["5 Strongly agree", "1 Strongly disagree", "4", "2", 3] + ["3"] * 5)
    assert load_answers(export).iloc[0].tolist() == [5, 1, 4, 2, 3, 3, 3, 3, 3, 3]


def test_missing_answer_is_refused(tmp_path):
    with pytest.raises(ValueError, match="1 to 5"):
        load_answers(write_export(tmp_path / "r.xlsx", ["5 Strongly agree"] * 9 + [None]))
