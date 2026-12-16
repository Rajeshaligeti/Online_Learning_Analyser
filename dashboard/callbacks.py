"""Dash callbacks for navigation, filtered analytics, uploads, and exports."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from analyzer import build_analytics, calculate_completion_rate, filter_courses
from dashboard.analytics import (
    GRANULARITY_FREQUENCIES,
    build_category_benchmarks,
    build_cohort_summary,
    build_course_relationships,
    build_period_trend,
    find_at_risk_learners,
)
from dashboard.data import analyze_dataset, deserialize_dataset, parse_upload, serialize_dataset
from dashboard.exports import create_export
from dashboard.layout import NAV_ITEMS, data_table, metric_card, panel


PAGE_LABELS = dict((page, label) for page, label, _ in NAV_ITEMS)


def _figure(fig, dark=True):
    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Segoe UI, sans-serif", "size": 12},
        margin={"l": 8, "r": 8, "t": 24, "b": 8},
        legend={"orientation": "h", "y": 1.12, "x": 0},
        hoverlabel={"bgcolor": "#182235" if dark else "#ffffff", "font_size": 12},
        hovermode="closest",
    )
    return fig


def _graph(figure, height=300, graph_id=None):
    figure.update_layout(height=height, clickmode="event+select", uirevision=graph_id or "orbit")
    graph_options = {
        "figure": figure,
        "config": {"displayModeBar": False, "responsive": True, "scrollZoom": False},
    }
    if graph_id:
        graph_options["id"] = graph_id
    return dcc.Graph(**graph_options)


def _apply_theme(component, dark):
    """Apply the selected palette to graphs nested in the current page layout."""
    if isinstance(component, (list, tuple)):
        for item in component:
            _apply_theme(item, dark)
    elif hasattr(component, "children"):
        if component.__class__.__name__ == "Graph":
            component.figure.update_layout(
                template="plotly_dark" if dark else "plotly_white",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font={"color": "#e9eef8" if dark else "#25314a"},
            )
        _apply_theme(component.children, dark)


def _heading(title, description, eyebrow="ANALYTICS"):
    return html.Div([
        html.Div(eyebrow, className="page-eyebrow"),
        html.H1(title, className="page-title"),
        html.P(description, className="page-description"),
    ], className="page-heading")


def _filtered(
    data,
    category,
    minimum,
    search,
    compare,
    start_date=None,
    end_date=None,
    selection=None,
    granularity="month",
):
    base = analyze_dataset(data)
    course_frame = pd.DataFrame(
        base["data"]["courses"], columns=["course_id", "course_name", "category"]
    )
    learner_frame = pd.DataFrame(
        base["data"]["learners"], columns=["learner_id", "name", "email"]
    )
    enrollment_frame = base["enrollment_df"].copy()
    feedback_frame = base["feedback_df"].copy()
    needle = (search or "").strip().casefold()
    if category:
        course_frame = course_frame[course_frame["category"].str.casefold() == category.casefold()]
    category_course_ids = set(course_frame["course_id"])
    if selection and selection.get("course_id"):
        category_course_ids &= {selection["course_id"]}

    date_start = pd.to_datetime(start_date, errors="coerce")
    date_end = pd.to_datetime(end_date, errors="coerce")
    if pd.notna(date_start):
        enrollment_frame = enrollment_frame[enrollment_frame["enrolled_on"] >= date_start]
        feedback_frame = feedback_frame[
            pd.to_datetime(feedback_frame["submitted_on"], errors="coerce") >= date_start
        ] if not feedback_frame.empty else feedback_frame
    if pd.notna(date_end):
        exclusive_end = date_end.normalize() + pd.Timedelta(days=1)
        enrollment_frame = enrollment_frame[enrollment_frame["enrolled_on"] < exclusive_end]
        feedback_frame = feedback_frame[
            pd.to_datetime(feedback_frame["submitted_on"], errors="coerce") < exclusive_end
        ] if not feedback_frame.empty else feedback_frame

    selected_period = selection.get("period") if selection else None
    selected_granularity = selection.get("granularity", granularity) if selection else granularity
    if selected_period and not enrollment_frame.empty:
        frequency = GRANULARITY_FREQUENCIES.get(selected_granularity)
        if frequency:
            enrollment_frame = enrollment_frame[
                enrollment_frame["enrolled_on"].dt.to_period(frequency).astype(str) == selected_period
            ]

    matching_course_ids = set(category_course_ids)
    matching_learner_ids = set()
    if needle:
        matching_courses = course_frame[
            course_frame["course_name"].str.casefold().str.contains(needle, regex=False, na=False)
        ]
        matching_course_ids = set(matching_courses["course_id"]) & category_course_ids
        matching_learners = learner_frame[
            learner_frame["name"].str.casefold().str.contains(needle, regex=False, na=False)
            | learner_frame["email"].str.casefold().str.contains(needle, regex=False, na=False)
        ]
        matching_learner_ids = set(matching_learners["learner_id"])
        enrollment_frame = enrollment_frame[
            (enrollment_frame["course_id"].isin(matching_course_ids))
            | (
                enrollment_frame["learner_id"].isin(matching_learner_ids)
                & enrollment_frame["course_id"].isin(category_course_ids)
            )
        ]
        final_course_ids = matching_course_ids | set(enrollment_frame["course_id"])
        learner_ids = matching_learner_ids | set(enrollment_frame["learner_id"])
    else:
        enrollment_frame = enrollment_frame[enrollment_frame["course_id"].isin(category_course_ids)]
        final_course_ids = set(category_course_ids)
        learner_ids = set(learner_frame["learner_id"])

    course_records = course_frame[course_frame["course_id"].isin(final_course_ids)].to_dict("records")
    learner_records = learner_frame[learner_frame["learner_id"].isin(learner_ids)].to_dict("records")
    relevant_feedback = feedback_frame[
        feedback_frame["course_id"].isin(final_course_ids)
        & (
            feedback_frame["course_id"].isin(matching_course_ids)
            | feedback_frame["learner_id"].isin(matching_learner_ids)
            if needle else True
        )
    ]
    minimum_count = max(0, int(minimum or 0))
    _, initial_courses, _, _ = build_analytics(
        course_records, learner_records, enrollment_frame.to_dict("records"),
        relevant_feedback.to_dict("records"),
    )
    courses = filter_courses(initial_courses, min_enrollments=minimum_count)
    visible_ids = set(courses["course_id"])
    enrollment_frame = enrollment_frame[enrollment_frame["course_id"].isin(visible_ids)]
    relevant_feedback = relevant_feedback[relevant_feedback["course_id"].isin(visible_ids)]

    active_learner_ids = set(enrollment_frame["learner_id"])
    final_learner_records = [
        row for row in learner_records
        if row["learner_id"] in active_learner_ids
        or not needle
        or row["learner_id"] in matching_learner_ids
    ]
    enrollment_df, courses, learners, feedback = build_analytics(
        courses[["course_id", "course_name", "category"]].to_dict("records"),
        final_learner_records,
        enrollment_frame.to_dict("records"),
        relevant_feedback.to_dict("records"),
    )
    result = dict(base)
    result.update({
        "data": {
            "courses": courses[["course_id", "course_name", "category"]].to_dict("records"),
            "learners": final_learner_records,
        },
        "enrollment_df": enrollment_df,
        "course_summary": courses,
        "learner_summary": learners,
        "feedback_df": feedback,
        "monthly_trend": build_period_trend(enrollment_df, granularity),
        "cohort_summary": build_cohort_summary(enrollment_df, granularity),
        "category_benchmarks": build_category_benchmarks(courses, enrollment_df, feedback),
    })
    relationship_courses, relationships = build_course_relationships(courses)
    result["course_relationships"] = relationship_courses
    result["relationship_correlations"] = relationships
    return (
        result, courses.reset_index(drop=True), learners.reset_index(drop=True),
        enrollment_df, feedback, visible_ids,
    )


def _kpis(courses, learners, enrollments, feedback):
    completed = int(enrollments["completed"].sum()) if not enrollments.empty else 0
    avg_rating = round(float(feedback["rating"].mean()), 2) if not feedback.empty else 0.0
    return dbc.Row([
        dbc.Col(metric_card("Courses in view", f"{len(courses):,}", "Available learning paths", "◫"), md=6, xl=3),
        dbc.Col(metric_card("Learners", f"{len(learners):,}", "Learner profiles", "♙"), md=6, xl=3),
        dbc.Col(metric_card("Enrollments", f"{len(enrollments):,}", f"{completed:,} completed · {calculate_completion_rate(enrollments):.1f}% rate", "↗"), md=6, xl=3),
        dbc.Col(metric_card("Average rating", f"{avg_rating:.2f}", f"From {len(feedback):,} valid reviews", "☆"), md=6, xl=3),
    ], className="g-3 kpi-row")


def _empty_figure(message="No records match the current filters."):
    fig = go.Figure()
    fig.add_annotation(text=message, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                       font={"size": 14, "color": "#93a0b7"})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _figure(fig)


def _trend_figure(monthly, metric, chart_type, dark):
    metric_labels = {
        "enrollments": "Enrollments",
        "completed_enrollments": "Completed enrollments",
        "completion_rate_pct": "Completion rate (%)",
        "average_progress_pct": "Average progress (%)",
    }
    if monthly.empty:
        return _empty_figure("No enrollment periods match this date window.")
    metric = metric if metric in metric_labels else "enrollments"
    chart_type = chart_type if chart_type in {"line", "bar", "area"} else "line"
    common = {
        "data_frame": monthly,
        "x": "period",
        "y": metric,
        "custom_data": ["period"],
        "labels": {"period": "", metric: metric_labels[metric]},
        "hover_data": {
            "enrollments": ":,",
            "completed_enrollments": ":,",
            "completion_rate_pct": ":.1f",
            "average_progress_pct": ":.1f",
        },
    }
    if chart_type == "bar":
        fig = px.bar(**common, color_discrete_sequence=["#8294ff"])
    elif chart_type == "area":
        fig = px.area(**common, markers=True, color_discrete_sequence=["#8294ff"])
    else:
        fig = px.line(**common, markers=True, color_discrete_sequence=["#8294ff"])
    return _figure(fig, dark)


def _recommendations(courses):
    if courses.empty:
        return html.Div("No course recommendations are available for this filter.", className="empty-note")
    median_enrollments = float(courses["enrollments"].median())
    average_completion = float(courses["completion_rate_pct"].mean())
    suggestions = []
    for row in courses.to_dict("records"):
        if row["average_rating"] >= 4 and row["enrollments"] <= median_enrollments:
            action, reason = "Increase discovery", "Strong learner rating with below-median enrollment."
        elif row["completion_rate_pct"] < average_completion:
            action, reason = "Review course flow", "Completion is below the filtered course average."
        else:
            action, reason = "Maintain momentum", "Engagement and completion are performing steadily."
        suggestions.append(html.Div([
            html.Div([html.Strong(row["course_name"]), dbc.Badge(action, color="light", className="recommendation-badge")],
                     className="d-flex justify-content-between gap-2"),
            html.Div(reason, className="recommendation-reason"),
        ], className="recommendation-item"))
    return html.Div(suggestions)


def _at_risk(learners, threshold=40):
    return find_at_risk_learners(learners, threshold)


def _page_content(
    page,
    result,
    courses,
    learners,
    enrollments,
    feedback,
    dark,
    compare,
    trend_metric="enrollments",
    trend_chart_type="line",
    relationship_x="enrollments",
    relationship_y="average_rating",
    risk_threshold=40,
):
    palette = px.colors.qualitative.Set2
    category_benchmarks = result["category_benchmarks"]
    if page == "overview":
        course_fig = px.bar(
            courses.sort_values("enrollments"),
            x="enrollments", y="course_name", orientation="h",
            color="completion_rate_pct", color_continuous_scale="Tealgrn",
            custom_data=["course_id"],
            hover_data={"course_id": False, "enrollments": ":,", "completion_rate_pct": ":.1f",
                        "average_rating": ":.2f", "average_progress_pct": ":.1f"},
            labels={"course_name": "", "enrollments": "Enrollments",
                    "completion_rate_pct": "Completion rate (%)"},
        ) if not courses.empty else _empty_figure()
        trend_fig = _trend_figure(result["monthly_trend"], trend_metric, trend_chart_type, dark)
        cohorts = result["cohort_summary"]
        cohort_fig = px.bar(
            cohorts, x="cohort", y="completion_rate_pct",
            color="average_progress_pct", color_continuous_scale="Tealgrn",
            custom_data=["cohort"], hover_data={"enrollments": ":,", "average_progress_pct": ":.1f"},
            labels={"cohort": "Enrollment cohort", "completion_rate_pct": "Completion rate (%)",
                    "average_progress_pct": "Average progress (%)"},
        ) if not cohorts.empty else _empty_figure("No enrollment cohorts match this date window.")
        return html.Div([
            _heading("Learning at a glance", "Explore course momentum, cohort outcomes, and learner support signals."),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Course performance", _graph(_figure(course_fig, dark), 320, "overview-course-chart"),
                              "Click a course to cross-filter dashboard insights"), lg=7),
                dbc.Col(panel("Learning momentum", _graph(trend_fig, 320, "overview-trend-chart"),
                              "Use the global controls to change metric, chart, and time scale"), lg=5),
            ], className="g-3 section-row"),
            dbc.Row([
                dbc.Col(panel("Enrollment cohort outcomes", _graph(_figure(cohort_fig, dark), 280, "cohort-chart"),
                              "Current progress and completion by enrollment period"), lg=6),
                dbc.Col(panel("Course recommendations", _recommendations(courses),
                              "Rule-based next actions with a transparent reason"), lg=6),
            ], className="g-3 section-row"),
            panel("Top courses", data_table(
                courses.head(5)[["popularity_rank", "course_id", "course_name", "enrollments",
                                 "completion_rate_pct", "average_rating"]],
                table_id="course-table", page_size=5,
            ), "Select a row to focus course analytics"),
        ])

    if page == "courses":
        plot_data = courses[courses["course_id"].isin(compare)] if compare else courses
        x_metric = relationship_x if relationship_x in courses.columns else "enrollments"
        y_metric = relationship_y if relationship_y in courses.columns else "average_rating"
        if x_metric == y_metric:
            y_metric = "completion_rate_pct" if x_metric != "completion_rate_pct" else "average_rating"
        metric_labels = {
            "enrollments": "Enrollments",
            "completion_rate_pct": "Completion rate (%)",
            "average_progress_pct": "Average progress (%)",
            "average_rating": "Average rating",
        }
        relationship = px.scatter(
            plot_data, x=x_metric, y=y_metric,
            color="category", hover_name="course_name",
            custom_data=["course_id"],
            hover_data={"course_id": False, "enrollments": ":,", "completion_rate_pct": ":.1f",
                        "average_progress_pct": ":.1f", "average_rating": ":.2f"},
            labels={x_metric: metric_labels[x_metric], y_metric: metric_labels[y_metric]},
            color_discrete_sequence=palette,
        ) if not plot_data.empty else _empty_figure("Select courses above or clear the current course selection.")
        benchmarks = category_benchmarks
        benchmark_fig = px.bar(
            benchmarks, x="category", y=["completion_rate_pct", "average_progress_pct"],
            barmode="group", color_discrete_sequence=["#8495ff", "#45d6b0"],
            labels={"value": "Percent", "category": ""},
        ) if not benchmarks.empty else _empty_figure("No category benchmarks for this selection.")
        return html.Div([
            _heading("Course analytics", "Compare course engagement, experience, and category-level outcomes."),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Course relationships", _graph(_figure(relationship, dark), 350,
                                                               "course-relationship-chart"),
                              "Click a point to focus all dashboard data; hover to inspect multiple measures"), lg=7),
                dbc.Col(panel("Category benchmarks", _graph(_figure(benchmark_fig, dark), 350),
                              "Enrollment-weighted completion and progress averages"), lg=5),
            ], className="g-3 section-row"),
            dbc.Row([
                dbc.Col(panel("Course performance table", data_table(
                    courses, table_id="course-table", page_size=8,
                ), "Select a course row to cross-filter the dashboard"), lg=8),
                dbc.Col(panel("Recommended next actions", _recommendations(courses)), lg=4),
            ], className="g-3 section-row"),
            panel("Relationship strength", data_table(
                result["relationship_correlations"], page_size=6,
            ), "Pearson correlations across visible courses are descriptive and not causal"),
        ])

    if page == "learners":
        risk = _at_risk(learners, risk_threshold)
        active_learners = learners[learners["courses_enrolled"] > 0]
        progress = px.histogram(
            active_learners, x="average_progress_pct", nbins=10,
            color_discrete_sequence=["#8196ff"],
            hover_data=["courses_enrolled", "completed_courses"],
            labels={"average_progress_pct": "Average progress (%)"},
        ) if not active_learners.empty else _empty_figure("No active learners match this selection.")
        risk_columns = [
            {"name": "Learner", "id": "name"},
            {"name": "Courses", "id": "courses_enrolled"},
            {"name": "Avg. progress", "id": "average_progress_pct"},
            {"name": "Why flagged", "id": "risk_reason"},
        ]
        detail = html.Div("Select a learner row to inspect their enrollments.", id="learner-detail",
                          className="detail-placeholder")
        risk_subtitle = (
            f"Active learners below {float(risk_threshold):g}% average progress; "
            "every flag includes the measured reason"
        )
        return html.Div([
            _heading("Learner analytics", "Explore progress patterns and identify learners who may need support."),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Progress distribution", _graph(_figure(progress, dark), 310),
                              "Hover for enrolled and completed course counts"), lg=5),
                dbc.Col(panel("Learners for follow-up", data_table(
                    risk, columns=risk_columns, table_id="at-risk-table", page_size=6,
                ), risk_subtitle), lg=7),
            ], className="g-3 section-row"),
            dbc.Row([
                dbc.Col(panel("Learner roster", data_table(
                    learners, table_id="learner-table", page_size=8,
                ), "Select a learner row for a course-by-course drill-down"), lg=8),
                dbc.Col(panel("Learner drill-down", detail, "Enrollment progress and completion details"), lg=4),
            ], className="g-3 section-row"),
        ])

    if page == "feedback":
        rating_counts = (
            feedback.assign(rating=feedback["rating"].round().astype(int))
            .groupby("rating", as_index=False).size()
            if not feedback.empty else pd.DataFrame(columns=["rating", "size"])
        )
        rating_fig = px.bar(
            rating_counts, x="rating", y="size", text="size",
            labels={"rating": "Rating", "size": "Reviews"},
            color="rating", color_continuous_scale="Blues",
            hover_data={"size": True},
        ) if not rating_counts.empty else _empty_figure("No feedback matches this date and course selection.")
        course_ratings = courses[courses["feedback_count"] > 0].sort_values("average_rating")
        course_fig = px.bar(
            course_ratings, x="average_rating", y="course_name", orientation="h",
            color="average_rating", color_continuous_scale="Sunset",
            custom_data=["course_id"],
            hover_data={"course_id": False, "feedback_count": True, "enrollments": True},
            labels={"average_rating": "Average rating", "course_name": ""},
        ) if not course_ratings.empty else _empty_figure("No rated courses match this selection.")
        return html.Div([
            _heading("Feedback analytics", "Understand learner sentiment and compare ratings with course outcomes."),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Rating distribution", _graph(_figure(rating_fig, dark), 320),
                              "Valid learner scores from 1 to 5"), lg=5),
                dbc.Col(panel("Average rating by course", _graph(_figure(course_fig, dark), 320,
                                                                    "feedback-course-chart"),
                              "Click a course to compare its outcomes across pages"), lg=7),
            ], className="g-3 section-row"),
            panel("Feedback records", data_table(feedback, page_size=8),
                  "Sortable review records for the selected date and course window"),
        ])

    if page == "trends":
        trend_fig = _trend_figure(result["monthly_trend"], trend_metric, trend_chart_type, dark)
        cohorts = result["cohort_summary"]
        cohort_fig = px.scatter(
            cohorts, x="enrollments", y="completion_rate_pct", size="average_progress_pct",
            color="average_progress_pct", color_continuous_scale="Tealgrn",
            custom_data=["cohort"], hover_name="cohort",
            hover_data={"enrollments": ":,", "completed_enrollments": ":,",
                        "average_progress_pct": ":.1f", "completion_rate_pct": ":.1f"},
            labels={"enrollments": "Enrollments", "completion_rate_pct": "Completion rate (%)",
                    "average_progress_pct": "Average progress (%)"},
        ) if not cohorts.empty else _empty_figure("No enrollment cohorts in the selected window.")
        return html.Div([
            _heading("Enrollment trends", "Adjust date windows and period granularity to explore learning momentum."),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Enrollment trend", _graph(trend_fig, 350, "enrollment-trend-chart"),
                              "Click a period to cross-filter the dashboard; metric and chart type are configurable"), lg=7),
                dbc.Col(panel("Cohort outcomes", _graph(_figure(cohort_fig, dark), 350, "cohort-chart"),
                              "A descriptive snapshot by enrollment period, not longitudinal retention"), lg=5),
            ], className="g-3 section-row"),
            panel("Period detail", data_table(result["monthly_trend"], page_size=10),
                  "The table follows the active date window, period granularity, and chart selection"),
        ])

    if page == "quality":
        rejected = result["rejected_counts"]
        quality = pd.DataFrame([
            {"collection": name.title(), "records received": result["raw_counts"][name],
             "valid records": result["valid_counts"][name], "rejected": rejected[name],
             "quality rate (%)": round(result["valid_counts"][name] / result["raw_counts"][name] * 100, 2)
             if result["raw_counts"][name] else 100.0}
            for name in ("courses", "learners", "enrollments", "feedback")
        ])
        return html.Div([
            _heading("Data quality", "Validation and duplicate detection use the existing analysis engine.",
                     "TRUST & VALIDATION"),
            _kpis(courses, learners, enrollments, feedback),
            dbc.Row([
                dbc.Col(panel("Validation summary", data_table(quality, page_size=4),
                              "Records rejected for missing fields, invalid values, references, or duplicates"), lg=8),
                dbc.Col(panel("Validation rules", html.Ul([
                    html.Li("Unique course, learner, enrollment, and feedback identifiers."),
                    html.Li("Known learner and course references for enrollments and feedback."),
                    html.Li("Progress from 0 to 100 and rating from 1 to 5."),
                    html.Li("Valid dates, required fields, and email-like learner addresses."),
                    html.Li("One enrollment per learner-course pair."),
                ], className="quality-rules")), lg=4),
            ], className="g-3 section-row"),
            dbc.Alert("Invalid rows are excluded from metrics. Correct source records and reprocess to update the dashboard.",
                      color="info", className="subtle-alert"),
        ])

    if page == "reports":
        export_tables = {
            "course_summary": courses,
            "learner_summary": learners,
            "enrollments": enrollments,
            "feedback": feedback,
            "period_trend": result["monthly_trend"],
            "cohort_summary": result["cohort_summary"],
            "category_benchmarks": category_benchmarks,
        }
        descriptions = [
            ("CSV", "Portable filtered course summary.", "export-csv"),
            ("Excel workbook", "Separate sheets for filtered insights and cohorts.", "export-xlsx"),
            ("PDF report", "Presentation-ready filtered tables.", "export-pdf"),
        ]
        return html.Div([
            _heading("Reports & exports", "Create shareable reports from the active filters and selections.", "DELIVERABLES"),
            dbc.Row([
                dbc.Col(dbc.Card(dbc.CardBody([
                    html.Div("⇩", className="export-icon"),
                    html.H3(label, className="export-title"),
                    html.P(description, className="export-description"),
                    dbc.Button(f"Download {label}", id=button_id, n_clicks=0, className="primary-button"),
                ]), className="export-card h-100"), md=4)
                for label, description, button_id in descriptions
            ], className="g-3 section-row"),
            panel("Included datasets", html.Ul([
                html.Li(f"{name.replace('_', ' ').title()}: {len(frame):,} filtered row(s)")
                for name, frame in export_tables.items()
            ], className="export-list"), "Exports follow the current date window and cross-filter selection"),
        ])

    if page == "dataset":
        return html.Div([
            _heading("Dataset management", "Upload a replacement dataset or reprocess the current data with full validation.",
                     "DATA SOURCE"),
            dbc.Row([
                dbc.Col(panel("Upload dataset", html.Div([
                    dcc.Upload(
                        id="upload-dataset",
                        children=html.Div(["Drop a file here or ", html.A("browse")]),
                        className="upload-zone",
                        multiple=False,
                    ),
                    html.Div("JSON: provide courses, learners, enrollments, and optional feedback arrays. CSV: upload enrollment rows with enrollment_id, learner_id, course_id, progress, and enrolled_on; references use the bundled dataset.",
                             className="upload-help"),
                    dbc.Button("Reprocess current dataset", id="refresh-button", n_clicks=0,
                               className="secondary-button"),
                    html.Div(id="upload-status", className="upload-status"),
                ]), "JSON accepts a full dataset; CSV replaces enrollments only"), lg=7),
                dbc.Col(panel("Current dataset", html.Div([
                    html.Div("Connected to the existing analyzer", className="dataset-connected"),
                    html.P("Every upload is checked for required fields, duplicates, references, dates, and valid ranges."),
                    html.P("Invalid rows are rejected by the analyzer and counted on the Data quality page."),
                    html.Div(id="dataset-summary", className="dataset-summary"),
                ]), "Processed in memory for this dashboard session"), lg=5),
            ], className="g-3 section-row"),
        ])

    return html.Div([
        _heading(PAGE_LABELS.get(page, "Overview"), "A live view of your learning analytics."),
        _kpis(courses, learners, enrollments, feedback),
    ])


def register_callbacks(app):
    @app.callback(
        Output("active-page", "data"),
        [Input(f"nav-{page}", "n_clicks") for page, _, _ in NAV_ITEMS],
        prevent_initial_call=True,
    )
    def navigate(*_clicks):
        triggered = ctx.triggered_id
        return triggered.removeprefix("nav-") if triggered else no_update

    @app.callback(
        [Output(f"nav-{page}", "className") for page, _, _ in NAV_ITEMS],
        Input("active-page", "data"),
    )
    def highlight_navigation(page):
        return [
            "nav-item nav-active" if page == nav_page else "nav-item"
            for nav_page, _, _ in NAV_ITEMS
        ]

    @app.callback(
        Output("current-page-title", "children"),
        Output("current-page-subtitle", "children"),
        Input("active-page", "data"),
    )
    def update_page_header(page):
        label = PAGE_LABELS.get(page, "Overview")
        return "Learning intelligence", f"{label} · interactive analytics"

    @app.callback(
        Output("app-shell", "className"),
        [Input("sidebar-toggle", "n_clicks"), Input("theme-toggle", "n_clicks")],
        State("app-shell", "className"),
        prevent_initial_call=True,
    )
    def change_shell(_sidebar_clicks, _theme_clicks, class_name):
        classes = set((class_name or "app-shell theme-dark").split())
        if ctx.triggered_id == "sidebar-toggle":
            if "sidebar-collapsed" in classes:
                classes.remove("sidebar-collapsed")
            else:
                classes.add("sidebar-collapsed")
        elif ctx.triggered_id == "theme-toggle":
            classes.discard("theme-dark")
            classes.discard("theme-light")
            classes.add("theme-light" if "theme-dark" in (class_name or "") else "theme-dark")
        return " ".join(classes)

    @app.callback(
        Output("category-filter", "options"),
        Output("course-compare-filter", "options"),
        Output("dataset-summary", "children"),
        Output("date-window", "start_date"),
        Output("date-window", "end_date"),
        Input("dataset-store", "data"),
    )
    def refresh_filter_options(payload):
        data = deserialize_dataset(payload)
        analysis = analyze_dataset(data)
        categories = sorted({row["category"] for row in analysis["data"]["courses"]})
        options = [{"label": value, "value": value} for value in categories]
        course_options = [
            {"label": row["course_name"], "value": row["course_id"]}
            for row in analysis["data"]["courses"]
        ]
        summary = html.Div([
            html.Span(f"{analysis['valid_counts']['courses']} courses"),
            html.Span(f"{analysis['valid_counts']['learners']} learners"),
            html.Span(f"{analysis['valid_counts']['enrollments']} enrollments"),
            html.Span(f"{analysis['valid_counts']['feedback']} feedback"),
        ], className="summary-pills")
        enrollment_dates = analysis["enrollment_df"]["enrolled_on"]
        if enrollment_dates.empty:
            start_date = end_date = None
        else:
            start_date = enrollment_dates.min().date().isoformat()
            end_date = enrollment_dates.max().date().isoformat()
        return options, course_options, summary, start_date, end_date

    @app.callback(
        Output("selection-summary", "children"),
        Input("selection-store", "data"),
        Input("dataset-store", "data"),
    )
    def render_selection_summary(selection, payload):
        selection = selection or {}
        if not selection:
            return html.Span("Tip: click a chart point or course table row to focus the dashboard.")
        data = deserialize_dataset(payload)
        courses = {row["course_id"]: row["course_name"] for row in data.get("courses", [])}
        selected = []
        if selection.get("course_id"):
            selected.append(f"Course: {courses.get(selection['course_id'], selection['course_id'])}")
        if selection.get("period"):
            selected.append(f"Period: {selection['period']}")
        return html.Div([
            html.Span("ACTIVE SELECTION", className="selection-label"),
            html.Span(" · ".join(selected), className="selection-value"),
        ])

    @app.callback(
        Output("selection-store", "data"),
        Input("overview-course-chart", "clickData"),
        Input("overview-trend-chart", "clickData"),
        Input("course-relationship-chart", "clickData"),
        Input("feedback-course-chart", "clickData"),
        Input("enrollment-trend-chart", "clickData"),
        Input("cohort-chart", "clickData"),
        Input("clear-selection", "n_clicks"),
        Input("reset-filters", "n_clicks"),
        State("selection-store", "data"),
        State("trend-granularity", "value"),
        prevent_initial_call=True,
    )
    def update_selection(
        overview_click, overview_trend_click, relationship_click, feedback_click, trend_click, cohort_click,
        _clear_clicks, _reset_clicks, selection, granularity,
    ):
        triggered = ctx.triggered_id
        if triggered in {"clear-selection", "reset-filters"}:
            return {}
        click_payload = {
            "overview-course-chart": overview_click,
            "overview-trend-chart": overview_trend_click,
            "course-relationship-chart": relationship_click,
            "feedback-course-chart": feedback_click,
            "enrollment-trend-chart": trend_click,
            "cohort-chart": cohort_click,
        }.get(triggered)
        if click_payload and click_payload.get("points"):
            point = click_payload["points"][0]
            custom = point.get("customdata") or []
            if triggered in {"overview-trend-chart", "enrollment-trend-chart", "cohort-chart"}:
                period = custom[0] if custom else point.get("x")
                return {"period": str(period), "granularity": granularity}
            course_id = custom[0] if custom else None
            return {"course_id": str(course_id)} if course_id is not None else (selection or {})
        return selection or {}

    @app.callback(
        Output("selection-store", "data", allow_duplicate=True),
        Input("course-table", "active_cell"),
        State("course-table", "data"),
        prevent_initial_call=True,
    )
    def select_course_table_row(active_cell, rows):
        if not active_cell or not rows:
            return no_update
        row = rows[active_cell["row"]]
        return {"course_id": str(row["course_id"])} if row.get("course_id") else {}

    @app.callback(
        Output("dataset-store", "data"),
        Output("upload-status", "children"),
        Output("data-status", "children"),
        Input("upload-dataset", "contents"),
        Input("refresh-button", "n_clicks"),
        State("upload-dataset", "filename"),
        State("dataset-store", "data"),
        prevent_initial_call=True,
    )
    def update_dataset(contents, _refresh_clicks, filename, current_payload):
        try:
            if ctx.triggered_id == "upload-dataset":
                current = deserialize_dataset(current_payload) if current_payload else None
                data = parse_upload(contents, filename or "", current)
                label = f"{filename} uploaded and processed"
            else:
                data = deserialize_dataset(current_payload)
                label = "Dataset reprocessed"
            analysis = analyze_dataset(data)
            data_status = html.Div([
                html.Span(className="status-dot"),
                html.Span(f"UPDATED {datetime.now().strftime('%H:%M:%S')}", className="live-label"),
            ], className="live-status")
            rejected = sum(analysis["rejected_counts"].values())
            status = dbc.Alert(
                f"{label}. {sum(analysis['valid_counts'].values())} valid records; {rejected} rejected.",
                color="success" if not rejected else "warning",
                className="upload-alert",
            )
            return serialize_dataset(data), status, data_status
        except (ValueError, OSError) as exc:
            return no_update, dbc.Alert(str(exc), color="danger", className="upload-alert"), no_update

    @app.callback(
        Output("search-filter", "value"),
        Output("category-filter", "value"),
        Output("min-enrollments-filter", "value"),
        Output("course-compare-filter", "value"),
        Output("date-window", "start_date"),
        Output("date-window", "end_date"),
        Output("trend-granularity", "value"),
        Output("trend-metric", "value"),
        Output("trend-chart-type", "value"),
        Output("relationship-x", "value"),
        Output("relationship-y", "value"),
        Output("risk-threshold", "value"),
        Input("reset-filters", "n_clicks"),
        prevent_initial_call=True,
    )
    def reset_filters(_clicks):
        return "", None, 0, [], None, None, "month", "enrollments", "line", "enrollments", "average_rating", 40

    @app.callback(
        Output("page-content", "children"),
        Input("active-page", "data"),
        Input("dataset-store", "data"),
        Input("search-filter", "value"),
        Input("category-filter", "value"),
        Input("min-enrollments-filter", "value"),
        Input("course-compare-filter", "value"),
        Input("app-shell", "className"),
        Input("date-window", "start_date"),
        Input("date-window", "end_date"),
        Input("selection-store", "data"),
        Input("trend-granularity", "value"),
        Input("trend-metric", "value"),
        Input("trend-chart-type", "value"),
        Input("relationship-x", "value"),
        Input("relationship-y", "value"),
        Input("risk-threshold", "value"),
    )
    def render_page(
        page, payload, search, category, minimum, compare, shell_class, start_date, end_date,
        selection, granularity, trend_metric, trend_chart_type, relationship_x, relationship_y,
        risk_threshold,
    ):
        data = deserialize_dataset(payload)
        result, courses, learners, enrollments, feedback, _ = _filtered(
            data, category, minimum, search, compare, start_date, end_date, selection, granularity,
        )
        dark = "theme-light" not in (shell_class or "")
        rendered = _page_content(
            page or "overview", result, courses, learners, enrollments, feedback,
            dark, compare or [], trend_metric, trend_chart_type,
            relationship_x, relationship_y, 40 if risk_threshold is None else risk_threshold,
        )
        _apply_theme(rendered, dark)
        return rendered

    @app.callback(
        Output("learner-detail", "children"),
        Input("learner-table", "active_cell"),
        State("learner-table", "data"),
        Input("dataset-store", "data"),
        Input("search-filter", "value"),
        Input("category-filter", "value"),
        Input("min-enrollments-filter", "value"),
        Input("date-window", "start_date"),
        Input("date-window", "end_date"),
        Input("selection-store", "data"),
        Input("trend-granularity", "value"),
        prevent_initial_call=True,
    )
    def learner_drilldown(
        active_cell, rows, payload, search, category, minimum, start_date, end_date,
        selection, granularity,
    ):
        if not active_cell or not rows:
            return "Select a learner row to inspect their enrollments."
        learner_id = rows[active_cell["row"]]["learner_id"]
        analysis, _, _, details, _, _ = _filtered(
            deserialize_dataset(payload), category, minimum, search, [],
            start_date, end_date, selection, granularity,
        )
        details = details[details["learner_id"] == learner_id].merge(
            analysis["course_summary"][["course_id", "course_name"]], on="course_id", how="left"
        )
        if details.empty:
            return "This learner has no valid enrollments."
        details["completed"] = details["completed"].map({True: "Completed", False: "In progress"})
        return html.Div([
            html.Div(rows[active_cell["row"]]["name"], className="detail-name"),
            html.Div(f"{len(details)} active course(s)", className="detail-subtitle"),
            data_table(details[["course_name", "progress", "completed", "enrolled_on"]], page_size=6),
        ])

    @app.callback(
        Output("export-download", "data"),
        Input("export-csv", "n_clicks"),
        Input("export-xlsx", "n_clicks"),
        Input("export-pdf", "n_clicks"),
        State("dataset-store", "data"),
        State("search-filter", "value"),
        State("category-filter", "value"),
        State("min-enrollments-filter", "value"),
        State("course-compare-filter", "value"),
        State("date-window", "start_date"),
        State("date-window", "end_date"),
        State("selection-store", "data"),
        State("trend-granularity", "value"),
        prevent_initial_call=True,
    )
    def download_report(
        _csv_clicks, _xlsx_clicks, _pdf_clicks, payload, search, category, minimum, compare,
        start_date, end_date, selection, granularity,
    ):
        format_name = {"export-csv": "csv", "export-xlsx": "xlsx", "export-pdf": "pdf"}.get(ctx.triggered_id)
        if not format_name:
            return no_update
        dataset = deserialize_dataset(payload)
        result, courses, learners, enrollments, feedback, _ = _filtered(
            dataset, category, minimum, search, compare, start_date, end_date, selection, granularity,
        )
        tables = {
            "course_summary": courses,
            "learner_summary": learners,
            "enrollments": enrollments,
            "feedback": feedback,
            "period_trend": result["monthly_trend"],
            "cohort_summary": result["cohort_summary"],
            "category_benchmarks": result["category_benchmarks"],
            "correlations": result["relationship_correlations"],
        }
        if format_name == "csv":
            contents = create_export("csv", {"course_summary": courses})
            filename = "online_learning_course_summary.csv"
            mime = "text/csv"
        elif format_name == "xlsx":
            contents = create_export("xlsx", tables)
            filename = "online_learning_report.xlsx"
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            contents = create_export("pdf", tables)
            filename = "online_learning_report.pdf"
            mime = "application/pdf"
        return dcc.send_bytes(contents, filename, type=mime)
