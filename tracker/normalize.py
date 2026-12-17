"""Turn Celcat's raw JSON into a short list of the events that concern you.

A module in Celcat usually has many parallel groups (lab group 1, 2, 3,
Erasmus groups ...). For a student, only one of them matters per class type.
This step keeps:

* lectures, when any attending group belongs to your cohort, and
* every other class type, only for the groups listed in your configuration.
"""

from __future__ import annotations

import datetime as dt

from .config import Config

# Celcat keeps names in a lookup table keyed by resource type.
CATEGORY, STUDENT_GROUP, STAFF, ROOM = "1105", "1001", "1002", "1003"
EVERYONE = "everyone"


def normalize(raw: dict, cfg: Config) -> list[dict]:
    names = raw.get("names", {})

    def name(kind: str, ident) -> str:
        entry = (names.get(kind) or {}).get(str(ident))
        if not entry:
            return str(ident)
        return (entry.get("name") or entry.get("uniqueName") or "").strip()

    by_module = cfg.module_ids
    events = []
    for e in raw.get("events", []):
        modules = e.get("modules") or []
        key = by_module.get(str(modules[0]["id"])) if modules else None
        if key is None:
            continue
        course = cfg.courses[key]
        kind = name(CATEGORY, e["eventCategoryId"])
        groups = [name(STUDENT_GROUP, g["id"]) for g in e.get("studentSets") or []]

        if kind == "Lecture":
            mine = [EVERYONE] if any(g.startswith(course.cohort_prefix) for g in groups) else []
        else:
            wanted = set(course.groups.get(kind, []))
            mine = [g for g in groups if g in wanted]
        if not mine:
            continue

        changed = e.get("dateChanged")
        events.append({
            "event_id": str(e["eventId"]),
            "course": key,
            "type": kind,
            "weekday": e["dayOfWeek"],                       # 1 = Monday
            "start": e["startTime"] // 60_000,               # Celcat: milliseconds after midnight
            "duration": e["duration"],                       # minutes
            "weeks": "".join("1" if w else "0" for w in e["weeks"]),
            "groups": ", ".join(mine),
            "all_groups": "; ".join(groups),
            "room": " / ".join(name(ROOM, f["id"]) for f in e.get("facilities") or []),
            "staff": ", ".join(name(STAFF, p["id"]) for p in e.get("staff") or []),
            "note": (e.get("eventName") or "").strip(),
            "suspended": bool(e.get("suspended")),
            "changed_at": dt.datetime.fromtimestamp(changed / 1000, dt.UTC).strftime("%Y-%m-%dT%H:%M") if changed else "",
        })
    return events
