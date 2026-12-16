# Online Learning Analyzer

**HCL Placement Training – Medium-Level Capstone Project 3**

A Python analytics application with a Plotly Dash SaaS-style dashboard and a preserved command-line analyzer. It reads online learning data from JSON, validates it through `analyzer.py`, analyzes course popularity and learner progress with Pandas, and exports reports.

## 1. Objectives

- Collect or read course, learner, enrolment, and feedback information.
- Validate identifiers, email-like fields, progress, dates, and feedback ratings.
- Reject malformed, missing, duplicate, or inconsistent records.
- Calculate course popularity, completion rates, average progress, and learner summaries.
- Analyze feedback ratings.
- Filter courses using category, minimum enrolments, or course-name search.
- Export cleaned records and summaries to CSV and JSON.
- Record processing information and invalid rows in a log file.
- Verify calculations and edge cases with automated unit tests.

## 2. Technology stack

- Python 3.10+
- Plotly Dash and Dash Bootstrap Components
- Plotly Express and Graph Objects
- Pandas
- JSON
- Regular expressions (`re`)
- Logging
- `argparse`
- `unittest`
- ReportLab (PDF exports)
- Openpyxl (Excel exports)

The brief makes API retrieval optional. This implementation uses a provided JSON dataset so the demonstration is reliable and does not require network access.

## 3. Project structure

```text
online_learning_analyzer/
├── app.py
├── analyzer.py
├── main.py
├── requirements.txt
├── README.md
├── assets/
│   └── dashboard.css
├── dashboard/
│   ├── __init__.py
│   ├── analytics.py
│   ├── callbacks.py
│   ├── data.py
│   ├── exports.py
│   └── layout.py
├── data/
│   └── learning_data.json
├── output/
│   ├── cleaned_enrollments.csv
│   ├── cleaned_feedback.csv
│   ├── course_summary.csv
│   ├── learner_summary.csv
│   ├── monthly_trend.csv
│   ├── analysis_report.json
│   └── processing.log
└── tests/
    ├── test_analyzer.py
    └── test_dashboard.py
```

## 4. Setup on Windows

Install Python 3.10 or later, open this folder in VS Code, and use PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use Command Prompt:

```bat
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

## 5. Run the dashboard

From the project root:

```powershell
python app.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050) in your browser. The app uses the bundled dataset by default and processes uploaded data in memory for the current browser session.

The dashboard includes Overview, Course analytics, Learner analytics, Feedback analytics, Enrollment trends, Data quality, Reports and exports, and Dataset management pages. Search, category, minimum enrollment, date-window, cohort granularity, and course comparison controls update the analytics as you change them. Click a course or time-period chart mark to cross-filter dashboard insights; choose **Clear chart selection** to remove that focus. Trend metric and chart-type controls update the time series, and relationship axes can be changed to compare course measures. Use the sidebar button to collapse navigation and the moon/sun button to switch themes.

Dataset management accepts a JSON file containing `courses`, `learners`, `enrollments`, and optional `feedback` arrays, or an enrollment CSV with columns `enrollment_id`, `learner_id`, `course_id`, `progress`, and `enrolled_on`. A CSV upload replaces enrollments and uses bundled/current course, learner, and feedback records. Invalid records and duplicates are rejected by the same `analyzer.py` validation logic used by the CLI.

Reports and exports produces filtered course-summary CSV, a multi-sheet Excel workbook, and a PDF report. The dashboard adds descriptive enrollment-period cohort outcomes, enrollment-weighted category benchmarks, and pairwise course-metric correlations (not causal claims). Learner analytics explains at-risk flags and lets you adjust the progress threshold from 0 to 100%; flagged learners include the measured progress and threshold reason. Cohorts represent current outcome snapshots by enrollment date, not longitudinal retention.

## 6. Run the existing CLI

From the project root:

```powershell
python main.py
```

Filter by category:

```powershell
python main.py --category "Programming"
```

Show courses with at least three enrolments:

```powershell
python main.py --min-enrollments 3
```

Search course names:

```powershell
python main.py --search "data"
```

Combine filters:

```powershell
python main.py --category "Programming" --min-enrollments 2 --search "python"
```

Use a custom input or output path:

```powershell
python main.py --input data/learning_data.json --output output
```

## 7. Run unit tests

```powershell
python -m unittest discover -s tests -v
```

## 8. Input data dictionary

The JSON file contains four top-level arrays.

### courses
- `course_id`: unique course identifier.
- `course_name`: course title.
- `category`: course category.

### learners
- `learner_id`: unique learner identifier.
- `name`: learner name.
- `email`: email-like address validated using a regular expression.

### enrollments
- `enrollment_id`: unique enrolment identifier.
- `learner_id`: learner reference.
- `course_id`: course reference.
- `progress`: numeric completion percentage from 0 to 100.
- `enrolled_on`: valid date.

### feedback
- `feedback_id`: unique feedback identifier.
- `learner_id`: learner reference.
- `course_id`: course reference.
- `rating`: numeric score from 1 to 5.
- `comment`: feedback text.
- `submitted_on`: valid date.

All sample learner information is synthetic.

## 9. Validation rules

| Data | Validation |
|---|---|
| Course | Required fields; unique course ID |
| Learner | Required fields; unique learner ID; email pattern |
| Enrolment | Required fields; unique enrolment ID |
| Learner/course references | Must refer to known records |
| Duplicate enrolment | One enrolment per learner-course pair |
| Progress | Numeric and between 0 and 100 |
| Enrolment date | Must be parseable as a date |
| Feedback | Unique ID; known learner/course; rating 1–5; valid date |

Invalid rows are rejected rather than silently included in calculations. Rejection reasons are written to `output/processing.log`.

## 10. Analytics and business rules

- A course is completed when progress is at least 100%.
- Completion rate = completed enrolments / valid enrolments × 100.
- Average progress = mean progress across valid enrolments.
- Popularity ranking sorts by enrolment count, highest first.
- Ties are displayed alphabetically by course name.
- Monthly trend groups enrolments by calendar month.
- Average rating is calculated from valid feedback records.
- Learners without enrolments remain in the learner summary with zero counts.
- Courses without enrolments remain in the course summary with zero counts.

## 11. Output files

| File | Purpose |
|---|---|
| `cleaned_enrollments.csv` | Valid enrolments with completion flag |
| `cleaned_feedback.csv` | Valid feedback records |
| `course_summary.csv` | Popularity, progress, completion, and feedback metrics |
| `learner_summary.csv` | Enrolment and progress metrics per learner |
| `monthly_trend.csv` | Month-wise enrolment and completion statistics |
| `analysis_report.json` | Overall metrics and course rankings |
| `processing.log` | Processing events and rejected-row reasons |

## 12. Python concepts demonstrated

- Functions and modular programming.
- Lists, dictionaries, sets, and tuples.
- JSON file handling.
- Regular expressions for email validation.
- Exception handling for file and JSON errors.
- Logging for auditability.
- Pandas DataFrames, `groupby`, `agg`, `merge`, sorting, and CSV export.
- `lambda`, `map`, and `filter` in course selection and presentation.
- `argparse` for command-line options.
- `unittest` for automated verification.

## 13. Test coverage

The test suite checks:
- Valid records.
- Invalid email addresses.
- Duplicate course and learner identifiers.
- Invalid progress below zero and above 100.
- Unknown learner and course references.
- Duplicate enrolments.
- Invalid dates.
- Invalid feedback ratings.
- Completion-rate calculation and empty input.
- Course-level statistics and feedback averages.
- Category and course-name filtering.
- Monthly trends.
- Empty datasets.
- Invalid JSON and missing top-level collections.
- Creation of all output files.
- Dashboard data processing and bundled-dataset metrics.
- JSON and CSV uploads, upload validation, filters, and risk explanations.
- Rendering all dashboard pages and exercising page, upload, refresh, and export callbacks.
- Date-window and chart-period cross-filtering, configurable trend granularity, cohort aggregates,
  weighted category benchmarks, descriptive course relationships, and configurable risk thresholds.
- CSV, Excel, and PDF export validity.

## 14. Limitations and future scope

- Input is a local JSON file; a public/demo API can be connected later.
- The sample dataset is intentionally small and synthetic.
- Authentication and persistent database storage are outside this capstone scope.
- Uploaded data is held in browser-session memory and is not persisted to disk.
- A public API, authentication, and scheduled ingestion could be future enhancements.

## 15. Five-minute demonstration plan

1. Explain the problem and the four input collections.
2. Show the project structure and JSON sample.
3. Run `python app.py` and open the local dashboard.
4. Demonstrate global filters, course comparison, and learner drill-down.
5. Upload a dataset and review the Data quality page.
6. Export filtered reports as CSV, Excel, and PDF.
7. Run the unit tests and explain one calculation.

## 16. GitHub Copilot usage

Use Copilot as an assistant for explaining or improving individual functions. Review generated code, run tests, and understand every submitted function. Do not submit code you cannot explain.
# Ecommerce-Data-Analysis-using-Pyspark
# Online_Learning_Analyser
