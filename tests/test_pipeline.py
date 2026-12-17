import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tracker import pipeline
from tracker.__main__ import main
from tracker.diff import CANCELLED, CHANGED, NEW

NOW = dt.datetime(2026, 11, 2, 19, 52, tzinfo=ZoneInfo("Europe/Warsaw"))


@pytest.fixture
def paths(tmp_path):
    return pipeline.Paths(state=tmp_path / "state", out=tmp_path / "out", publish=tmp_path / "docs")


def test_first_run_publishes_baseline(cfg, demo_events, paths):
    before, _ = demo_events
    result = pipeline.run(cfg, paths, events=before, now=NOW)
    assert result["first_run"] and result["published"]
    for name in pipeline.OUTPUT_FILES:
        assert (paths.publish / name).exists()
    assert paths.snapshot.exists()


def test_unchanged_day_publishes_nothing(cfg, demo_events, paths):
    before, _ = demo_events
    pipeline.run(cfg, paths, events=before, now=NOW)
    published = (paths.publish / "timetable.ics").read_bytes()
    result = pipeline.run(cfg, paths, events=before, now=NOW + dt.timedelta(days=1))
    assert result == {**result, "status": "unchanged", "published": False}
    assert (paths.publish / "timetable.ics").read_bytes() == published


def test_changes_are_detected_and_published(cfg, demo_events, paths):
    before, after = demo_events
    pipeline.run(cfg, paths, events=before, now=NOW)
    result = pipeline.run(cfg, paths, events=after, now=NOW)
    assert result["status"] == "changed" and result["changes"] == 4
    report = (paths.out / "report.txt").read_text(encoding="utf-8")
    for word in (NEW, CHANGED, CANCELLED):
        assert word.upper() in report
    assert "Internet of Things Lecture" not in report     # re-created with a new id, same content


def test_refresh_test_event_is_published_then_removed(cfg, demo_events, paths):
    before, _ = demo_events
    pipeline.run(cfg, paths, events=before, now=NOW)
    pipeline.run(cfg, paths, events=before, now=NOW, test_event=dt.datetime(2026, 11, 3, 22, 0))
    assert "refresh-test-20261103T2200" in (paths.publish / "timetable.ics").read_text(encoding="utf-8")
    result = pipeline.run(cfg, paths, events=before, now=NOW)
    assert result["published"]
    assert "refresh-test" not in (paths.publish / "timetable.ics").read_text(encoding="utf-8")


def test_too_few_events_never_reach_the_calendar(cfg, monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline.CelcatClient, "fetch", lambda self: {"events": [], "names": {}})
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.toml").write_text((Path(__file__).parent.parent / "examples/demo/config.toml").read_text())
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert main(["run", "--config", "config.toml"]) == 0
    assert "status=failed" in output.read_text()
    assert "only 0 relevant events" in (tmp_path / "out" / "report.txt").read_text()
    assert not (tmp_path / "docs" / "timetable.ics").exists()
    assert (tmp_path / "state" / "last_check.txt").read_text().endswith("FAILED\n")
