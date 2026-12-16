"""Online Learning Platform Data Analyzer.

Loads JSON learning-platform data, validates it, performs Pandas analytics,
and exports clean datasets and reports.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd

LOGGER = logging.getLogger(__name__)
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

COURSE_FIELDS = ("course_id", "course_name", "category")
LEARNER_FIELDS = ("learner_id", "name", "email")
ENROLLMENT_FIELDS = ("enrollment_id", "learner_id", "course_id", "progress", "enrolled_on")
FEEDBACK_FIELDS = ("feedback_id", "learner_id", "course_id", "rating", "comment", "submitted_on")


def configure_logging(output_dir: Path) -> None:
    """Write application logs to output/processing.log and the console."""
    output_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(output_dir / "processing.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
        force=True,
    )


def load_json(input_path: Path) -> dict[str, Any]:
    """Read JSON and ensure the required top-level collections exist."""
    try:
        with input_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Input file not found: {input_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {input_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("The JSON root must be an object.")

    for collection in ("courses", "learners", "enrollments"):
        if collection not in data or not isinstance(data[collection], list):
            raise ValueError(f"JSON must contain a '{collection}' list.")

    if "feedback" in data and not isinstance(data["feedback"], list):
        raise ValueError("'feedback' must be a list when provided.")
    data.setdefault("feedback", [])
    return data


def _required_values_present(record: Any, fields: tuple[str, ...]) -> bool:
    return (
        isinstance(record, dict)
        and all(field in record and record[field] is not None and str(record[field]).strip() != ""
                for field in fields)
    )


def _valid_date(value: Any) -> bool:
    parsed = pd.to_datetime(value, errors="coerce")
    return not pd.isna(parsed)


def validate_data(data: dict[str, Any]) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Validate records, log rejected rows, and return four clean record lists."""
    courses: list[dict] = []
    course_ids: set[str] = set()

    for row_number, record in enumerate(data["courses"], start=1):
        if not _required_values_present(record, COURSE_FIELDS):
            LOGGER.warning("Rejected course row %d: missing required fields or invalid object.", row_number)
            continue
        course_id = str(record["course_id"]).strip()
        if course_id in course_ids:
            LOGGER.warning("Rejected course row %d: duplicate course_id '%s'.", row_number, course_id)
            continue
        courses.append({field: str(record[field]).strip() for field in COURSE_FIELDS})
        course_ids.add(course_id)

    learners: list[dict] = []
    learner_ids: set[str] = set()

    for row_number, record in enumerate(data["learners"], start=1):
        if not _required_values_present(record, LEARNER_FIELDS):
            LOGGER.warning("Rejected learner row %d: missing required fields or invalid object.", row_number)
            continue
        learner_id = str(record["learner_id"]).strip()
        email = str(record["email"]).strip()
        if learner_id in learner_ids:
            LOGGER.warning("Rejected learner row %d: duplicate learner_id '%s'.", row_number, learner_id)
            continue
        if not EMAIL_PATTERN.fullmatch(email):
            LOGGER.warning("Rejected learner row %d: invalid email address.", row_number)
            continue
        learners.append({
            "learner_id": learner_id,
            "name": str(record["name"]).strip(),
            "email": email,
        })
        learner_ids.add(learner_id)

    enrollments: list[dict] = []
    enrollment_ids: set[str] = set()
    learner_course_pairs: set[tuple[str, str]] = set()

    for row_number, record in enumerate(data["enrollments"], start=1):
        if not _required_values_present(record, ENROLLMENT_FIELDS):
            LOGGER.warning("Rejected enrollment row %d: missing required fields or invalid object.", row_number)
            continue

        enrollment_id = str(record["enrollment_id"]).strip()
        learner_id = str(record["learner_id"]).strip()
        course_id = str(record["course_id"]).strip()

        try:
            progress = float(record["progress"])
        except (TypeError, ValueError):
            progress = float("nan")

        pair = (learner_id, course_id)
        reason = None
        if enrollment_id in enrollment_ids:
            reason = "duplicate enrollment_id"
        elif learner_id not in learner_ids:
            reason = "unknown learner_id"
        elif course_id not in course_ids:
            reason = "unknown course_id"
        elif not pd.notna(progress) or not 0 <= progress <= 100:
            reason = "progress must be numeric and between 0 and 100"
        elif not _valid_date(record["enrolled_on"]):
            reason = "invalid enrolled_on date"
        elif pair in learner_course_pairs:
            reason = "duplicate learner-course enrollment"

        if reason:
            LOGGER.warning("Rejected enrollment row %d: %s.", row_number, reason)
            continue

        enrollments.append({
            "enrollment_id": enrollment_id,
            "learner_id": learner_id,
            "course_id": course_id,
            "progress": progress,
            "enrolled_on": str(record["enrolled_on"]).strip(),
        })
        enrollment_ids.add(enrollment_id)
        learner_course_pairs.add(pair)

    feedback: list[dict] = []
    feedback_ids: set[str] = set()
    for row_number, record in enumerate(data["feedback"], start=1):
        if not _required_values_present(record, FEEDBACK_FIELDS):
            LOGGER.warning("Rejected feedback row %d: missing required fields or invalid object.", row_number)
            continue

        feedback_id = str(record["feedback_id"]).strip()
        learner_id = str(record["learner_id"]).strip()
        course_id = str(record["course_id"]).strip()
        try:
            rating = float(record["rating"])
        except (TypeError, ValueError):
            rating = float("nan")

        reason = None
        if feedback_id in feedback_ids:
            reason = "duplicate feedback_id"
        elif learner_id not in learner_ids:
            reason = "unknown learner_id"
        elif course_id not in course_ids:
            reason = "unknown course_id"
        elif not pd.notna(rating) or not 1 <= rating <= 5:
            reason = "rating must be numeric and between 1 and 5"
        elif not _valid_date(record["submitted_on"]):
            reason = "invalid submitted_on date"

        if reason:
            LOGGER.warning("Rejected feedback row %d: %s.", row_number, reason)
            continue

        feedback.append({
            "feedback_id": feedback_id,
            "learner_id": learner_id,
            "course_id": course_id,
            "rating": rating,
            "comment": str(record["comment"]).strip(),
            "submitted_on": str(record["submitted_on"]).strip(),
        })
        feedback_ids.add(feedback_id)

    LOGGER.info(
        "Validation complete | courses=%d learners=%d enrollments=%d feedback=%d",
        len(courses), len(learners), len(enrollments), len(feedback)
    )
    return courses, learners, enrollments, feedback


def filter_courses(
    course_summary: pd.DataFrame,
    category: str | None = None,
    min_enrollments: int = 0,
    search: str | None = None,
) -> pd.DataFrame:
    """Filter course summaries by category, minimum enrolments, and name search."""
    filtered = course_summary.copy()

    if category:
        filtered = filtered[
            filtered["category"].str.casefold() == category.casefold()
        ]

    filtered = filtered[filtered["enrollments"] >= min_enrollments]

    if search:
        filtered = filtered[
            filtered["course_name"].str.contains(search, case=False, na=False, regex=False)
        ]

    return filtered.reset_index(drop=True)


def calculate_completion_rate(enrollments: pd.DataFrame) -> float:
    """Return completed-enrollment percentage; an empty dataset returns zero."""
    if enrollments.empty:
        return 0.0
    completed_count = int((enrollments["progress"] >= 100).sum())
    return round(completed_count / len(enrollments) * 100, 2)


def build_analytics(
    courses: list[dict],
    learners: list[dict],
    enrollments: list[dict],
    feedback: list[dict] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Create cleaned and aggregated Pandas DataFrames."""
    feedback = feedback or []
    enrollment_df = pd.DataFrame(
        enrollments,
        columns=["enrollment_id", "learner_id", "course_id", "progress", "enrolled_on"],
    )
    course_df = pd.DataFrame(courses, columns=list(COURSE_FIELDS))
    learner_df = pd.DataFrame(learners, columns=list(LEARNER_FIELDS))
    feedback_df = pd.DataFrame(
        feedback,
        columns=["feedback_id", "learner_id", "course_id", "rating", "comment", "submitted_on"],
    )

    if not enrollment_df.empty:
        enrollment_df["progress"] = pd.to_numeric(enrollment_df["progress"])
        enrollment_df["enrolled_on"] = pd.to_datetime(enrollment_df["enrolled_on"])
        enrollment_df["completed"] = enrollment_df["progress"].map(lambda value: value >= 100)
    else:
        enrollment_df["completed"] = pd.Series(dtype=bool)
        enrollment_df["enrolled_on"] = pd.to_datetime(enrollment_df["enrolled_on"])

    if enrollment_df.empty:
        course_stats = pd.DataFrame(columns=[
            "course_id", "enrollments", "completed_learners",
            "completion_rate_pct", "average_progress_pct"
        ])
    else:
        course_stats = enrollment_df.groupby("course_id", as_index=False).agg(
            enrollments=("enrollment_id", "count"),
            completed_learners=("completed", "sum"),
            average_progress_pct=("progress", "mean"),
        )
        course_stats["completion_rate_pct"] = (
            course_stats["completed_learners"] / course_stats["enrollments"] * 100
        ).round(2)
        course_stats["average_progress_pct"] = course_stats["average_progress_pct"].round(2)

    course_summary = course_df.merge(course_stats, on="course_id", how="left")
    for column in ("enrollments", "completed_learners"):
        course_summary[column] = course_summary[column].fillna(0).astype(int)
    for column in ("completion_rate_pct", "average_progress_pct"):
        course_summary[column] = course_summary[column].fillna(0.0).round(2)

    if not feedback_df.empty:
        feedback_stats = feedback_df.groupby("course_id", as_index=False).agg(
            feedback_count=("feedback_id", "count"),
            average_rating=("rating", "mean"),
        )
        feedback_stats["average_rating"] = feedback_stats["average_rating"].round(2)
        course_summary = course_summary.merge(feedback_stats, on="course_id", how="left")
    else:
        course_summary["feedback_count"] = 0
        course_summary["average_rating"] = 0.0

    course_summary["feedback_count"] = course_summary["feedback_count"].fillna(0).astype(int)
    course_summary["average_rating"] = course_summary["average_rating"].fillna(0.0).round(2)
    course_summary = course_summary.sort_values(
        ["enrollments", "course_name"], ascending=[False, True]
    ).reset_index(drop=True)
    course_summary.insert(0, "popularity_rank", range(1, len(course_summary) + 1))

    if enrollment_df.empty:
        learner_summary = learner_df.copy()
        learner_summary["courses_enrolled"] = 0
        learner_summary["average_progress_pct"] = 0.0
        learner_summary["completed_courses"] = 0
    else:
        learner_stats = enrollment_df.groupby("learner_id", as_index=False).agg(
            courses_enrolled=("enrollment_id", "count"),
            average_progress_pct=("progress", "mean"),
            completed_courses=("completed", "sum"),
        )
        learner_summary = learner_df.merge(learner_stats, on="learner_id", how="left")
        learner_summary["courses_enrolled"] = learner_summary["courses_enrolled"].fillna(0).astype(int)
        learner_summary["completed_courses"] = learner_summary["completed_courses"].fillna(0).astype(int)
        learner_summary["average_progress_pct"] = (
            learner_summary["average_progress_pct"].fillna(0).round(2)
        )

    return enrollment_df, course_summary, learner_summary, feedback_df


def build_monthly_trend(enrollment_df: pd.DataFrame) -> pd.DataFrame:
    """Create month-wise enrolment and completion counts."""
    columns = ["month", "enrollments", "completed_enrollments", "completion_rate_pct"]
    if enrollment_df.empty:
        return pd.DataFrame(columns=columns)

    trend = enrollment_df.copy()
    trend["month"] = trend["enrolled_on"].dt.to_period("M").astype(str)
    monthly = trend.groupby("month", as_index=False).agg(
        enrollments=("enrollment_id", "count"),
        completed_enrollments=("completed", "sum"),
    )
    monthly["completion_rate_pct"] = (
        monthly["completed_enrollments"] / monthly["enrollments"] * 100
    ).round(2)
    return monthly[columns]


def export_results(
    enrollment_df: pd.DataFrame,
    course_summary: pd.DataFrame,
    learner_summary: pd.DataFrame,
    feedback_df: pd.DataFrame,
    output_dir: Path,
) -> dict:
    """Export clean data and summaries in CSV/JSON formats."""
    output_dir.mkdir(parents=True, exist_ok=True)

    enrollment_df.to_csv(output_dir / "cleaned_enrollments.csv", index=False)
    course_summary.to_csv(output_dir / "course_summary.csv", index=False)
    learner_summary.to_csv(output_dir / "learner_summary.csv", index=False)
    feedback_df.to_csv(output_dir / "cleaned_feedback.csv", index=False)

    monthly_trend = build_monthly_trend(enrollment_df)
    monthly_trend.to_csv(output_dir / "monthly_trend.csv", index=False)

    total_enrollments = len(enrollment_df)
    completed = int(enrollment_df["completed"].sum()) if total_enrollments else 0
    overall_rate = calculate_completion_rate(enrollment_df)

    ranked_courses = course_summary.to_dict(orient="records")
    # Convert Pandas/NumPy scalar types into JSON-compatible native Python values.
    ranked_courses = json.loads(json.dumps(ranked_courses, default=str))

    report = {
        "total_courses": int(len(course_summary)),
        "total_learners": int(len(learner_summary)),
        "valid_enrollments": int(total_enrollments),
        "completed_enrollments": completed,
        "overall_completion_rate_pct": overall_rate,
        "valid_feedback_records": int(len(feedback_df)),
        "average_platform_rating": (
            round(float(feedback_df["rating"].mean()), 2) if not feedback_df.empty else 0.0
        ),
        "most_popular_course": (
            str(course_summary.iloc[0]["course_name"])
            if not course_summary.empty and int(course_summary.iloc[0]["enrollments"]) > 0
            else None
        ),
        "course_rankings": ranked_courses,
        "monthly_trend": monthly_trend.to_dict(orient="records"),
    }

    with (output_dir / "analysis_report.json").open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4, ensure_ascii=False, default=str)

    return report


def run_pipeline(input_path: Path, output_dir: Path) -> dict:
    """Run ingestion, validation, analytics, and export end-to-end."""
    configure_logging(output_dir)
    LOGGER.info("Starting Online Learning Platform Data Analyzer.")
    data = load_json(input_path)
    courses, learners, enrollments, feedback = validate_data(data)

    enrollment_df, course_summary, learner_summary, feedback_df = build_analytics(
        courses, learners, enrollments, feedback
    )
    report = export_results(
        enrollment_df, course_summary, learner_summary, feedback_df, output_dir
    )
    LOGGER.info("Analysis complete. Reports saved to %s", output_dir.resolve())
    return report
