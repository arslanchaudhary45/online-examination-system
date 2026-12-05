# Online Examination System

Manage exams, question banks, submissions and automated grading. Build a multiple-choice question bank, assemble timed exams from it, let students take them in the browser with a live countdown, and grade every submission automatically.

## Web app

```bash
cd online-examination-system
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers everything the CLI does: add questions, create exams, take an exam with a live timer and see automatically graded results. Set the `PORT` environment variable to run on a different port.

## Setup

```bash
cd online-examination-system
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Requirements

- Python 3.12+
- Flask (for the web app only; see `requirements.txt`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `exam.py`: question creation, exam assembly, the pure grading function (including unanswered and out-of-range answers), submission storage and validation errors.

## Architecture

- `exam.py` — the service layer: rules, validation and storage (typed functions, `ExamError` on bad input). The `cmd_*` functions at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input and call the service. No domain rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design system (same layout, colors and components as the other projects).
- `exams.json` — the data file (created on first use; shipped with a small amount of clearly-marked demo data).

## Command line

```bash
cd online-examination-system
python3 exam.py --help
```

## Commands

```bash
python3 exam.py question-add Mathematics "What is 7 x 8?" "54;56;64;48" 2
```

```bash
python3 exam.py question-add Mathematics "What is 15% of 200?" "20;25;30;35" 3 --marks 2
```

```bash
python3 exam.py exam-create "Maths Quiz 1" Mathematics 10 1,2
```

```bash
python3 exam.py take 1 "Ayesha Khan" 2,3
```

```bash
python3 exam.py results --exam-id 1
```

```bash
python3 exam.py stats
```

## Data

Questions, exams and submissions are saved in `exams.json` in this folder. Each question has an id, subject, text, options, the 0-based index of the correct option and marks; each exam snapshots its questions, so later bank edits cannot change a live exam; each submission stores the student's answers, score, percentage and letter grade.
