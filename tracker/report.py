"""Plain-text summary used for the e-mail body and the logs."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict

from .diff import CANCELLED, CHANGED, NEW, Change
from .schedule import Session, hm, short_date

LABEL = {CHANGED: "CHANGED", CANCELLED: "CANCELLED", NEW: "NEW"}


def when(change: Change) -> str:
    s = change.session
    days = [dt.date.fromisoformat(d) for d in change.dates]
    if len(days) == 1:
        return f"{short_date(days[0])} {hm(s.start)}–{hm(s.end)}"
    listed = ", ".join(d.strftime("%d %b").lstrip("0") for d in days)
    return f"{days[0].strftime('%a')} {hm(s.start)}–{hm(s.end)}, {len(days)} dates: {listed}"


def describe_change(change: Change) -> str:
    s = change.session
    group = "" if s.groups == "everyone" else f" ({s.groups})"
    text = f"{s.course_name} {s.type}{group} | {when(change)} | {s.room}"
    return text + (f"  [{change.detail}]" if change.detail else "")


def render(changes: list[Change], conflicts: list[tuple[Session, Session]],
           transfers: list[tuple[Session, Session]], first_run: bool, transfer_minutes: int = 15) -> str:
    lines = []
    if first_run:
        lines.append("First run: nothing to compare with yet, the current timetable was saved as the baseline.")
    elif changes:
        lines.append(f"{len(changes)} change(s) in your timetable:")
        lines += [f"- {LABEL[c.kind]}: {describe_change(c)}" for c in changes]
    else:
        lines.append("No changes in your timetable.")

    if conflicts:
        lines += ["", "CLASHES:"]
        for a, b in conflicts:
            lines.append(f"- {short_date(a.day)}: {hm(a.start)}–{hm(a.end)} {a.course_name} {a.type} "
                         f"overlaps {hm(b.start)}–{hm(b.end)} {b.course_name} {b.type}")

    if transfers and (changes or first_run):
        lines += ["", f"Less than {transfer_minutes} minutes to change buildings:"]
        weekly: dict[tuple, list[dt.date]] = defaultdict(list)
        for a, b in transfers:          # the same tight change every week is one line, not fifteen
            weekly[(a.day.weekday(), a.course_name, a.end, b.course_name, b.start, b.room)].append(a.day)
        for (_, first, ends, second, starts, room), days in weekly.items():
            when = short_date(days[0]) if len(days) == 1 else f"{days[0].strftime('%A')}s from {days[0].strftime('%d %b').lstrip('0')} ({len(days)} dates)"
            lines.append(f"- {when}: {first} ends {hm(ends)} → {second} starts {hm(starts)} in {room}")
    return "\n".join(lines)
