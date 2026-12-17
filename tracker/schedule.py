"""Expand weekly Celcat events into dated sessions.

Celcat stores a recurring class once, with a list of week flags:
`weeks[i]` is true when the class takes place in week i, and week 0 starts on
a fixed Monday. One event with 15 flags set becomes 15 sessions here.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import asdict, dataclass

from .config import Config

# Notes like "odd weeks" or "start from 12.10" only repeat what the week flags already say.
NOISE = re.compile(r"(start from|weeks?\b|odd|even|make-up)", re.I)
BUILDING_ROOM = re.compile(r"BUILDING (.+?) ROOM (.+)", re.I)
NO_ROOM = "Room TBA"


@dataclass(frozen=True, order=True)
class Session:
    date: str            # ISO date; the first fields define the sort order
    start: int           # minutes after midnight, local time
    end: int
    event_id: str
    course: str
    course_name: str
    type: str
    groups: str
    room: str
    staff: str = ""
    note: str = ""
    all_groups: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def day(self) -> dt.date:
        return dt.date.fromisoformat(self.date)

    @property
    def building(self) -> str:
        return self.room.split(" · ")[0]


def pretty_room(raw: str) -> str:
    """'BUILDING B18 ROOM lab.M / BUILDING B9 ROOM 415' -> 'B18 · lab.M / B9 · 415'."""
    raw = (raw or "").strip()
    if not raw:
        return NO_ROOM
    parts = []
    for part in raw.split(" / "):
        m = BUILDING_ROOM.match(part.strip())
        parts.append(f"{m.group(1)} · {m.group(2)}" if m else part.strip())
    return " / ".join(parts)


def clean_note(note: str) -> str:
    note = (note or "").strip()
    return "" if NOISE.search(note) else note


def expand(events: list[dict], cfg: Config) -> list[Session]:
    skipped = cfg.skipped
    sessions = []
    for e in events:
        if e.get("suspended"):
            continue
        for week, flag in enumerate(e["weeks"]):
            if flag != "1":
                continue
            day = cfg.week_zero_monday + dt.timedelta(days=7 * week + e["weekday"] - 1)
            if day < cfg.semester_start or (e["event_id"], day.isoformat()) in skipped:
                continue
            sessions.append(Session(
                date=day.isoformat(),
                start=e["start"],
                end=e["start"] + e["duration"],
                event_id=e["event_id"],
                course=e["course"],
                course_name=cfg.courses[e["course"]].name,
                type=e["type"],
                groups=e["groups"],
                room=pretty_room(e["room"]),
                staff=e.get("staff", ""),
                note=clean_note(e.get("note", "")),
                all_groups=e.get("all_groups", ""),
            ))
    return sorted(sessions)


def hm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def short_date(day: dt.date) -> str:
    return day.strftime("%a %d %b").replace(" 0", " ")
