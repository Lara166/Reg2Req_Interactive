"""Excel export in TUM Requirement List format.

Generates an Excel file that visually matches the standard requirement list
table from TUM MPD Lecture 03, Section 2.6.7.
"""
import logging
from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.models import Requirement, ExtractionResult

logger = logging.getLogger(__name__)

# Column definitions matching TUM Requirement List format
COLUMNS = [
    ("ID", 8),
    ("Type", 6),
    ("Description or related QoI", 45),
    ("Main Characteristic", 18),
    ("Variable / symbol", 14),
    ("min", 10),
    ("exact /nominal", 12),
    ("max", 10),
    ("Unit", 8),
    ("What may happen when violated?", 30),
    ("Source (Origin)", 22),
    ("Priority", 8),
    ("Status", 7),
    ("Deadline", 12),
]

# Type colors matching TUM slides
TYPE_COLORS = {
    "R": "4472C4",     # Blue — Requirement
    "BC": "FFC000",    # Yellow — Boundary Condition
    "O": "70AD47",     # Green — Objective
    "DS": "ED7D31",    # Orange — Design Specification
}

HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10, name="Arial")
CELL_FONT = Font(size=9, name="Arial")
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def export_requirements_excel(
    results: list[ExtractionResult],
    output_path: str | Path,
    product_name: str = "",
) -> Path:
    """Export extraction results to Excel in TUM Requirement List format.

    Creates one sheet per regulation + a summary sheet.
    """
    output_path = Path(output_path)
    wb = Workbook()

    # Remove default sheet
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]

    # Collect all requirements across results
    all_reqs: list[Requirement] = []

    for result in results:
        if not result.requirements:
            continue

        # Create sheet per regulation
        sheet_name = result.regulation[:28]  # Excel max 31 chars
        ws = wb.create_sheet(title=sheet_name)
        _write_regulation_sheet(ws, result, product_name)
        all_reqs.extend(result.requirements)

    # Create summary sheet (all requirements)
    if all_reqs:
        ws_all = wb.create_sheet(title="All Requirements", index=0)
        _write_summary_sheet(ws_all, all_reqs, results, product_name)

    # Create metadata sheet
    ws_meta = wb.create_sheet(title="Metadata")
    _write_metadata_sheet(ws_meta, results, product_name)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    logger.info("Exported %d requirements to %s", len(all_reqs), output_path)
    return output_path


def _write_regulation_sheet(ws, result: ExtractionResult, product_name: str):
    """Write requirements for one regulation."""
    # Title row
    ws.merge_cells("A1:N1")
    ws["A1"] = f"Requirement List — {result.regulation} | Product: {product_name} | Approach: {result.approach}"
    ws["A1"].font = Font(bold=True, size=12, name="Arial")
    ws["A1"].alignment = Alignment(horizontal="left")

    # Header row
    _write_header(ws, row=3)

    # Data rows
    for i, req in enumerate(result.requirements, start=4):
        _write_requirement_row(ws, row=i, req=req)

    # Auto-fit column widths
    _set_column_widths(ws)


def _write_summary_sheet(ws, all_reqs: list[Requirement], results: list[ExtractionResult],
                         product_name: str):
    """Write all requirements across regulations."""
    ws.merge_cells("A1:N1")
    ws["A1"] = f"Complete Requirement List | Product: {product_name} | {len(all_reqs)} Requirements"
    ws["A1"].font = Font(bold=True, size=12, name="Arial")

    _write_header(ws, row=3)

    for i, req in enumerate(all_reqs, start=4):
        _write_requirement_row(ws, row=i, req=req)

    _set_column_widths(ws)


def _write_metadata_sheet(ws, results: list[ExtractionResult], product_name: str):
    """Write extraction metadata."""
    ws["A1"] = "Extraction Metadata"
    ws["A1"].font = Font(bold=True, size=12, name="Arial")

    headers = ["Regulation", "Approach", "Model", "Requirements", "Duration (s)",
               "Tokens", "Cost ($)", "Error"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col, value=h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = THIN_BORDER

    for i, r in enumerate(results, start=4):
        ws.cell(row=i, column=1, value=r.regulation)
        ws.cell(row=i, column=2, value=r.approach)
        ws.cell(row=i, column=3, value=r.model)
        ws.cell(row=i, column=4, value=len(r.requirements))
        ws.cell(row=i, column=5, value=round(r.duration_seconds, 1))
        ws.cell(row=i, column=6, value=r.token_count)
        ws.cell(row=i, column=7, value=round(r.cost_estimate, 4) if r.cost_estimate else None)
        ws.cell(row=i, column=8, value=r.error)


def _write_header(ws, row: int):
    """Write the column header row."""
    for col, (name, _) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=row, column=col, value=name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center", wrap_text=True)


def _write_requirement_row(ws, row: int, req: Requirement):
    """Write a single requirement row."""
    values = [
        req.id,
        req.type.value if hasattr(req.type, "value") else req.type,
        req.description,
        req.main_characteristic.value if hasattr(req.main_characteristic, "value") else req.main_characteristic,
        req.variable,
        req.min_value,
        req.nominal_value,
        req.max_value,
        req.unit,
        req.violation_consequence,
        req.source,
        req.priority.value if hasattr(req.priority, "value") else req.priority,
        req.status.value if hasattr(req.status, "value") else req.status,
        req.deadline,
    ]

    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.font = CELL_FONT
        cell.border = THIN_BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Color the Type cell
    type_val = req.type.value if hasattr(req.type, "value") else str(req.type)
    if type_val in TYPE_COLORS:
        ws.cell(row=row, column=2).fill = PatternFill(
            start_color=TYPE_COLORS[type_val],
            end_color=TYPE_COLORS[type_val],
            fill_type="solid",
        )
        ws.cell(row=row, column=2).font = Font(
            bold=True, size=9, name="Arial",
            color="FFFFFF" if type_val != "BC" else "000000",
        )


def _set_column_widths(ws):
    """Set column widths from COLUMNS definition."""
    for col, (_, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
