"""Unit tests for the Online Examination System service layer
(exam.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``exam.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``exams.json``.
"""

from __future__ import annotations

import json

import pytest

import exam


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(exam, "DATA_FILE", str(tmp_path / "exams.json"))


def _question(text="What is 7 x 8?", correct=1, marks=1):
    """Add a standard maths question and return it."""
    return exam.add_question("Mathematics", text,
                             ["54", "56", "64", "48"], correct, marks=marks)


def _exam():
    """Create a two-question exam and return it."""
    _question()
    exam.add_question("Mathematics", "What is 15% of 200?",
                      ["20", "25", "30", "35"], 2, marks=2)
    return exam.create_exam("Maths Quiz 1", "Mathematics", 10, [1, 2])


def test_add_question_defaults():
    """A new question stores its options, correct index and marks."""
    question = _question()
    assert question["id"] == 1
    assert question["options"] == ["54", "56", "64", "48"]
    assert question["correct"] == 1
    assert question["marks"] == 1


def test_add_question_rejects_bad_input():
    """Too few options, blank options, bad correct index and bad
    marks are all refused."""
    with pytest.raises(exam.ExamError, match="at least two options"):
        exam.add_question("Maths", "Q?", ["Only one"], 0)
    with pytest.raises(exam.ExamError, match="cannot be blank"):
        exam.add_question("Maths", "Q?", ["A", "  "], 0)
    with pytest.raises(exam.ExamError, match="out of range"):
        exam.add_question("Maths", "Q?", ["A", "B"], 2)
    with pytest.raises(exam.ExamError, match="Marks must be"):
        exam.add_question("Maths", "Q?", ["A", "B"], 0, marks=0)
    with pytest.raises(exam.ExamError, match="Subject is required"):
        exam.add_question("  ", "Q?", ["A", "B"], 0)
    with pytest.raises(exam.ExamError, match="Question text"):
        exam.add_question("Maths", "  ", ["A", "B"], 0)


def test_create_exam_snapshots_questions():
    """An exam stores its questions and counts marks."""
    created = _exam()
    assert created["id"] == 1
    assert created["duration_minutes"] == 10
    assert len(created["questions"]) == 2
    row = exam.list_exams()[0]
    assert row["question_count"] == 2
    assert row["total_marks"] == 3


def test_create_exam_rejects_bad_input():
    """Blank titles, bad durations, empty/duplicate/missing question
    ids are refused."""
    _question()
    with pytest.raises(exam.ExamError, match="title is required"):
        exam.create_exam("  ", "Maths", 10, [1])
    with pytest.raises(exam.ExamError, match="Duration must be"):
        exam.create_exam("Quiz", "Maths", 0, [1])
    with pytest.raises(exam.ExamError, match="at least one question"):
        exam.create_exam("Quiz", "Maths", 10, [])
    with pytest.raises(exam.ExamError, match="Duplicate"):
        exam.create_exam("Quiz", "Maths", 10, [1, 1])
    with pytest.raises(exam.ExamError, match="No question with id 9"):
        exam.create_exam("Quiz", "Maths", 10, [1, 9])


def test_grade_exam_pure_function():
    """Grading counts marks, handles unanswered questions and
    ignores out-of-range choices (they are simply wrong)."""
    created = _exam()
    result = exam.grade_exam(created, {1: 1, 2: 2})
    assert result == {"score": 3, "total": 3, "correct": 2,
                      "answered": 2, "questions": 2, "percentage": 100.0}
    result = exam.grade_exam(created, {1: 0})
    assert result["score"] == 0
    assert result["answered"] == 1
    assert result["percentage"] == 0.0
    result = exam.grade_exam(created, {1: 99, 2: 2})
    assert result["score"] == 2  # only the second answer is right
    assert result["percentage"] == 66.7


def test_grade_labels():
    """Letter grades follow the A/B/C/D/F bands."""
    assert exam.grade_label(100.0) == "A"
    assert exam.grade_label(80.0) == "A"
    assert exam.grade_label(79.9) == "B"
    assert exam.grade_label(65.0) == "B"
    assert exam.grade_label(50.0) == "C"
    assert exam.grade_label(40.0) == "D"
    assert exam.grade_label(39.9) == "F"


def test_submit_exam_grades_and_stores():
    """Submitting stores the graded result with a letter grade."""
    _exam()
    submission = exam.submit_exam(1, "Ayesha Khan", {1: 1, 2: 0})
    assert submission["score"] == 1
    assert submission["total"] == 3
    assert submission["percentage"] == 33.3
    assert submission["grade"] == "F"
    assert submission["correct"] == 1
    rows = exam.list_submissions(exam_id=1)
    assert len(rows) == 1
    assert rows[0]["exam_title"] == "Maths Quiz 1"


def test_submit_exam_ignores_unknown_question_ids():
    """Answers for questions that are not in the exam are ignored."""
    _exam()
    submission = exam.submit_exam(1, "Ayesha Khan", {1: 1, 2: 2, 99: 0})
    assert submission["score"] == 3
    assert submission["answers"] == {"1": 1, "2": 2}


def test_submit_exam_rejects_missing_exam_and_blank_name():
    """A missing exam or a blank student name is refused."""
    with pytest.raises(exam.ExamError, match="No exam"):
        exam.submit_exam(9, "Ayesha", {})
    _exam()
    with pytest.raises(exam.ExamError, match="Student name"):
        exam.submit_exam(1, "   ", {})


def test_stats_and_average_score():
    """Stats count the bank/exams/submissions and average the scores."""
    _exam()
    assert exam.stats()["average_percentage"] == 0.0
    exam.submit_exam(1, "Ayesha", {1: 1, 2: 2})   # 100%
    exam.submit_exam(1, "Bilal", {1: 0, 2: 0})    # 0%
    stats = exam.stats()
    assert stats["questions"] == 2
    assert stats["exams"] == 1
    assert stats["submissions"] == 2
    assert stats["average_percentage"] == 50.0


def test_list_questions_filters_by_subject():
    """The question bank can be filtered by subject."""
    _question()
    exam.add_question("Science", "What planet is red?",
                      ["Venus", "Mars", "Jupiter"], 1)
    assert len(exam.list_questions()) == 2
    assert len(exam.list_questions(subject="Science")) == 1
    assert exam.list_questions(subject="History") == []


def test_load_data_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted exams.json starts empty instead of crashing."""
    bad_file = tmp_path / "exams.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(exam, "DATA_FILE", str(bad_file))
    assert exam.load_data() == exam.empty_store()
    assert exam.list_questions() == []


def test_save_and_load_round_trip():
    """Saved questions load back exactly."""
    _question()
    stored = json.loads(open(exam.DATA_FILE, encoding="utf-8").read())
    assert stored["questions"][0]["text"] == "What is 7 x 8?"
    assert exam.list_questions()[0]["text"] == "What is 7 x 8?"
