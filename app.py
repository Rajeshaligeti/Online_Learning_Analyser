"""Launch the Online Learning Analyzer Dash application with ``python app.py``."""
from dash import Dash
import dash_bootstrap_components as dbc

from dashboard.callbacks import register_callbacks
from dashboard.layout import build_layout

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    suppress_callback_exceptions=True,
    title="Orbit | Learning Intelligence",
    update_title="Updating analytics…",
)
app.layout = build_layout()
register_callbacks(app)
server = app.server


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=8050)
