"""CSV, Excel, and PDF exports for filtered dashboard data."""
from __future__ import annotations

import io
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def create_export(format_name: str, tables: dict[str, pd.DataFrame], title: str = "Online Learning Analyzer") -> bytes:
    """Create an in-memory CSV, XLSX, or PDF export from provided dataframes."""
    normalized = format_name.casefold()
    if normalized == "csv":
        if not tables:
            return b""
        first = next(iter(tables.values()))
        return first.to_csv(index=False).encode("utf-8-sig")
    if normalized in {"xlsx", "excel"}:
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            for name, frame in tables.items():
                frame.to_excel(writer, sheet_name=name[:31], index=False)
        return output.getvalue()
    if normalized != "pdf":
        raise ValueError(f"Unsupported export format: {format_name}")

    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(letter), title=title)
    styles = getSampleStyleSheet()
    story: list[Any] = [Paragraph(title, styles["Title"]), Spacer(1, 16)]
    for name, frame in tables.items():
        story.append(Paragraph(name.replace("_", " ").title(), styles["Heading2"]))
        if frame.empty:
            story.append(Paragraph("No rows match the current filters.", styles["BodyText"]))
        else:
            values = [list(map(str, frame.columns))]
            values.extend(frame.fillna("").astype(str).values.tolist())
            table = Table(values, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#22304a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d9e1ef")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5fa")]),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story.append(table)
        story.append(Spacer(1, 12))
    document.build(story)
    return output.getvalue()
