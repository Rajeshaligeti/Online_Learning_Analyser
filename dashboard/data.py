"""Dashboard data loading, validation, and upload processing."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

import pandas as pd

from analyzer import build_analytics, build_monthly_trend, load_json, validate_data

DEFAULT_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "learning_data.json"
CSV_ENROLLMENT_FIELDS = {"enrollment_id", "learner_id", "course_id", "progress", "enrolled_on"}


def load_dataset(path: Path = DEFAULT_DATA_PATH) -> dict[str, Any]:
    """Load the project dataset and ensure it can be validated by the analyzer."""
    data = load_json(path)
    if not isinstance(data.get("feedback", []), list):
        raise ValueError("'feedback' must be a list when provided.")
    return data


def analyze_dataset(data: dict[str, Any]) -> dict[str, Any]:
    """Run the existing validation and analytics engine over an in-memory dataset."""
    if not isinstance(data, dict):
        raise ValueError("Dataset must be a JSON object.")
    for collection in ("courses", "learners", "enrollments"):
        if not isinstance(data.get(collection), list):
            raise ValueError(f"Dataset must contain a '{collection}' list.")
    if not isinstance(data.get("feedback", []), list):
        raise ValueError("'feedback' must be a list.")

    raw_counts = {key: len(data.get(key, [])) for key in ("courses", "learners", "enrollments", "feedback")}
    courses, learners, enrollments, feedback = validate_data(data)
    enrollment_df, course_summary, learner_summary, feedback_df = build_analytics(
        courses, learners, enrollments, feedback
    )
    return {
        "data": {"courses": courses, "learners": learners, "enrollments": enrollments, "feedback": feedback},
        "enrollment_df": enrollment_df,
        "course_summary": course_summary,
        "learner_summary": learner_summary,
        "feedback_df": feedback_df,
        "monthly_trend": build_monthly_trend(enrollment_df),
        "raw_counts": raw_counts,
        "valid_counts": {
            "courses": len(courses), "learners": len(learners),
            "enrollments": len(enrollments), "feedback": len(feedback),
        },
        "rejected_counts": {
            key: raw_counts[key] - count
            for key, count in {
                "courses": len(courses), "learners": len(learners),
                "enrollments": len(enrollments), "feedback": len(feedback),
            }.items()
        },
    }


def parse_upload(contents: str, filename: str, reference_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Decode a JSON dataset or CSV enrollment export from a Dash upload."""
    if not contents or "," not in contents:
        raise ValueError("The uploaded file is empty or malformed.")
    try:
        decoded = base64.b64decode(contents.split(",", 1)[1], validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("Could not decode the uploaded file.") from exc

    extension = Path(filename or "").suffix.casefold()
    if extension == ".json":
        try:
            data = json.loads(decoded.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON upload: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON upload must contain an object with dataset collections.")
        return data
    if extension != ".csv":
        raise ValueError("Unsupported file type. Upload a .json dataset or .csv enrollment file.")

    try:
        frame = pd.read_csv(io.BytesIO(decoded), dtype=str, keep_default_na=False)
    except (UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise ValueError(f"Could not read the CSV upload: {exc}") from exc
    missing = sorted(CSV_ENROLLMENT_FIELDS - set(frame.columns))
    if missing:
        raise ValueError(f"Enrollment CSV is missing required columns: {', '.join(missing)}.")
    if reference_data is None:
        reference_data = load_dataset()
    updated = {key: list(reference_data.get(key, [])) for key in ("courses", "learners", "feedback")}
    updated["enrollments"] = frame[list(CSV_ENROLLMENT_FIELDS)].to_dict(orient="records")
    return updated


def serialize_dataset(data: dict[str, Any]) -> str:
    """Serialize a dataset into a Dash Store-safe JSON string."""
    return json.dumps(data, ensure_ascii=False, default=str)


def deserialize_dataset(payload: str | dict[str, Any] | None) -> dict[str, Any]:
    """Decode data from a Dash Store or return the bundled project dataset."""
    if not payload:
        return load_dataset()
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError("Stored dataset is not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise ValueError("Stored dataset must be a JSON object.")
    return payload
