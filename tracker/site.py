"""Static web page: a week-by-week view of the personal timetable."""

from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path

from .config import Config
from .diff import Change
from .report import LABEL, describe_change
from .schedule import Session, short_date

TEMPLATE = Path(__file__).with_name("templates") / "page.html"


def _mix(hex_color: str, amount: float) -> str:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(c + (255 - c) * amount):02x}" for c in rgb)


def _status(changes: list[Change], conflicts, cfg: Config, today: dt.date) -> str:
    esc = html.escape
    rows = []
    if conflicts:
        items = "; ".join(f"{short_date(a.day)} {a.course_name} ⟷ {b.course_name}" for a, b in conflicts)
        rows.append(f'<div class="warn"><b>Clash:</b> {esc(items)}</div>')
    else:
        rows.append(f'<div class="good"><b>{len(cfg.courses)} courses, no clashes from {short_date(today)} on.</b></div>')
    if changes:
        items = "<br>".join(esc(f"{LABEL[c.kind]}: {describe_change(c)}") for c in changes)
        rows.append(f'<div class="info"><b>Latest changes:</b><br>{items}</div>')
    for rule in cfg.skip:
        if rule.date >= today.isoformat():
            rows.append(f'<div>{esc(rule.date)}: one session left out on purpose – {esc(rule.reason)}</div>')
    return "\n".join(rows)


def render_page(sessions: list[Session], changes: list[Change], conflicts, cfg: Config, today: dt.date, now: dt.datetime) -> str:
    data = [{k: getattr(s, k) for k in ("date", "start", "end", "course", "course_name", "type", "groups", "room")} for s in sessions]
    light = ";".join(f"--c-{k}:{c.color}" for k, c in cfg.courses.items())
    dark = ";".join(f"--c-{k}:{_mix(c.color, 0.35)}" for k, c in cfg.courses.items())
    meta = {"weekZero": cfg.week_zero_monday.isoformat()}
    page = TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "__TITLE__": html.escape(cfg.calendar_name),
        "__LIGHT_VARS__": light,
        "__DARK_VARS__": dark,
        "__CHECKED__": now.strftime("%d %b %Y"),
        "__STATUS__": _status(changes, conflicts, cfg, today),
        # JSON inside <script>: escape "</" so a value can never close the tag
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
        "__META__": json.dumps(meta),
    }
    for key, value in replacements.items():
        page = page.replace(key, value)
    return page
