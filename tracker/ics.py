"""Write an iCalendar (RFC 5545) feed that phones can subscribe to.

Details that matter for a feed that is re-downloaded every day:

* Stable UIDs (`<event id>-<date>`): calendar apps update an existing entry
  in place instead of showing duplicates when the time or room changes.
* Times in UTC (`...Z`): no VTIMEZONE block to maintain, and daylight-saving
  switches are handled once, here, with the IANA time zone database.
* Escaping of `\\ ; ,` and newlines, and line folding at 75 octets without
  ever splitting a multi-byte UTF-8 character (Polish and Turkish letters).
* CRLF line endings, as the standard requires.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from .config import Config
from .schedule import Session

PRODID = "-//celcat-timetable-tracker//EN"
UID_DOMAIN = "celcat-timetable-tracker"


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str, limit: int = 75) -> str:
    """Split a content line into physical lines of at most `limit` octets (RFC 5545 §3.1)."""
    data = line.encode("utf-8")
    parts, width = [], limit
    while len(data) > width:
        cut = width
        while (data[cut] & 0xC0) == 0x80:      # inside a UTF-8 sequence: step back to its first byte
            cut -= 1
        parts.append(data[:cut])
        data = data[cut:]
        width = limit - 1                      # continuation lines start with one space
    parts.append(data)
    return "\r\n ".join(p.decode("utf-8") for p in parts)


def utc_stamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def local_to_utc(day: dt.date, minutes: int, tz: ZoneInfo) -> str:
    local = dt.datetime.combine(day, dt.time(), tzinfo=tz) + dt.timedelta(minutes=minutes)
    return utc_stamp(local)


def event_lines(uid: str, start: str, end: str, summary: str, stamp: str, location: str = "", description: str = "") -> list[str]:
    lines = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART:{start}", f"DTEND:{end}", "SUMMARY:" + escape(summary)]
    if location:
        lines.append("LOCATION:" + escape(location))
    if description:
        lines.append("DESCRIPTION:" + escape(description))
    lines.append("END:VEVENT")
    return lines


def session_summary(s: Session) -> str:
    who = "everyone" if s.groups == "everyone" else f"Group: {s.groups}"
    note = f" – {s.note}" if s.note and s.type != "Lecture" else ""
    return f"{s.course_name} {s.type} – {who}{note}"


def build_calendar(sessions: list[Session], cfg: Config, now: dt.datetime, extra_events: list[list[str]] = ()) -> str:
    tz = ZoneInfo(cfg.timezone)
    stamp = utc_stamp(now)
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(cfg.calendar_name)}", f"X-WR-TIMEZONE:{cfg.timezone}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H",   # ask clients to re-check hourly
    ]
    for s in sessions:
        description = "\n".join(filter(None, [
            f"Your group: {s.groups}",
            f"Groups in Celcat: {s.all_groups}" if s.all_groups else "",
            f"Staff: {s.staff}" if s.staff else "",
            f"Note: {s.note}" if s.note else "",
        ]))
        lines += event_lines(
            uid=f"{s.event_id}-{s.date}@{UID_DOMAIN}",
            start=local_to_utc(s.day, s.start, tz),
            end=local_to_utc(s.day, s.end, tz),
            summary=session_summary(s),
            stamp=stamp,
            location=s.room,
            description=description,
        )
    for extra in extra_events:
        lines += extra
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def test_event(local_start: dt.datetime, cfg: Config, now: dt.datetime) -> list[str]:
    """A 30-minute placeholder used to check that subscribed phones really refresh.
    It disappears again on the next normal run."""
    tz = ZoneInfo(cfg.timezone)
    start = local_start.replace(tzinfo=tz)
    return event_lines(
        uid=f"refresh-test-{start:%Y%m%dT%H%M}@{UID_DOMAIN}",
        start=utc_stamp(start), end=utc_stamp(start + dt.timedelta(minutes=30)),
        summary="✅ Calendar refresh test – removed automatically on the next run",
        stamp=utc_stamp(now),
    )


def without_timestamps(text: str) -> str:
    """Feed content with DTSTAMP lines removed, to compare two feeds by meaning."""
    return "\n".join(line for line in text.replace("\r\n", "\n").split("\n") if not line.startswith("DTSTAMP:"))
