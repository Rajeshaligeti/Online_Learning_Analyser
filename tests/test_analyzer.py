"""Automated unit tests for validation, analytics, filtering, and exports."""
import json
import logging
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyzer import (
    build_analytics,
    build_monthly_trend,
    calculate_completion_rate,
    export_results,
    filter_courses,
    load_json,
    validate_data,
)


def sample_data():
    return {
        "courses": [
            {"course_id": "C1", "course_name": "Python Basics", "category": "Programming"},
            {"course_id": "C2", "course_name": "Pandas Analytics", "category": "Data"},
        ],
        "learners": [
            {"learner_id": "L1", "name": "Asha", "email": "asha@example.com"},
            {"learner_id": "L2", "name": "Ravi", "email": "ravi@example.com"},
        ],
        "enrollments": [
            {"enrollment_id": "E1", "learner_id": "L1", "course_id": "C1", "progress": 100, "enrolled_on": "2026-11-01"},
            {"enrollment_id": "E2", "learner_id": "L2", "course_id": "C1", "progress": 50, "enrolled_on": "2026-11-02"},
            {"enrollment_id": "E3", "learner_id": "L2", "course_id": "C2", "progress": 75, "enrolled_on": "2026-12-03"},
        ],
        "feedback": [
            {"feedback_id": "F1", "learner_id": "L1", "course_id": "C1", "rating": 5, "comment": "Excellent", "submitted_on": "2026-11-04"},
            {"feedback_id": "F2", "learner_id": "L2", "course_id": "C2", "rating": 4, "comment": "Useful", "submitted_on": "2026-12-04"},
        ],
    }


class TestValidation(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.data = sample_data()

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_valid_records_are_accepted(self):
        courses, learners, enrollments, feedback = validate_data(self.data)
        self.assertEqual((len(courses), len(learners), len(enrollments), len(feedback)), (2, 2, 3, 2))

    def test_invalid_email_is_rejected(self):
        self.data["learners"].append(
            {"learner_id": "L3", "name": "Invalid", "email": "not-an-email"}
        )
        _, learners, _, _ = validate_data(self.data)
        self.assertEqual(len(learners), 2)

    def test_duplicate_course_and_learner_ids_are_rejected(self):
        self.data["courses"].append(dict(self.data["courses"][0]))
        self.data["learners"].append(dict(self.data["learners"][0]))
        courses, learners, _, _ = validate_data(self.data)
        self.assertEqual(len(courses), 2)
        self.assertEqual(len(learners), 2)

    def test_progress_below_zero_and_above_100_are_rejected(self):
        for value in (-1, 101, "invalid"):
            row = {
                "enrollment_id": f"BAD{value}", "learner_id": "L1", "course_id": "C2",
                "progress": value, "enrolled_on": "2026-12-01"
            }
            self.data["enrollments"].append(row)
        _, _, enrollments, _ = validate_data(self.data)
        self.assertEqual(len(enrollments), 3)

    def test_unknown_learner_and_course_are_rejected(self):
        self.data["enrollments"].extend([
            {"enrollment_id": "E4", "learner_id": "UNKNOWN", "course_id": "C1", "progress": 50, "enrolled_on": "2026-12-01"},
            {"enrollment_id": "E5", "learner_id": "L1", "course_id": "UNKNOWN", "progress": 50, "enrolled_on": "2026-12-01"},
        ])
        _, _, enrollments, _ = validate_data(self.data)
        self.assertEqual(len(enrollments), 3)

    def test_duplicate_enrollment_is_rejected(self):
        duplicate = dict(self.data["enrollments"][0], enrollment_id="E99")
        self.data["enrollments"].append(duplicate)
        _, _, enrollments, _ = validate_data(self.data)
        self.assertEqual(len(enrollments), 3)

    def test_invalid_date_is_rejected(self):
        self.data["enrollments"].append({
            "enrollment_id": "E4", "learner_id": "L1", "course_id": "C2",
            "progress": 30, "enrolled_on": "not-a-date"
        })
        _, _, enrollments, _ = validate_data(self.data)
        self.assertEqual(len(enrollments), 3)

    def test_feedback_rating_must_be_between_one_and_five(self):
        self.data["feedback"].append({
            "feedback_id": "F3", "learner_id": "L1", "course_id": "C1",
            "rating": 8, "comment": "Bad rating", "submitted_on": "2026-12-01"
        })
        _, _, _, feedback = validate_data(self.data)
        self.assertEqual(len(feedback), 2)


class TestAnalytics(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.data = sample_data()
        self.courses, self.learners, self.enrollments, self.feedback = validate_data(self.data)
        self.enrollment_df, self.course_summary, self.learner_summary, self.feedback_df = build_analytics(
            self.courses, self.learners, self.enrollments, self.feedback
        )

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_completion_rate(self):
        self.assertEqual(calculate_completion_rate(self.enrollment_df), 33.33)

    def test_empty_completion_rate_is_zero(self):
        empty = pd.DataFrame(columns=["progress"])
        self.assertEqual(calculate_completion_rate(empty), 0.0)

    def test_course_enrollment_and_completion_statistics(self):
        row = self.course_summary[self.course_summary["course_id"] == "C1"].iloc[0]
        self.assertEqual(row["enrollments"], 2)
        self.assertEqual(row["completion_rate_pct"], 50.0)

    def test_course_feedback_average(self):
        row = self.course_summary[self.course_summary["course_id"] == "C1"].iloc[0]
        self.assertEqual(row["average_rating"], 5.0)

    def test_filter_by_category_and_minimum_enrollments(self):
        filtered = filter_courses(self.course_summary, category="Programming", min_enrollments=1)
        self.assertEqual(filtered["course_id"].tolist(), ["C1"])

    def test_filter_by_course_name(self):
        filtered = filter_courses(self.course_summary, search="pandas")
        self.assertEqual(filtered["course_id"].tolist(), ["C2"])

    def test_monthly_trend(self):
        trend = build_monthly_trend(self.enrollment_df)
        self.assertEqual(trend["month"].tolist(), ["2026-11", "2026-12"])
        self.assertEqual(trend["enrollments"].tolist(), [2, 1])

    def test_empty_dataset_is_supported(self):
        _, summary, learners, feedback = build_analytics([], [], [], [])
        self.assertTrue(summary.empty)
        self.assertTrue(learners.empty)
        self.assertTrue(feedback.empty)


class TestFilesAndExports(unittest.TestCase):
    def test_json_file_loads(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "data.json"
            path.write_text(json.dumps(sample_data()), encoding="utf-8")
            self.assertEqual(len(load_json(path)["courses"]), 2)

    def test_invalid_json_raises_value_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.json"
            path.write_text("{ invalid", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_json(path)

    def test_missing_collection_raises_value_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "missing.json"
            path.write_text('{"courses": [], "learners": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_json(path)

    def test_exports_are_created(self):
        data = sample_data()
        courses, learners, enrollments, feedback = validate_data(data)
        enrollment_df, course_summary, learner_summary, feedback_df = build_analytics(
            courses, learners, enrollments, feedback
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            report = export_results(
                enrollment_df, course_summary, learner_summary, feedback_df, Path(temp_dir)
            )
            expected = [
                "cleaned_enrollments.csv", "course_summary.csv", "learner_summary.csv",
                "cleaned_feedback.csv", "monthly_trend.csv", "analysis_report.json"
            ]
            for filename in expected:
                self.assertTrue((Path(temp_dir) / filename).exists(), filename)
            self.assertEqual(report["valid_enrollments"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
