import json
from datetime import date

import pytest

from exercises.incident_training import SCENARIOS, grade, get_scenario, main, progress, submit


def test_unique_scenarios_and_answer_ranges():
    assert len(SCENARIOS) >= 5
    assert len({s["id"] for s in SCENARIOS}) == len(SCENARIOS)
    assert all(1 <= s["answer"] <= len(s["choices"]) for s in SCENARIOS)


@pytest.mark.parametrize("case", SCENARIOS, ids=lambda s: s["id"])
def test_correct_answers(case):
    result = grade(case["id"], case["answer"])
    assert result["correct"] is True
    assert result["explanation"] and result["diagnostic"] and result["resolution"]


@pytest.mark.parametrize("case", SCENARIOS, ids=lambda s: s["id"])
def test_wrong_answers(case):
    wrong = (case["answer"] % len(case["choices"])) + 1
    result = grade(case["id"], wrong)
    assert result["correct"] is False
    assert result["correct_answer"] == case["answer"]


@pytest.mark.parametrize("choice", [0, 9, True, -1, "1"])
def test_invalid_choice(choice):
    with pytest.raises(ValueError):
        grade("OSPF-001", choice)


def test_unknown_scenario():
    with pytest.raises(LookupError):
        get_scenario("UNKNOWN")


def test_submission_is_persistent(tmp_path):
    db = tmp_path / "nested" / "learning.db"
    result = submit(db, "OSPF-001", 1, on_date=date(2026, 12, 1))
    assert result["correct"] is True
    assert result["next_review"] == "2026-12-02"
    stats = progress(db, on_date=date(2026, 12, 2))
    assert stats["attempts"] == 1
    assert stats["accuracy"] == 1.0
    assert stats["due_review"] == ["OSPF-001"]


def test_wrong_answer_due_next_day(tmp_path):
    db = tmp_path / "learning.db"
    submit(db, "OSPF-001", 2, on_date=date(2026, 12, 1))
    assert progress(db, on_date=date(2026, 12, 1))["due_review"] == []
    assert progress(db, on_date=date(2026, 12, 2))["due_review"] == ["OSPF-001"]


def test_correct_review_spacing(tmp_path):
    db = tmp_path / "learning.db"
    assert submit(db, "OSPF-001", 1, on_date=date(2026, 12, 1))["next_review"] == "2026-12-02"
    assert submit(db, "OSPF-001", 1, on_date=date(2026, 12, 2))["next_review"] == "2026-12-05"
    assert submit(db, "OSPF-001", 1, on_date=date(2026, 12, 5))["next_review"] == "2026-12-12"


def test_progress_tracks_latest_attempt(tmp_path):
    db = tmp_path / "learning.db"
    submit(db, "OSPF-001", 2, on_date=date(2026, 12, 1))
    submit(db, "OSPF-001", 1, on_date=date(2026, 12, 2))
    assert progress(db, on_date=date(2026, 12, 2))["due_review"] == []
    assert progress(db, on_date=date(2026, 12, 3))["due_review"] == ["OSPF-001"]


def test_empty_progress(tmp_path):
    p = progress(tmp_path / "learning.db", on_date=date(2026, 12, 1))
    assert p["accuracy"] is None
    assert len(p["untried"]) == len(SCENARIOS)


def test_cli_hides_answer_and_records(tmp_path, capsys):
    db = tmp_path / "learning.db"
    assert main(["--db", str(db), "show", "OSPF-001"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert "answer" not in shown and "explanation" not in shown
    assert main(["--db", str(db), "answer", "OSPF-001", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["correct"] is True
    assert main(["--db", str(db), "progress"]) == 0
    assert json.loads(capsys.readouterr().out)["attempts"] == 1
