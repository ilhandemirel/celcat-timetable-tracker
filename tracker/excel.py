"""Excel export: latest changes, a weekly overview and every single session."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import Config
from .diff import Change
from .report import LABEL, describe_change
from .schedule import Session, hm

FONT = Font(name="Arial", size=10)
HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
ROW_BORDER = Border(bottom=Side(style="thin", color="D0D5DD"))


def tint(hex_color: str, amount: float = 0.82) -> str:
    """Mix a course colour with white, for readable row backgrounds."""
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(c + (255 - c) * amount):02X}" for c in rgb)


def _sheet(wb: Workbook, title: str, columns: list[str], widths: list[int], first: bool = False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(columns)
    for i, cell in enumerate(ws[1], 1):
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
    ws.freeze_panes = "A2"
    return ws


def _style_row(ws, fill: str | None = None, wrap_cols: tuple[int, ...] = ()) -> None:
    for cell in ws[ws.max_row]:
        cell.font, cell.border = FONT, ROW_BORDER
        if fill:
            cell.fill = PatternFill("solid", fgColor=fill)
        cell.alignment = Alignment(vertical="top", wrap_text=cell.column in wrap_cols)


def write_workbook(path: Path, sessions: list[Session], changes: list[Change], headline: str,
                   conflicts: list[tuple[Session, Session]], cfg: Config, now: dt.datetime) -> None:
    wb = Workbook()
    fills = {k: tint(c.color) for k, c in cfg.courses.items()}

    ws = _sheet(wb, "Changes", ["Checked", "Status"], [20, 120], first=True)
    ws.append([now.strftime("%Y-%m-%d %H:%M"), headline])
    for c in changes:
        ws.append(["", f"{LABEL[c.kind]}: {describe_change(c)}"])
    for a, b in conflicts:
        ws.append(["", f"CLASH: {a.date} {a.course_name} {a.type} {hm(a.start)}–{hm(a.end)} ⟷ {b.course_name} {b.type} {hm(b.start)}–{hm(b.end)}"])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font, cell.alignment = FONT, Alignment(wrap_text=True, vertical="top")

    ws = _sheet(wb, "Weekly view", ["Course", "Type", "Group", "Day", "Start", "End", "Room", "Staff", "Note", "Dates"],
                [30, 12, 30, 11, 8, 8, 24, 24, 24, 60])
    series: dict[str, list[Session]] = defaultdict(list)
    for s in sessions:
        series[s.event_id].append(s)
    for items in sorted(series.values(), key=lambda xs: (xs[0].day.weekday(), xs[0].start)):
        s = items[0]
        ws.append([s.course_name, s.type, s.groups, s.day.strftime("%A"), hm(s.start), hm(s.end), s.room, s.staff, s.note,
                   ", ".join(x.day.strftime("%d.%m") for x in items)])
        _style_row(ws, fills[s.course], wrap_cols=(10,))
    ws.auto_filter.ref = ws.dimensions

    ws = _sheet(wb, "All sessions", ["Date", "Day", "Start", "End", "Course", "Type", "Group", "Room", "Staff", "Note"],
                [12, 11, 8, 8, 30, 12, 30, 24, 24, 24])
    for s in sessions:
        ws.append([s.day, s.day.strftime("%A"), hm(s.start), hm(s.end), s.course_name, s.type, s.groups, s.room, s.staff, s.note])
        _style_row(ws, fills[s.course])
        ws.cell(ws.max_row, 1).number_format = "YYYY-MM-DD"
    ws.auto_filter.ref = ws.dimensions

    wb.save(path)
