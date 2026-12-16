"""Descriptive dashboard analytics derived from the validated dataset."""
from __future__ import annotations

import pandas as pd

GRANULARITY_FREQUENCIES = {"month": "M", "quarter": "Q", "year": "Y"}


def build_period_trend(enrollments: pd.DataFrame, granularity: str = "month") -> pd.DataFrame:
    """Aggregate current enrollment outcomes by month, quarter, or year."""
    columns = ["period", "enrollments", "completed_enrollments", "completion_rate_pct", "average_progress_pct"]
    if enrollments.empty:
        return pd.DataFrame(columns=columns)
    frequency = GRANULARITY_FREQUENCIES.get(granularity)
    if frequency is None:
        raise ValueError(f"Unsupported trend granularity: {granularity}")
    frame = enrollments.copy()
    frame["period"] = frame["enrolled_on"].dt.to_period(frequency).astype(str)
    trend = frame.groupby("period", as_index=False).agg(
        enrollments=("enrollment_id", "count"),
        completed_enrollments=("completed", "sum"),
        average_progress_pct=("progress", "mean"),
    )
    trend["completion_rate_pct"] = (
        trend["completed_enrollments"] / trend["enrollments"] * 100
    ).round(2)
    trend["average_progress_pct"] = trend["average_progress_pct"].round(2)
    return trend[columns]


def build_cohort_summary(enrollments: pd.DataFrame, granularity: str = "month") -> pd.DataFrame:
    """Summarize progress and completion outcomes for enrollment-date cohorts."""
    trend = build_period_trend(enrollments, granularity)
    return trend.rename(columns={"period": "cohort"})


def build_category_benchmarks(
    course_summary: pd.DataFrame,
    enrollments: pd.DataFrame | None = None,
    feedback: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compare category-wide, enrollment-weighted completion and rating metrics."""
    columns = [
        "category", "courses", "enrollments", "completed_enrollments",
        "completion_rate_pct", "average_progress_pct", "feedback_count", "average_rating",
    ]
    if course_summary.empty:
        return pd.DataFrame(columns=columns)
    summary = course_summary.groupby("category", as_index=False).agg(
        courses=("course_id", "count"),
        enrollments=("enrollments", "sum"),
        completed_enrollments=("completed_learners", "sum"),
        feedback_count=("feedback_count", "sum"),
    )
    if enrollments is not None:
        category_map = course_summary[["course_id", "category"]]
        progress = enrollments.merge(category_map, on="course_id").groupby(
            "category", as_index=False
        ).agg(average_progress_pct=("progress", "mean"))
        summary = summary.merge(progress, on="category", how="left")
    else:
        metrics = course_summary.assign(
            progress_total=course_summary["average_progress_pct"] * course_summary["enrollments"]
        )
        totals = metrics.groupby("category", as_index=False).agg(
            progress_total=("progress_total", "sum")
        )
        summary = summary.merge(totals, on="category")
        summary["average_progress_pct"] = (
            summary["progress_total"] / summary["enrollments"].replace(0, pd.NA)
        )

    if feedback is not None:
        category_map = course_summary[["course_id", "category"]]
        ratings = feedback.merge(category_map, on="course_id").groupby(
            "category", as_index=False
        ).agg(
            feedback_count=("feedback_id", "count"),
            average_rating=("rating", "mean"),
        )
        summary = summary.drop(columns="feedback_count").merge(ratings, on="category", how="left")
    else:
        metrics = course_summary.assign(
            rating_total=course_summary["average_rating"] * course_summary["feedback_count"]
        )
        totals = metrics.groupby("category", as_index=False).agg(
            rating_total=("rating_total", "sum")
        )
        summary = summary.merge(totals, on="category")
        summary["average_rating"] = (
            summary["rating_total"] / summary["feedback_count"].replace(0, pd.NA)
        )

    summary["completion_rate_pct"] = (
        summary["completed_enrollments"] / summary["enrollments"].replace(0, pd.NA) * 100
    ).fillna(0).round(2)
    for column in ("courses", "enrollments", "completed_enrollments", "feedback_count"):
        summary[column] = summary[column].fillna(0).astype(int)
    summary["average_progress_pct"] = summary["average_progress_pct"].fillna(0).round(2)
    summary["average_rating"] = summary["average_rating"].fillna(0).round(2)
    return summary[columns].sort_values("category").reset_index(drop=True)


def build_course_relationships(course_summary: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return per-course comparisons and pairwise Pearson relationships."""
    measures = ["enrollments", "completion_rate_pct", "average_progress_pct", "average_rating"]
    columns = ["metric_a", "metric_b", "correlation", "courses"]
    if course_summary.empty:
        return course_summary.copy(), pd.DataFrame(columns=columns)
    relationships = []
    for index, metric_a in enumerate(measures):
        for metric_b in measures[index + 1:]:
            pairs = course_summary[[metric_a, metric_b]].dropna()
            correlation = pairs[metric_a].corr(pairs[metric_b]) if len(pairs) > 1 else float("nan")
            relationships.append({
                "metric_a": metric_a,
                "metric_b": metric_b,
                "correlation": round(float(correlation), 3) if pd.notna(correlation) else None,
                "courses": len(pairs),
            })
    return course_summary.copy(), pd.DataFrame(relationships, columns=columns)


def find_at_risk_learners(learner_summary: pd.DataFrame, threshold: float = 40) -> pd.DataFrame:
    """Flag active learners below the selected progress threshold and explain why."""
    if not 0 <= float(threshold) <= 100:
        raise ValueError("Risk threshold must be between 0 and 100.")
    if learner_summary.empty:
        result = learner_summary.copy()
        result["risk_reason"] = pd.Series(dtype=str)
        return result
    flagged = learner_summary[
        (learner_summary["courses_enrolled"] > 0)
        & (learner_summary["average_progress_pct"] < float(threshold))
    ].copy()
    flagged["risk_reason"] = flagged.apply(
        lambda row: (
            f"Progress is {row['average_progress_pct']:.1f}% across "
            f"{row['courses_enrolled']} course(s), below the {float(threshold):g}% review threshold."
        ),
        axis=1,
    )
    return flagged
