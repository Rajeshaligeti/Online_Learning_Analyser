"""Tests for dashboard processing, page rendering, uploads, and exports."""
import base64
import json
import logging
import unittest
import io

import pandas as pd
from openpyxl import load_workbook

from dashboard.analytics import build_period_trend
from dashboard.callbacks import PAGE_LABELS, _filtered, _page_content, _trend_figure
from dashboard.data import analyze_dataset, load_dataset, parse_upload, serialize_dataset
from dashboard.exports import create_export


class DashboardProcessingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.data = load_dataset()

    @classmethod
    def tearDownClass(cls):
        logging.disable(logging.NOTSET)

    def upload(self, filename, content):
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        return f"data:text/plain;base64,{encoded}"

    def test_bundled_dataset_runs_through_existing_analyzer(self):
        result = analyze_dataset(self.data)
        self.assertEqual(result["valid_counts"]["courses"], 5)
        self.assertEqual(result["valid_counts"]["enrollments"], 18)
        self.assertGreater(result["rejected_counts"]["enrollments"], 0)
        self.assertEqual(len(result["course_summary"]), 5)

    def test_json_upload_is_decoded_and_processed(self):
        contents = self.upload("data.json", json.dumps(self.data))
        uploaded = parse_upload(contents, "data.json")
        self.assertEqual(analyze_dataset(uploaded)["valid_counts"]["enrollments"], 18)

    def test_csv_upload_replaces_enrollments_and_checks_schema(self):
        csv_data = "enrollment_id,learner_id,course_id,progress,enrolled_on\nE_NEW,L101,C105,40,2026-12-01\n"
        uploaded = parse_upload(self.upload("enrollments.csv", csv_data), "enrollments.csv", self.data)
        self.assertEqual(uploaded["enrollments"][0]["enrollment_id"], "E_NEW")
        result = analyze_dataset(uploaded)
        self.assertEqual(result["valid_counts"]["enrollments"], 1)
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            parse_upload(self.upload("bad.csv", "learner_id,progress\nL1,50\n"), "bad.csv", self.data)

    def test_upload_rejects_unsupported_and_invalid_json(self):
        with self.assertRaisesRegex(ValueError, "Unsupported file type"):
            parse_upload(self.upload("data.txt", "hello"), "data.txt")
        with self.assertRaisesRegex(ValueError, "Invalid JSON upload"):
            parse_upload(self.upload("data.json", "{bad"), "data.json")

    def test_global_filters_and_instant_search(self):
        _, courses, learners, enrollments, _, _ = _filtered(
            self.data, "Programming", 0, "python", []
        )
        self.assertEqual(courses["category"].unique().tolist(), ["Programming"])
        self.assertTrue(courses["course_name"].str.contains("Python", case=False).all())
        self.assertGreaterEqual(len(enrollments), 1)

    def test_monthly_trend_respects_global_filters(self):
        result, _, _, enrollments, _, _ = _filtered(
            self.data, "Programming", 0, "", []
        )
        self.assertEqual(
            int(result["monthly_trend"]["enrollments"].sum()),
            len(enrollments),
        )

    def test_rule_based_risk_detection_explains_flags(self):
        from dashboard.callbacks import _at_risk

        flagged = _at_risk(analyze_dataset(self.data)["learner_summary"])
        self.assertTrue(flagged["risk_reason"].str.contains("below the 40% review threshold").all())
        self.assertTrue((flagged["average_progress_pct"] < 40).all())

    def test_all_eight_pages_render_with_actual_dataset(self):
        result, courses, learners, enrollments, feedback, _ = _filtered(
            self.data, None, 0, "", []
        )
        for page in PAGE_LABELS:
            with self.subTest(page=page):
                component = _page_content(
                    page, result, courses, learners, enrollments, feedback, True, [],
                )
                self.assertIsNotNone(component.children)

    def test_dash_app_serves_layout_and_registers_callback_routes(self):
        from app import app

        response = app.server.test_client().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Orbit | Learning Intelligence", response.data)
        self.assertTrue(any("page-content.children" in key for key in app.callback_map))
        self.assertIn("/_dash-layout", [rule.rule for rule in app.server.url_map.iter_rules()])

    def test_dash_page_callback_renders_all_pages(self):
        from app import app

        client = app.server.test_client()
        callback_id = next(key for key in app.callback_map if "page-content.children" in key)
        input_values = {
            "active-page": "overview",
            "dataset-store": serialize_dataset(self.data),
            "search-filter": "",
            "category-filter": None,
            "min-enrollments-filter": 0,
            "course-compare-filter": [],
            "app-shell": "app-shell theme-dark",
            "date-window": None,
            "selection-store": {},
            "trend-granularity": "month",
            "trend-metric": "enrollments",
            "trend-chart-type": "line",
            "relationship-x": "enrollments",
            "relationship-y": "average_rating",
            "risk-threshold": 40,
        }
        inputs = [
            {"id": component_id, "property": prop,
             "value": input_values.get(component_id) if component_id != "date-window"
             else (input_values.get("date-window") if prop == "start_date" else None)}
            for component_id, prop in [
                ("active-page", "data"), ("dataset-store", "data"),
                ("search-filter", "value"), ("category-filter", "value"),
                ("min-enrollments-filter", "value"), ("course-compare-filter", "value"),
                ("app-shell", "className"), ("date-window", "start_date"),
                ("date-window", "end_date"), ("selection-store", "data"),
                ("trend-granularity", "value"), ("trend-metric", "value"),
                ("trend-chart-type", "value"), ("relationship-x", "value"),
                ("relationship-y", "value"), ("risk-threshold", "value"),
            ]
        ]
        expected_headings = {
            "overview": "Learning at a glance",
            "courses": "Course analytics",
            "learners": "Learner analytics",
            "feedback": "Feedback analytics",
            "trends": "Enrollment trends",
            "quality": "Data quality",
            "reports": "Reports & exports",
            "dataset": "Dataset management",
        }
        for page, heading in expected_headings.items():
            with self.subTest(page=page):
                inputs[0]["value"] = page
                response = client.post("/_dash-update-component", json={
                    "output": callback_id,
                    "outputs": {"id": "page-content", "property": "children"},
                    "inputs": inputs,
                    "state": [],
                    "changedPropIds": ["active-page.data"],
                })
                self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
                self.assertIn(heading, response.get_data(as_text=True))

    def test_chart_click_and_clear_selection_callbacks_cross_filter(self):
        from app import app

        client = app.server.test_client()
        callback_id = next(
            key for key, value in app.callback_map.items()
            if "selection-store.data" in key
            and any(item["id"] == "overview-course-chart" for item in value["inputs"])
        )
        callback = app.callback_map[callback_id]
        inputs = []
        for item in callback["inputs"]:
            value = None
            if item["id"] in {"clear-selection", "reset-filters"}:
                value = 0
            inputs.append({**item, "value": value})
        course_input = next(item for item in inputs if item["id"] == "overview-course-chart")
        course_id = self.data["courses"][0]["course_id"]
        course_input["value"] = {"points": [{"customdata": [course_id]}]}
        states = [
            {**item, "value": {} if item["id"] == "selection-store" else "month"}
            for item in callback["state"]
        ]
        response = client.post("/_dash-update-component", json={
            "output": callback_id,
            "outputs": {"id": "selection-store", "property": "data"},
            "inputs": inputs,
            "state": states,
            "changedPropIds": ["overview-course-chart.clickData"],
        })
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(response.get_json()["response"]["selection-store"]["data"]["course_id"], course_id)

        next(item for item in inputs if item["id"] == "clear-selection")["value"] = 1
        response = client.post("/_dash-update-component", json={
            "output": callback_id,
            "outputs": {"id": "selection-store", "property": "data"},
            "inputs": inputs,
            "state": states,
            "changedPropIds": ["clear-selection.n_clicks"],
        })
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(response.get_json()["response"]["selection-store"]["data"], {})

        next(item for item in inputs if item["id"] == "clear-selection")["value"] = 0
        period = "2026-10"
        next(item for item in inputs if item["id"] == "enrollment-trend-chart")["value"] = {
            "points": [{"customdata": [period]}]
        }
        response = client.post("/_dash-update-component", json={
            "output": callback_id,
            "outputs": {"id": "selection-store", "property": "data"},
            "inputs": inputs,
            "state": states,
            "changedPropIds": ["enrollment-trend-chart.clickData"],
        })
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        selection = response.get_json()["response"]["selection-store"]["data"]
        self.assertEqual(selection, {"period": period, "granularity": "month"})

    def test_course_table_row_cross_filters_dashboard(self):
        from app import app

        client = app.server.test_client()
        callback_id = next(
            key for key, value in app.callback_map.items()
            if "selection-store.data" in key
            and any(item["id"] == "course-table" for item in value["inputs"])
        )
        callback = app.callback_map[callback_id]
        course_id = self.data["courses"][0]["course_id"]
        response = client.post("/_dash-update-component", json={
            "output": callback_id,
            "outputs": {"id": "selection-store", "property": "data"},
            "inputs": [{"id": "course-table", "property": "active_cell",
                        "value": {"row": 0, "column": 0}}],
            "state": [{"id": "course-table", "property": "data",
                       "value": [{"course_id": course_id}]}],
            "changedPropIds": ["course-table.active_cell"],
        })
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(
            response.get_json()["response"]["selection-store"]["data"]["course_id"],
            course_id,
        )

    def test_learner_row_opens_filtered_course_drilldown(self):
        from app import app

        client = app.server.test_client()
        callback_id = next(key for key in app.callback_map if "learner-detail.children" in key)
        learner_rows = analyze_dataset(self.data)["learner_summary"].to_dict("records")
        learner = next(row for row in learner_rows if row["courses_enrolled"] > 0)
        selected_rows = [learner]
        callback = app.callback_map[callback_id]
        values = {
            "learner-table": {"active_cell": {"row": 0, "column": 0, "column_id": "name"}},
            "dataset-store": {"data": serialize_dataset(self.data)},
            "search-filter": {"value": ""},
            "category-filter": {"value": None},
            "min-enrollments-filter": {"value": 0},
            "date-window": {"start_date": None, "end_date": None},
            "selection-store": {"data": {}},
            "trend-granularity": {"value": "month"},
        }
        inputs = [
            {"id": item["id"], "property": item["property"],
             "value": values[item["id"]][item["property"]]}
            for item in callback["inputs"]
        ]
        states = [{"id": item["id"], "property": item["property"], "value": selected_rows}
                  for item in callback["state"]]
        response = client.post("/_dash-update-component", json={
            "output": callback_id,
            "outputs": {"id": "learner-detail", "property": "children"},
            "inputs": inputs,
            "state": states,
            "changedPropIds": ["learner-table.active_cell"],
        })
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        content = response.get_data(as_text=True)
        self.assertIn(learner["name"], content)
        self.assertIn("course_name", content)

    def test_trend_controls_build_each_supported_chart_type_and_metric(self):
        trend = build_period_trend(analyze_dataset(self.data)["enrollment_df"], "month")
        for chart_type in ("line", "bar", "area"):
            for metric in ("enrollments", "completed_enrollments", "completion_rate_pct", "average_progress_pct"):
                with self.subTest(chart=chart_type, metric=metric):
                    figure = _trend_figure(trend, metric, chart_type, True)
                    self.assertGreater(len(figure.data), 0)

    def test_upload_and_refresh_callbacks_update_the_dataset(self):
        from app import app

        client = app.server.test_client()
        callback_id = next(key for key in app.callback_map if "dataset-store.data" in key)
        outputs = [
            {"id": "dataset-store", "property": "data"},
            {"id": "upload-status", "property": "children"},
            {"id": "data-status", "property": "children"},
        ]
        upload_content = self.upload("data.json", json.dumps(self.data))
        payload = {
            "output": callback_id,
            "outputs": outputs,
            "inputs": [
                {"id": "upload-dataset", "property": "contents", "value": upload_content},
                {"id": "refresh-button", "property": "n_clicks", "value": 0},
            ],
            "state": [
                {"id": "upload-dataset", "property": "filename", "value": "data.json"},
                {"id": "dataset-store", "property": "data", "value": None},
            ],
            "changedPropIds": ["upload-dataset.contents"],
        }
        response = client.post("/_dash-update-component", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        store = response.get_json()["response"]["dataset-store"]["data"]
        self.assertEqual(json.loads(store)["courses"], self.data["courses"])
        self.assertIn("uploaded and processed", response.get_data(as_text=True))

        payload["inputs"][0]["value"] = None
        payload["inputs"][1]["value"] = 1
        payload["state"][1]["value"] = store
        payload["changedPropIds"] = ["refresh-button.n_clicks"]
        response = client.post("/_dash-update-component", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertIn("Dataset reprocessed", response.get_data(as_text=True))

    def test_export_callbacks_produce_downloads_for_all_formats(self):
        from app import app

        client = app.server.test_client()
        payload = {
            "output": "export-download.data",
            "outputs": {"id": "export-download", "property": "data"},
            "inputs": [
                {"id": "export-csv", "property": "n_clicks", "value": 0},
                {"id": "export-xlsx", "property": "n_clicks", "value": 0},
                {"id": "export-pdf", "property": "n_clicks", "value": 0},
            ],
            "state": [
                {"id": "dataset-store", "property": "data", "value": serialize_dataset(self.data)},
                {"id": "search-filter", "property": "value", "value": ""},
                {"id": "category-filter", "property": "value", "value": None},
                {"id": "min-enrollments-filter", "property": "value", "value": 0},
                {"id": "course-compare-filter", "property": "value", "value": []},
                {"id": "date-window", "property": "start_date", "value": None},
                {"id": "date-window", "property": "end_date", "value": None},
                {"id": "selection-store", "property": "data", "value": {}},
                {"id": "trend-granularity", "property": "value", "value": "month"},
            ],
        }
        expected = {
            "export-csv": ("online_learning_course_summary.csv", b"\xef\xbb\xbfpopularity_rank"),
            "export-xlsx": ("online_learning_report.xlsx", b"PK"),
            "export-pdf": ("online_learning_report.pdf", b"%PDF"),
        }
        for index, (button_id, (filename, signature)) in enumerate(expected.items()):
            with self.subTest(format=button_id):
                payload["inputs"][index]["value"] = 1
                payload["changedPropIds"] = [f"{button_id}.n_clicks"]
                response = client.post("/_dash-update-component", json=payload)
                self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
                download = response.get_json()["response"]["export-download"]["data"]
                content = base64.b64decode(download["content"])
                self.assertEqual(download["filename"], filename)
                self.assertTrue(content.startswith(signature))
                payload["inputs"][index]["value"] = 0

    def test_csv_excel_and_pdf_exports_are_readable(self):
        tables = {"courses": pd.DataFrame([{"course": "Python", "enrollments": 3}])}
        csv_bytes = create_export("csv", tables)
        self.assertIn(b"Python", csv_bytes)

        excel_bytes = create_export("xlsx", tables)
        workbook = load_workbook(filename=io.BytesIO(excel_bytes), read_only=True)
        self.assertEqual(workbook.sheetnames, ["courses"])
        self.assertEqual(workbook["courses"]["A2"].value, "Python")
        workbook.close()

        pdf_bytes = create_export("pdf", tables)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_store_round_trip_preserves_dataset(self):
        from dashboard.data import deserialize_dataset

        self.assertEqual(deserialize_dataset(serialize_dataset(self.data)), self.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
