"""Find what changed between yesterday's timetable and today's.

Sessions are matched by (Celcat event id, date). Celcat, however, sometimes
deletes a series and re-creates it with new ids even though nothing changed
for the student. A plain id-based diff then reports every occurrence as
"cancelled" plus "new". To avoid these false alarms, sessions left unmatched
are paired again by (date, course, class type) and compared by content:

* same time, room and group under a new id -> not a change
* different content                        -> one "changed" entry
* nothing to pair with                     -> "cancelled" or "new"

Finally, identical changes on many dates are merged into one line, so moving
a weekly lab produces one alert instead of fifteen.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

from .schedule import Session, hm

CHANGED, CANCELLED, NEW = "changed", "cancelled", "new"


@dataclass
class Change:
    kind: str
    session: Session                 # the new version (the old one for cancellations)
    dates: list[str] = field(default_factory=list)
    detail: str = ""


def describe(old: Session, new: Session) -> str:
    parts = []
    if (old.start, old.end) != (new.start, new.end):
        parts.append(f"time {hm(old.start)}–{hm(old.end)} → {hm(new.start)}–{hm(new.end)}")
    if old.room != new.room:
        parts.append(f"room {old.room} → {new.room}")
    if old.groups != new.groups:
        parts.append(f"group {old.groups} → {new.groups}")
    return "; ".join(parts)


def diff(previous: list[Session], current: list[Session], today: dt.date) -> list[Change]:
    """Changes to sessions from `today` onwards (past sessions are history, not news)."""
    cutoff = today.isoformat()
    prev = {(s.event_id, s.date): s for s in previous if s.date >= cutoff}
    curr = {(s.event_id, s.date): s for s in current if s.date >= cutoff}

    found: list[tuple[str, Session, str]] = []
    for key in prev.keys() & curr.keys():
        detail = describe(prev[key], curr[key])
        if detail:
            found.append((CHANGED, curr[key], detail))

    removed = sorted(prev[k] for k in prev.keys() - curr.keys())
    added = sorted(curr[k] for k in curr.keys() - prev.keys())
    for old in removed:
        candidates = [n for n in added if (n.date, n.course, n.type) == (old.date, old.course, old.type)]
        if not candidates:
            found.append((CANCELLED, old, ""))
            continue
        # Prefer an identical session (pure id churn), then the closest start time.
        new = min(candidates, key=lambda n: (describe(old, n) != "", abs(n.start - old.start)))
        added.remove(new)
        detail = describe(old, new)
        if detail:
            found.append((CHANGED, new, detail))
    found += [(NEW, s, "") for s in added]

    return _merge(found)


def _merge(found: list[tuple[str, Session, str]]) -> list[Change]:
    buckets: dict[tuple, list[Session]] = defaultdict(list)
    for kind, s, detail in found:
        buckets[(kind, s.course, s.type, s.groups, s.start, s.end, s.room, detail)].append(s)
    changes = []
    for (kind, *_, detail), sessions in buckets.items():
        sessions.sort()
        changes.append(Change(kind=kind, session=sessions[0], dates=[s.date for s in sessions], detail=detail))
    return sorted(changes, key=lambda c: (c.dates[0], c.session.start, c.kind))
