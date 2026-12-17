"""One complete check: fetch → filter → expand → compare → render → publish.

State lives in plain files committed to the repository, so the scheduled job
needs no database:

    state/snapshot.json   every session as of the last published run
    state/last_check.txt  heartbeat, written on every run
    <publish dir>/        what GitHub Pages serves: timetable.ics, timetable.xlsx, index.html
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from . import checks, ics, report, site
from .celcat import CelcatClient, CelcatError
from .config import Config
from .diff import diff
from .excel import write_workbook
from .normalize import normalize
from .schedule import Session, expand

OUTPUT_FILES = ("timetable.ics", "timetable.xlsx", "index.html")


class TooFewEvents(CelcatError):
    """Celcat answered, but with suspiciously little data. Publishing it would wipe the calendar."""


@dataclass
class Paths:
    state: Path
    out: Path
    publish: Path

    @property
    def snapshot(self) -> Path:
        return self.state / "snapshot.json"


def fetch_events(cfg: Config) -> list[dict]:
    raw = CelcatClient(cfg.base_url, cfg.share_token, cfg.module_ids).fetch()
    events = normalize(raw, cfg)
    if len(events) < cfg.min_events:
        raise TooFewEvents(f"Celcat returned only {len(events)} relevant events (expected at least {cfg.min_events}); "
                           "not publishing a calendar that might be incomplete")
    return events


def load_snapshot(path: Path) -> list[Session] | None:
    if not path.exists():
        return None
    return [Session(**s) for s in json.loads(path.read_text(encoding="utf-8"))["sessions"]]


def run(cfg: Config, paths: Paths, events: list[dict] | None = None, today: dt.date | None = None,
        now: dt.datetime | None = None, test_event: dt.datetime | None = None) -> dict:
    tz = ZoneInfo(cfg.timezone)
    now = now or dt.datetime.now(tz)
    today = today or now.astimezone(tz).date()
    paths.out.mkdir(parents=True, exist_ok=True)

    events = fetch_events(cfg) if events is None else events
    sessions = expand(events, cfg)
    previous = load_snapshot(paths.snapshot)
    first_run = previous is None

    changes = [] if first_run else diff(previous, sessions, today)
    clashes = checks.conflicts(sessions, today)
    transfers = checks.tight_transfers(sessions, today, cfg.transfer_warning_minutes)
    text = report.render(changes, clashes, transfers, first_run, cfg.transfer_warning_minutes)

    out = paths.out
    (out / "report.txt").write_text(text + "\n", encoding="utf-8")
    (out / "snapshot.json").write_text(json.dumps({"generated": now.isoformat(timespec="minutes"),
                                                   "sessions": [s.to_dict() for s in sessions]},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    extra = [ics.test_event(test_event, cfg, now)] if test_event else []
    (out / "timetable.ics").write_text(ics.build_calendar(sessions, cfg, now, extra), encoding="utf-8", newline="")
    write_workbook(out / "timetable.xlsx", sessions, changes, text.splitlines()[0], clashes, cfg, now)
    (out / "index.html").write_text(site.render_page(sessions, changes, clashes, cfg, today, now), encoding="utf-8")

    # Publish only when the calendar's meaning changed: no daily commits, Pages rebuilds or phone re-syncs for nothing.
    published_ics = paths.publish / "timetable.ics"
    feed_changed = not published_ics.exists() or \
        ics.without_timestamps((out / "timetable.ics").read_text(encoding="utf-8")) != \
        ics.without_timestamps(published_ics.read_text(encoding="utf-8"))
    published = bool(changes) or first_run or feed_changed
    if published:
        paths.state.mkdir(parents=True, exist_ok=True)
        paths.publish.mkdir(parents=True, exist_ok=True)
        shutil.copy(out / "snapshot.json", paths.snapshot)
        for name in OUTPUT_FILES:
            shutil.copy(out / name, paths.publish / name)
        (paths.publish / ".nojekyll").touch()      # serve files as-is, skip the Jekyll build

    result = {
        "status": "changed" if changes else "unchanged",
        "changes": len(changes),
        "clashes": len(clashes),
        "sessions": len(sessions),
        "first_run": first_run,
        "published": published,
    }
    (out / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result
