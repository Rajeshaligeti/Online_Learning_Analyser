"""Dash layout and reusable dashboard components."""
from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dash_table, dcc, html

NAV_ITEMS = [
    ("overview", "Overview", "⌂"),
    ("courses", "Course analytics", "◫"),
    ("learners", "Learner analytics", "♙"),
    ("feedback", "Feedback analytics", "☆"),
    ("trends", "Enrollment trends", "↗"),
    ("quality", "Data quality", "✓"),
    ("reports", "Reports & exports", "⇩"),
    ("dataset", "Dataset management", "▤"),
]


def metric_card(label: str, value: str, detail: str, icon: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody([
            html.Div([html.Span(icon, className="metric-icon"), html.Span(label, className="metric-label")],
                     className="d-flex align-items-center gap-2"),
            html.Div(value, className="metric-value"),
            html.Div(detail, className="metric-detail"),
        ]),
        className="metric-card h-100",
    )


def panel(title: str, child, subtitle: str | None = None, class_name: str = "") -> dbc.Card:
    header = [html.Div(title, className="panel-title")]
    if subtitle:
        header.append(html.Div(subtitle, className="panel-subtitle"))
    return dbc.Card([
        dbc.CardHeader(header),
        dbc.CardBody(child),
    ], className=f"panel-card {class_name}")


def data_table(data, columns=None, table_id=None, page_size=10, row_selectable=None):
    if columns is None:
        columns = [{"name": str(column).replace("_", " ").title(), "id": column} for column in data.columns]
    table_options = {
        "data": data.to_dict("records"),
        "columns": columns,
        "page_size": page_size,
        "sort_action": "native",
        "filter_action": "native",
        "row_selectable": row_selectable,
        "style_as_list_view": True,
        "style_table": {"overflowX": "auto"},
        "style_header": {"fontWeight": 700, "fontSize": "0.72rem", "textTransform": "uppercase"},
        "style_cell": {"padding": "11px 12px", "fontFamily": "inherit", "fontSize": "0.86rem",
                    "textAlign": "left", "minWidth": "90px", "maxWidth": "280px",
                    "whiteSpace": "normal", "height": "auto"},
        "style_data_conditional": [
            {"if": {"row_index": "odd"}, "backgroundColor": "rgba(120, 140, 180, 0.045)"},
        ],
    }
    if table_id is not None:
        table_options["id"] = table_id
    return dash_table.DataTable(**table_options)


def build_layout():
    nav = [
        dbc.Button(
            [html.Span(icon, className="nav-icon"), html.Span(label, className="nav-label")],
            id=f"nav-{page}", n_clicks=0, className="nav-item",
        )
        for page, label, icon in NAV_ITEMS
    ]
    return html.Div([
        dcc.Location(id="url"),
        dcc.Store(id="dataset-store", storage_type="memory"),
        dcc.Store(id="active-page", data="overview"),
        dcc.Store(id="selection-store", data={}),
        dcc.Download(id="export-download"),
        html.Div(id="app-shell", className="app-shell theme-dark", children=[
            html.Aside([
                html.Div([html.Div("O", className="brand-mark"), html.Div([
                    html.Div("Orbit", className="brand-name"),
                    html.Div("LEARNING INTELLIGENCE", className="brand-caption"),
                ], className="brand-copy")], className="brand-lockup"),
                html.Div("WORKSPACE", className="nav-section-label"),
                html.Nav(nav, className="main-nav"),
                html.Div(className="sidebar-spacer"),
                html.Div([
                    html.Div("Data is local and private", className="privacy-title"),
                    html.Div("Reports are generated in this session.", className="privacy-copy"),
                ], className="privacy-note"),
                html.Div("ONLINE LEARNING ANALYZER · 1.0", className="sidebar-footer"),
            ], id="sidebar", className="sidebar"),
            html.Div(className="main-column", children=[
                html.Header([
                    dbc.Button("☰", id="sidebar-toggle", n_clicks=0, className="icon-button sidebar-trigger"),
                    html.Div([
                        html.Div("Learning intelligence", id="current-page-title", className="topbar-title"),
                        html.Div("Performance overview", id="current-page-subtitle", className="topbar-subtitle"),
                    ], className="topbar-heading"),
                    html.Div(className="topbar-spacer"),
                    html.Div([
                        html.Span(className="status-dot"),
                        html.Span("LIVE DATA", className="live-label"),
                    ], id="data-status", className="live-status"),
                    dbc.Button("◐", id="theme-toggle", n_clicks=0, className="icon-button theme-trigger",
                               title="Toggle light and dark theme"),
                    html.Div("OL", className="avatar"),
                ], className="topbar"),
                html.Div([
                    html.Div([
                        dcc.Input(id="search-filter", type="search", placeholder="Search courses or learners…",
                                  className="filter-search", debounce=False),
                        dcc.Dropdown(id="category-filter", options=[], value=None, placeholder="All categories",
                                     clearable=True, className="filter-dropdown"),
                        dcc.Dropdown(id="course-compare-filter", options=[], value=[], multi=True,
                                     placeholder="Compare courses…", className="filter-dropdown compare-filter"),
                        dcc.Input(id="min-enrollments-filter", type="number", min=0, step=1, value=0,
                                  placeholder="Min. enrollments", className="filter-number"),
                        dbc.Button("Reset all", id="reset-filters", n_clicks=0, className="text-button"),
                        dbc.Button("Clear chart selection", id="clear-selection", n_clicks=0,
                                   className="text-button"),
                    ], className="filter-controls"),
                    html.Div([
                        html.Div([
                            html.Span("DATE WINDOW", className="control-label"),
                            dcc.DatePickerRange(
                                id="date-window", start_date=None, end_date=None,
                                display_format="MMM D, YYYY", number_of_months_shown=1,
                                className="date-window",
                            ),
                        ], className="control-group date-control"),
                        html.Div([
                            html.Span("TREND", className="control-label"),
                            dcc.Dropdown(
                                id="trend-granularity",
                                options=[{"label": label, "value": value} for value, label in
                                         [("month", "Monthly"), ("quarter", "Quarterly"), ("year", "Yearly")]],
                                value="month", clearable=False, className="filter-dropdown compact-dropdown",
                            ),
                            dcc.Dropdown(
                                id="trend-metric",
                                options=[
                                    {"label": "Enrollments", "value": "enrollments"},
                                    {"label": "Completions", "value": "completed_enrollments"},
                                    {"label": "Completion rate", "value": "completion_rate_pct"},
                                    {"label": "Average progress", "value": "average_progress_pct"},
                                ],
                                value="enrollments", clearable=False, className="filter-dropdown compact-dropdown",
                            ),
                            dcc.Dropdown(
                                id="trend-chart-type",
                                options=[{"label": label, "value": value} for value, label in
                                         [("line", "Line"), ("bar", "Bar"), ("area", "Area")]],
                                value="line", clearable=False, className="filter-dropdown compact-dropdown",
                            ),
                        ], className="control-group trend-control"),
                        html.Div([
                            html.Span("COURSE RELATIONSHIP", className="control-label"),
                            dcc.Dropdown(
                                id="relationship-x",
                                options=[
                                    {"label": "Enrollments", "value": "enrollments"},
                                    {"label": "Completion rate", "value": "completion_rate_pct"},
                                    {"label": "Avg. progress", "value": "average_progress_pct"},
                                    {"label": "Avg. rating", "value": "average_rating"},
                                ],
                                value="enrollments", clearable=False, className="filter-dropdown compact-dropdown",
                            ),
                            dcc.Dropdown(
                                id="relationship-y",
                                options=[
                                    {"label": "Completion rate", "value": "completion_rate_pct"},
                                    {"label": "Enrollments", "value": "enrollments"},
                                    {"label": "Avg. progress", "value": "average_progress_pct"},
                                    {"label": "Avg. rating", "value": "average_rating"},
                                ],
                                value="average_rating", clearable=False, className="filter-dropdown compact-dropdown",
                            ),
                        ], className="control-group relationship-control"),
                        html.Div([
                            html.Span("RISK THRESHOLD", className="control-label"),
                            dcc.Slider(
                                id="risk-threshold", min=0, max=100, step=5, value=40,
                                marks={0: "0", 40: "40", 70: "70", 100: "100"},
                                tooltip={"always_visible": True, "placement": "bottom"},
                                className="threshold-slider",
                            ),
                        ], className="control-group risk-control"),
                    ], className="analytics-control-row"),
                    html.Div(id="selection-summary", className="selection-summary"),
                ], className="filter-bar"),
                dcc.Loading(
                    html.Main(id="page-content", className="page-content"),
                    type="circle", color="#6e8cff", delay_show=180,
                ),
                html.Footer([
                    html.Span("ORBIT ANALYTICS"),
                    html.Span("Built for clearer learning decisions"),
                ], className="app-footer"),
            ]),
        ]),
    ])
