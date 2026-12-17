"""Sanity checks on the personal timetable: clashes and tight room changes."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from itertools import combinations

from .schedule import Session


def _upcoming_by_day(sessions: list[Session], today: dt.date) -> dict[str, list[Session]]:
    days: dict[str, list[Session]] = defaultdict(list)
    for s in sessions:
        if s.date >= today.isoformat():
            days[s.date].append(s)
    return days


def conflicts(sessions: list[Session], today: dt.date) -> list[tuple[Session, Session]]:
    """Pairs of overlapping sessions. Two sessions of the same course and class type
    (e.g. two lab groups you may choose between) are alternatives, not a clash."""
    out = []
    for day in _upcoming_by_day(sessions, today).values():
        for a, b in combinations(sorted(day), 2):
            overlap = a.start < b.end and b.start < a.end
            if overlap and (a.course, a.type) != (b.course, b.type):
                out.append((a, b))
    return out


def tight_transfers(sessions: list[Session], today: dt.date, minutes: int = 15) -> list[tuple[Session, Session]]:
    """Back-to-back sessions in different buildings with less than `minutes` to get there."""
    out = []
    for day in _upcoming_by_day(sessions, today).values():
        day.sort()
        for a in day:
            for b in day:
                if a is not b and 0 <= b.start - a.end < minutes and a.building != b.building:
                    out.append((a, b))
    return out
