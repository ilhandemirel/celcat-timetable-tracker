"""Loading and validating the TOML configuration file."""

from __future__ import annotations

import datetime as dt
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    """Raised when the configuration file is missing a value or has a wrong one."""


@dataclass(frozen=True)
class Course:
    key: str                         # short code used everywhere, e.g. "IoT"
    module_id: str                   # Celcat module (subject) id
    name: str                        # human-readable name
    cohort_prefix: str               # lectures are kept when an attending group starts with this
    groups: dict[str, list[str]]     # class type -> the group(s) you attend, e.g. {"Laboratory": ["5CS - Erasmus 2"]}
    color: str = "#4b6a88"


@dataclass(frozen=True)
class SkipRule:
    """One occurrence you deliberately leave out of your calendar."""
    event_id: str
    date: str                        # ISO date
    reason: str = ""


@dataclass(frozen=True)
class Config:
    base_url: str
    share_token: str
    calendar_name: str
    timezone: str
    week_zero_monday: dt.date        # Monday of Celcat's week index 0
    semester_start: dt.date          # sessions before this date are ignored
    courses: dict[str, Course]
    skip: tuple[SkipRule, ...] = ()
    min_events: int = 15             # refuse to publish if Celcat returns fewer events than this
    transfer_warning_minutes: int = 15

    @property
    def module_ids(self) -> dict[str, str]:
        """Celcat module id -> course key."""
        return {c.module_id: c.key for c in self.courses.values()}

    @property
    def skipped(self) -> dict[tuple[str, str], str]:
        return {(s.event_id, s.date): s.reason for s in self.skip}


def _date(value, field: str) -> dt.date:
    try:
        return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise ConfigError(f"{field}: expected a date like 2026-10-01, got {value!r}") from exc


def _require(table: dict, key: str, where: str):
    if key not in table or table[key] in ("", None):
        raise ConfigError(f"missing '{key}' in [{where}]")
    return table[key]


def load(path: str | Path) -> Config:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))

    celcat = _require(data, "celcat", "root")
    semester = _require(data, "semester", "root")
    week_zero = _date(_require(semester, "week_zero_monday", "semester"), "semester.week_zero_monday")
    if week_zero.weekday() != 0:
        raise ConfigError(f"semester.week_zero_monday must be a Monday, {week_zero} is not")

    courses = {}
    for key, c in _require(data, "courses", "root").items():
        where = f"courses.{key}"
        groups = c.get("groups", {})
        if not all(isinstance(v, list) for v in groups.values()):
            raise ConfigError(f"[{where}] groups must map a class type to a list of group names")
        courses[key] = Course(
            key=key,
            module_id=str(_require(c, "module_id", where)),
            name=_require(c, "name", where),
            cohort_prefix=_require(c, "cohort_prefix", where),
            groups=groups,
            color=c.get("color", "#4b6a88"),
        )

    skip = tuple(
        SkipRule(event_id=str(s["event_id"]), date=_date(s["date"], "skip.date").isoformat(), reason=s.get("reason", ""))
        for s in data.get("skip", [])
    )

    # The share token can stay out of a public repository: set it as the CELCAT_SHARE_TOKEN secret instead.
    share_token = os.environ.get("CELCAT_SHARE_TOKEN") or _require(celcat, "share_token", "celcat")

    return Config(
        base_url=_require(celcat, "base_url", "celcat").rstrip("/") + "/",
        share_token=share_token,
        calendar_name=data.get("calendar_name", "My Timetable"),
        timezone=data.get("timezone", "Europe/Warsaw"),
        week_zero_monday=week_zero,
        semester_start=_date(_require(semester, "start", "semester"), "semester.start"),
        courses=courses,
        skip=skip,
        min_events=int(data.get("min_events", 15)),
        transfer_warning_minutes=int(data.get("transfer_warning_minutes", 15)),
    )
