#!/usr/bin/env python3
"""Online Examination System — exams, question banks, submissions and
automated grading.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_data`` / ``save_data`` plus ``add_question``,
``create_exam``, ``submit_exam`` and ``grade_exam``). They raise
:class:`ExamError` on bad input or a missing record instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print the
results. ``app.py`` does the same for HTTP requests.

Grading is automatic and exact: each multiple-choice question has one
correct option, and a submission scores the marks of every question
answered with that option. ``grade_exam`` is a pure function of the
exam and the answers, so the web timer page and the CLI grade the
same way.

Data is stored in ``exams.json`` next to this file.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "exams.json")


class ExamError(ValueError):
    """Raised when an exam operation is invalid (bad input, missing record)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def empty_store() -> dict:
    """Return a fresh, empty data store."""
    return {"questions": [], "exams": [], "submissions": []}


def load_data() -> dict:
    """Load the store from :data:`DATA_FILE`.

    Returns an empty store when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return empty_store()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty store.", file=sys.stderr)
            return empty_store()
    if not isinstance(data, dict):
        return empty_store()
    store = empty_store()
    store.update({k: v for k, v in data.items() if k in store
                  and isinstance(v, list)})
    return store


def save_data(data: dict) -> None:
    """Persist ``data`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O)
# ---------------------------------------------------------------------------

def next_id(items: list[dict]) -> int:
    """Return the next free id for a list of records."""
    return max((r["id"] for r in items), default=0) + 1


def find(items: list[dict], record_id: int) -> dict | None:
    """Return the record with ``record_id``, or ``None`` when missing."""
    for record in items:
        if record["id"] == record_id:
            return record
    return None


def grade_exam(exam: dict, answers: dict[int, int]) -> dict:
    """Grade ``answers`` (``question_id -> chosen option index``)
    against an exam's questions and return the result.

    The result has ``score`` (marks earned), ``total`` (marks
    available), ``correct`` (questions right), ``answered`` (questions
    answered), ``questions`` (question count) and ``percentage``.
    Unanswered questions score zero; an out-of-range choice is simply
    wrong, never an error.
    """
    total = sum(q["marks"] for q in exam["questions"])
    score = 0
    correct = 0
    answered = 0
    for question in exam["questions"]:
        chosen = answers.get(question["id"])
        if chosen is None:
            continue
        answered += 1
        if chosen == question["correct"]:
            score += question["marks"]
            correct += 1
    percentage = round(score * 100 / total, 1) if total else 0.0
    return {
        "score": score,
        "total": total,
        "correct": correct,
        "answered": answered,
        "questions": len(exam["questions"]),
        "percentage": percentage,
    }


def grade_label(percentage: float) -> str:
    """Return a letter grade for a ``percentage`` (A >= 80, B >= 65,
    C >= 50, D >= 40, otherwise F)."""
    if percentage >= 80:
        return "A"
    if percentage >= 65:
        return "B"
    if percentage >= 50:
        return "C"
    if percentage >= 40:
        return "D"
    return "F"


# ---------------------------------------------------------------------------
# Service operations
# ---------------------------------------------------------------------------

def add_question(subject: str, text: str, options: list[str],
                 correct: int, marks: int = 1) -> dict:
    """Add a multiple-choice question to the bank and return it.

    ``options`` needs at least two non-blank entries; ``correct`` is
    the 0-based index of the right one. Raises :class:`ExamError`
    on bad input.
    """
    subject, text = subject.strip(), text.strip()
    if not subject:
        raise ExamError("Subject is required.")
    if not text:
        raise ExamError("Question text is required.")
    options = [o.strip() for o in options]
    if len(options) < 2:
        raise ExamError("A question needs at least two options.")
    if any(not o for o in options):
        raise ExamError("Options cannot be blank.")
    if not isinstance(correct, int) or isinstance(correct, bool) \
            or correct < 0 or correct >= len(options):
        raise ExamError(f"Correct option index {correct!r} is out of "
                        f"range for {len(options)} options.")
    if not isinstance(marks, int) or isinstance(marks, bool) or marks < 1:
        raise ExamError("Marks must be a whole number of at least 1.")
    data = load_data()
    question = {
        "id": next_id(data["questions"]),
        "subject": subject,
        "text": text,
        "options": options,
        "correct": correct,
        "marks": marks,
    }
    data["questions"].append(question)
    save_data(data)
    return question


def create_exam(title: str, subject: str, duration_minutes: int,
                question_ids: list[int]) -> dict:
    """Create an exam from question-bank ids and return it.

    The questions are snapshotted into the exam, so later edits to
    the bank cannot change an exam that is already live. Raises
    :class:`ExamError` on a blank title/subject, a non-positive
    duration, an empty question list, duplicate ids, or an id that
    is not in the bank.
    """
    title, subject = title.strip(), subject.strip()
    if not title:
        raise ExamError("Exam title is required.")
    if not subject:
        raise ExamError("Subject is required.")
    if not isinstance(duration_minutes, int) or isinstance(duration_minutes, bool) \
            or duration_minutes < 1:
        raise ExamError("Duration must be a whole number of minutes, "
                        "at least 1.")
    if not question_ids:
        raise ExamError("An exam needs at least one question.")
    if len(set(question_ids)) != len(question_ids):
        raise ExamError("Duplicate question ids in the exam.")
    data = load_data()
    questions = []
    for qid in question_ids:
        question = find(data["questions"], qid)
        if question is None:
            raise ExamError(f"No question with id {qid}.")
        questions.append(dict(question))
    exam = {
        "id": next_id(data["exams"]),
        "title": title,
        "subject": subject,
        "duration_minutes": duration_minutes,
        "questions": questions,
        "created": date.today().isoformat(),
    }
    data["exams"].append(exam)
    save_data(data)
    return exam


def get_exam(exam_id: int) -> dict:
    """Return one exam.

    Raises :class:`ExamError` when the exam does not exist.
    """
    exam = find(load_data()["exams"], exam_id)
    if exam is None:
        raise ExamError(f"No exam with id {exam_id}.")
    return exam


def list_questions(subject: str | None = None) -> list[dict]:
    """Return the question bank (optionally filtered by subject)."""
    rows = load_data()["questions"]
    if subject is not None:
        rows = [q for q in rows if q["subject"] == subject]
    return rows


def list_exams() -> list[dict]:
    """Return all exams, each with its question count and total marks."""
    return [{**e,
             "question_count": len(e["questions"]),
             "total_marks": sum(q["marks"] for q in e["questions"]),
             "submissions": sum(1 for s in load_data()["submissions"]
                                if s["exam_id"] == e["id"])}
            for e in load_data()["exams"]]


def submit_exam(exam_id: int, student_name: str,
                answers: dict[int, int]) -> dict:
    """Grade a student's answers, store the submission and return it.

    ``answers`` maps question id to the chosen 0-based option index.
    Answer keys that are not part of the exam are ignored. Raises
    :class:`ExamError` on a missing exam or a blank student name.
    """
    student_name = student_name.strip()
    if not student_name:
        raise ExamError("Student name is required.")
    data = load_data()
    exam = find(data["exams"], exam_id)
    if exam is None:
        raise ExamError(f"No exam with id {exam_id}.")
    valid_ids = {q["id"] for q in exam["questions"]}
    clean = {int(qid): int(choice)
             for qid, choice in answers.items() if int(qid) in valid_ids}
    result = grade_exam(exam, clean)
    submission = {
        "id": next_id(data["submissions"]),
        "exam_id": exam_id,
        "student_name": student_name,
        "answers": {str(k): v for k, v in clean.items()},
        "score": result["score"],
        "total": result["total"],
        "correct": result["correct"],
        "questions": result["questions"],
        "percentage": result["percentage"],
        "grade": grade_label(result["percentage"]),
        "submitted": date.today().isoformat(),
    }
    data["submissions"].append(submission)
    save_data(data)
    return submission


def list_submissions(exam_id: int | None = None) -> list[dict]:
    """Return submissions (optionally for one exam), newest first,
    each with the exam title filled in.

    Raises :class:`ExamError` when the exam filter does not exist.
    """
    data = load_data()
    rows = data["submissions"]
    if exam_id is not None:
        if find(data["exams"], exam_id) is None:
            raise ExamError(f"No exam with id {exam_id}.")
        rows = [s for s in rows if s["exam_id"] == exam_id]
    out = []
    for s in sorted(rows, key=lambda x: x["id"], reverse=True):
        exam = find(data["exams"], s["exam_id"])
        out.append({**s,
                    "exam_title": exam["title"] if exam else
                    f"#{s['exam_id']}"})
    return out


def stats() -> dict:
    """Return dashboard counts and the average score percentage
    across all submissions (0.0 when there are none)."""
    data = load_data()
    submissions = data["submissions"]
    avg = (round(sum(s["percentage"] for s in submissions) / len(submissions), 1)
           if submissions else 0.0)
    return {
        "questions": len(data["questions"]),
        "exams": len(data["exams"]),
        "submissions": len(submissions),
        "average_percentage": avg,
    }


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def _err(exc: ExamError) -> int:
    """Print a service error to stderr and return exit code 1."""
    print(f"Error: {exc}", file=sys.stderr)
    return 1


def _parse_options(raw: str) -> list[str]:
    """Split a ``;``-separated option string from the CLI."""
    return [part for part in raw.split(";")]


def cmd_question_add(args: argparse.Namespace) -> int:
    """Add a question from parsed CLI arguments."""
    try:
        question = add_question(args.subject, args.text,
                                _parse_options(args.options),
                                args.correct - 1, args.marks)
    except ExamError as exc:
        return _err(exc)
    print(f"Added question [{question['id']}] ({question['subject']}, "
          f"{question['marks']} mark(s)).")
    return 0


def cmd_exam_create(args: argparse.Namespace) -> int:
    """Create an exam from parsed CLI arguments."""
    try:
        ids = [int(part) for part in args.question_ids.split(",")]
        exam = create_exam(args.title, args.subject, args.duration, ids)
    except (ExamError, ValueError) as exc:
        return _err(exc if isinstance(exc, ExamError)
                    else ExamError(f"invalid question ids "
                                   f"{args.question_ids!r}: expected "
                                   "comma-separated numbers"))
    print(f"Created exam [{exam['id']}] {exam['title']!r} "
          f"({len(exam['questions'])} question(s), "
          f"{exam['duration_minutes']} minute(s)).")
    return 0


def cmd_take(args: argparse.Namespace) -> int:
    """Take an exam from parsed CLI arguments.

    ``--answers`` is a comma-separated list of 1-based option numbers
    in question order, e.g. ``2,1,4``.
    """
    try:
        exam = get_exam(args.id)
        choices = [int(part) for part in args.answers.split(",")] \
            if args.answers else []
        if len(choices) != len(exam["questions"]):
            raise ExamError(
                f"Exam has {len(exam['questions'])} question(s) but "
                f"{len(choices)} answer(s) were given.")
        answers = {q["id"]: choice - 1
                   for q, choice in zip(exam["questions"], choices)}
        submission = submit_exam(args.id, args.student, answers)
    except (ExamError, ValueError) as exc:
        return _err(exc if isinstance(exc, ExamError)
                    else ExamError(f"invalid answers {args.answers!r}: "
                                   "expected comma-separated numbers"))
    print(f"{submission['student_name']} scored "
          f"{submission['score']}/{submission['total']} "
          f"({submission['percentage']}%, grade {submission['grade']}) "
          f"on {exam['title']!r} — {submission['correct']} of "
          f"{submission['questions']} correct.")
    return 0


def cmd_list_questions(args: argparse.Namespace) -> int:
    """List questions from parsed CLI arguments."""
    questions = list_questions(args.subject)
    if not questions:
        print("No questions in the bank.")
        return 0
    for q in questions:
        print(f"[{q['id']}] ({q['subject']}, {q['marks']} mark(s)) "
              f"{q['text']}")
        for i, option in enumerate(q["options"], start=1):
            mark = " <-- correct" if i - 1 == q["correct"] else ""
            print(f"    {i}. {option}{mark}")
    return 0


def cmd_list_exams(args: argparse.Namespace) -> int:
    """List exams from parsed CLI arguments."""
    exams = list_exams()
    if not exams:
        print("No exams yet.")
        return 0
    for e in exams:
        print(f"[{e['id']}] {e['title']} ({e['subject']}) — "
              f"{e['question_count']} question(s), "
              f"{e['total_marks']} mark(s), "
              f"{e['duration_minutes']} minute(s), "
              f"{e['submissions']} submission(s)")
    return 0


def cmd_results(args: argparse.Namespace) -> int:
    """Show submissions from parsed CLI arguments."""
    try:
        rows = list_submissions(args.exam_id)
    except ExamError as exc:
        return _err(exc)
    if not rows:
        print("No submissions yet.")
        return 0
    for s in rows:
        print(f"[{s['id']}] {s['student_name']} — {s['exam_title']}: "
              f"{s['score']}/{s['total']} ({s['percentage']}%, grade "
              f"{s['grade']}) — {s['correct']} of {s['questions']} "
              f"correct ({s['submitted']})")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Show dashboard statistics from parsed CLI arguments."""
    s = stats()
    print(f"Questions: {s['questions']} | Exams: {s['exams']} | "
          f"Submissions: {s['submissions']} | Average score: "
          f"{s['average_percentage']}%")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="exam.py",
        description="Online Examination System — question banks, exams, "
                    "submissions and automated grading.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("question-add", help="Add a question to the bank.")
    p.add_argument("subject", help="Subject, e.g. Mathematics.")
    p.add_argument("text", help="Question text.")
    p.add_argument("options",
                   help="Options separated by ';', e.g. \"2;3;4;5\".")
    p.add_argument("correct", type=int,
                   help="Number (1-based) of the correct option.")
    p.add_argument("--marks", type=int, default=1,
                   help="Marks for the question (default: 1).")
    p.set_defaults(func=cmd_question_add)

    p = sub.add_parser("exam-create", help="Create an exam.")
    p.add_argument("title", help="Exam title.")
    p.add_argument("subject", help="Subject.")
    p.add_argument("duration", type=int,
                   help="Duration in minutes.")
    p.add_argument("question_ids",
                   help="Comma-separated question ids, e.g. 1,2,3.")
    p.set_defaults(func=cmd_exam_create)

    p = sub.add_parser("take", help="Take an exam and get graded.")
    p.add_argument("id", type=int, help="Exam id.")
    p.add_argument("student", help="Student name.")
    p.add_argument("answers",
                   help="Comma-separated 1-based option numbers in "
                        "question order, e.g. 2,1,4.")
    p.set_defaults(func=cmd_take)

    p = sub.add_parser("list-questions", help="List the question bank.")
    p.add_argument("--subject", default=None, help="Filter by subject.")
    p.set_defaults(func=cmd_list_questions)

    p = sub.add_parser("list-exams", help="List exams.")
    p.set_defaults(func=cmd_list_exams)

    p = sub.add_parser("results", help="Show submissions.")
    p.add_argument("--exam-id", type=int, default=None,
                   help="Only submissions for this exam.")
    p.set_defaults(func=cmd_results)

    p = sub.add_parser("stats", help="Show dashboard statistics.")
    p.set_defaults(func=cmd_stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
