"""Tests for descriptive cohorts, benchmarks, relationships, and risk segments."""
import logging
import unittest

import pandas as pd

from dashboard.analytics import (
    build_category_benchmarks,
    build_cohort_summary,
    build_course_relationships,
    build_period_trend,
    find_at_risk_learners,
)
from dashboard.callbacks import _filtered
from dashboard.data import analyze_dataset, load_dataset


class DashboardAnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.analysis = analyze_dataset(load_dataset())

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def test_trend_aggregates_enrollment_records_by_each_supported_period(self):
        enrollments = self.analysis["enrollment_df"]
        monthly = build_period_trend(enrollments, "month")
        quarterly = build_period_trend(enrollments, "quarter")
        yearly = build_period_trend(enrollments, "year")

        self.assertIn("period", monthly.columns)
        self.assertEqual(int(monthly["enrollments"].sum()), len(enrollments))
        self.assertEqual(int(quarterly["enrollments"].sum()), len(enrollments))
        self.assertEqual(int(yearly["enrollments"].sum()), len(enrollments))
        self.assertEqual(yearly["period"].tolist(), ["2026"])

    def test_cohorts_report_progress_completion_and_record_counts(self):
        cohort = build_cohort_summary(self.analysis["enrollment_df"], "month")

        self.assertIn("cohort", cohort.columns)
        self.assertEqual(int(cohort["enrollments"].sum()), len(self.analysis["enrollment_df"]))
        self.assertTrue(cohort["completion_rate_pct"].between(0, 100).all())

    def test_category_benchmarks_weight_metrics_by_underlying_records(self):
        courses = pd.DataFrame([
            {"course_id": "C1", "category": "Data", "enrollments": 2,
             "completed_learners": 2, "average_progress_pct": 100,
             "feedback_count": 1, "average_rating": 5},
            {"course_id": "C2", "category": "Data", "enrollments": 8,
             "completed_learners": 0, "average_progress_pct": 50,
             "feedback_count": 3, "average_rating": 3},
        ])

        benchmark = build_category_benchmarks(courses).iloc[0]

        self.assertEqual(benchmark["completion_rate_pct"], 20.0)
        self.assertEqual(benchmark["average_progress_pct"], 60.0)
        self.assertEqual(benchmark["average_rating"], 3.5)

    def test_course_relationships_include_sample_size_and_noncausal_correlation(self):
        _, correlations = build_course_relationships(self.analysis["course_summary"])

        self.assertGreater(len(correlations), 0)
        self.assertTrue((correlations["courses"] <= len(self.analysis["course_summary"])).all())
        self.assertTrue(correlations["metric_a"].ne(correlations["metric_b"]).all())

    def test_risk_threshold_is_configurable_and_validated(self):
        learners = self.analysis["learner_summary"]
        low_threshold = find_at_risk_learners(learners, 20)
        high_threshold = find_at_risk_learners(learners, 60)

        self.assertLessEqual(len(low_threshold), len(high_threshold))
        self.assertTrue(high_threshold["risk_reason"].str.contains("60%").all())
        with self.assertRaisesRegex(ValueError, "between 0 and 100"):
            find_at_risk_learners(learners, 101)

    def test_date_range_and_course_selection_cross_filter_records(self):
        dataset = load_dataset()
        all_result, _, _, _, _, _ = _filtered(dataset, None, 0, "", [])
        course_id = all_result["course_summary"].iloc[0]["course_id"]
        date = all_result["enrollment_df"].iloc[0]["enrolled_on"].date().isoformat()

        result, courses, _, enrollments, _, _ = _filtered(
            dataset, None, 0, "", [], date, date, {"course_id": course_id}, "month"
        )

        self.assertTrue(courses["course_id"].eq(course_id).all())
        self.assertTrue(enrollments["course_id"].eq(course_id).all())
        self.assertTrue(enrollments["enrolled_on"].dt.date.astype(str).eq(date).all())
        self.assertEqual(int(result["monthly_trend"]["enrollments"].sum()), len(enrollments))

    def test_period_selection_is_applied_to_trends_and_enrollments(self):
        dataset = load_dataset()
        base, _, _, _, _, _ = _filtered(dataset, None, 0, "", [])
        period = base["monthly_trend"].iloc[0]["period"]

        result, _, _, enrollments, _, _ = _filtered(
            dataset, None, 0, "", [], selection={"period": period, "granularity": "month"}
        )

        self.assertTrue(enrollments["enrolled_on"].dt.to_period("M").astype(str).eq(period).all())
        self.assertEqual(int(result["monthly_trend"]["enrollments"].sum()), len(enrollments))


if __name__ == "__main__":
    unittest.main(verbosity=2)
