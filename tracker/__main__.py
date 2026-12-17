"""Command line interface.

    python -m tracker run    --config config.toml [--events events.json] [--test-event "2026-11-20 21:00"]
    python -m tracker notify --status changed|failed|test
    python -m tracker demo   [--publish docs]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from . import notify, pipeline
from .celcat import CelcatError
from .config import load

ROOT = Path.cwd()
DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo"


def github_output(**values) -> None:
    """Expose values to later workflow steps (no-op outside GitHub Actions)."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for key, value in values.items():
                f.write(f"{key}={value}\n")


def site_url() -> str:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    owner, _, name = repo.partition("/")
    return f"https://{owner.lower()}.github.io/{name}/" if repo else ""


def cmd_run(args) -> int:
    cfg = load(args.config)
    paths = pipeline.Paths(state=Path(args.state), out=Path(args.out), publish=Path(args.publish))
    paths.out.mkdir(parents=True, exist_ok=True)
    paths.state.mkdir(parents=True, exist_ok=True)
    events = json.loads(Path(args.events).read_text(encoding="utf-8")) if args.events else None
    test_event = dt.datetime.strptime(args.test_event, "%Y-%m-%d %H:%M") if args.test_event else None

    try:
        result = pipeline.run(cfg, paths, events=events, test_event=test_event)
        ok = True
    except CelcatError as exc:
        (paths.out / "report.txt").write_text(f"Celcat could not be checked today.\nReason: {exc}\n", encoding="utf-8")
        result, ok = {"status": "failed"}, False
    # Heartbeat: a commit every day keeps GitHub from pausing the schedule after 60 days of inactivity.
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    (paths.state / "last_check.txt").write_text(f"{stamp} {'OK' if ok else 'FAILED'}\n", encoding="utf-8")

    print(json.dumps(result))
    print((paths.out / "report.txt").read_text(encoding="utf-8"))
    github_output(status=result["status"])
    return 0          # a failed check is reported by e-mail, not by a red workflow


def cmd_notify(args) -> int:
    notify.send(args.status, Path(args.out), site_url())
    return 0


def cmd_demo(args) -> int:
    """Run the full pipeline twice on recorded data: a baseline, then a day with changes."""
    cfg = load(DEMO / "config.toml")
    now = dt.datetime(2026, 11, 2, 19, 52, tzinfo=ZoneInfo(cfg.timezone))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        paths = pipeline.Paths(state=tmp / "state", out=tmp / "out", publish=tmp / "site")
        before = json.loads((DEMO / "events_before.json").read_text(encoding="utf-8"))
        after = json.loads((DEMO / "events_after.json").read_text(encoding="utf-8"))
        pipeline.run(cfg, paths, events=before, today=now.date(), now=now - dt.timedelta(days=1))
        result = pipeline.run(cfg, paths, events=after, today=now.date(), now=now)
        print((paths.out / "report.txt").read_text(encoding="utf-8"))
        print(json.dumps(result))
        target = Path(args.out)
        target.mkdir(parents=True, exist_ok=True)
        for item in (paths.out).iterdir():
            shutil.copy(item, target / item.name)
        if args.publish:
            publish = Path(args.publish)
            publish.mkdir(parents=True, exist_ok=True)
            for name in pipeline.OUTPUT_FILES:
                shutil.copy(paths.publish / name, publish / name)
            (publish / ".nojekyll").touch()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tracker", description="Celcat timetable tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="check Celcat, update the calendar if something changed")
    run.add_argument("--config", default="config.toml")
    run.add_argument("--events", help="use a saved normalized events file instead of calling Celcat")
    run.add_argument("--test-event", help='add a temporary "YYYY-MM-DD HH:MM" event to verify phone refresh')
    run.add_argument("--state", default="state")
    run.add_argument("--out", default="out")
    run.add_argument("--publish", default="docs")
    run.set_defaults(func=cmd_run)

    note = sub.add_parser("notify", help="send the e-mail for the last run")
    note.add_argument("--status", required=True, choices=["changed", "failed", "test"])
    note.add_argument("--out", default="out")
    note.set_defaults(func=cmd_notify)

    demo = sub.add_parser("demo", help="run on bundled sample data, no network needed")
    demo.add_argument("--out", default="out/demo")
    demo.add_argument("--publish", help="also copy the generated site to this folder")
    demo.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
