#!/usr/bin/env python3
"""Online Examination System — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`exam`, then renders a page or
redirects. All rules (validation, ids, sorting, statuses) live in
``exam.py``; nothing about the domain is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 exam.py --help
"""

import os
import sys

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import exam as svc

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Online Examination System"
APP_TAGLINE = "Manage exams, question banks, submissions and automated grading"


def _fmt(template: str, result: dict) -> str:
    """Fill ``{key}`` placeholders in ``template`` from ``result``."""
    if not isinstance(result, dict):
        return template
    out = template
    for key, value in result.items():
        out = out.replace("{" + str(key) + "}", str(value))
    return out


def _int_field(value: str | None, label: str) -> int:
    """Parse a required whole-number form field.

    Raises the service error on blank or non-numeric input.
    """
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise svc.ExamError(f"{label} must be a whole number.")


def _int_field_opt(value: str | None, label: str) -> int | None:
    """Parse an optional whole-number form field; ``None`` when blank."""
    value = (value or "").strip()
    if not value:
        return None
    return _int_field(value, label)


def _int_list_field(value: str | None, label: str) -> list[int]:
    """Parse a comma-separated list of whole numbers."""
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    try:
        return [int(p) for p in parts]
    except ValueError:
        raise svc.ExamError(f"{label} must be comma-separated whole "
                          "numbers, e.g. 1,2,3.")


def _str_list_field(value: str | None, label: str) -> list[str]:
    """Parse a ``;``-separated list of strings."""
    parts = [p.strip() for p in (value or "").split(";") if p.strip()]
    if not parts:
        raise svc.ExamError(f"{label} is required.")
    return parts


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}



@app.route("/")
def index() -> str:
    """Dashboard: stat cards, forms and tables."""
    try:
        stats = svc.stats()
        questions = svc.list_questions()
        exams = svc.list_exams()
        submissions = svc.list_submissions()
    except svc.ExamError as exc:
        flash(str(exc), "error")
        stats = {}
        questions = []
        exams = []
        submissions = []
    return render_template("index.html", stats=stats, questions=questions, exams=exams, submissions=submissions)



@app.route("/question/add", methods=["POST"])
def question_add() -> str:
    """Add question to the bank from the dashboard form, then go back."""
    try:
        subject = request.form.get("subject", "")
        text = request.form.get("text", "")
        options = _str_list_field(request.form.get("options", ""), "Options (separate with ;)")
        correct = _int_field(request.form.get("correct", ""), "Number of the correct option (1-based)")
        correct = correct - 1
        marks = _int_field(request.form.get("marks", ""), "Marks")
        result = svc.add_question(subject=subject, text=text, options=options, correct=correct, marks=marks)
    except svc.ExamError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Added question [{id}] ({subject}).", result), "success")
    return redirect(url_for("index"))



@app.route("/exam/create", methods=["POST"])
def exam_create() -> str:
    """Create exam from the dashboard form, then go back."""
    try:
        title = request.form.get("title", "")
        subject = request.form.get("subject", "")
        duration_minutes = _int_field(request.form.get("duration_minutes", ""), "Duration (minutes)")
        question_ids = _int_list_field(request.form.get("question_ids", ""), "Question ids")
        result = svc.create_exam(title=title, subject=subject, duration_minutes=duration_minutes, question_ids=question_ids)
    except svc.ExamError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Created exam [{id}] {title}.", result), "success")
    return redirect(url_for("index"))



@app.route("/exam/<int:record_id>/take")
def exam_take(record_id: int) -> str:
    """Show the exam-taking page with a live countdown timer."""
    try:
        exam = svc.get_exam(record_id)
    except svc.ExamError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    return render_template("take.html", exam=exam)


@app.route("/exam/<int:record_id>/submit", methods=["POST"])
def exam_submit(record_id: int) -> str:
    """Grade a submitted exam and show the result."""
    try:
        exam = svc.get_exam(record_id)
        student = request.form.get("student_name", "")
        answers: dict[int, int] = {}
        for question in exam["questions"]:
            raw = request.form.get(f"q_{question['id']}", "")
            if raw != "":
                answers[question["id"]] = int(raw)
        submission = svc.submit_exam(record_id, student, answers)
    except svc.ExamError as exc:
        flash(str(exc), "error")
        return redirect(url_for("exam_take", record_id=record_id))
    except ValueError:
        flash("Invalid answer submitted.", "error")
        return redirect(url_for("exam_take", record_id=record_id))
    flash(f"{submission['student_name']} scored "
          f"{submission['score']}/{submission['total']} "
          f"({submission['percentage']}%, grade {submission['grade']}).",
          "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
