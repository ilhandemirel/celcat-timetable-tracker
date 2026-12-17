import json
from pathlib import Path

import pytest

from tracker.config import load
from tracker.schedule import Session

DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo"


@pytest.fixture
def cfg():
    return load(DEMO / "config.toml")


@pytest.fixture
def demo_events():
    def read(name):
        return json.loads((DEMO / name).read_text(encoding="utf-8"))
    return read("events_before.json"), read("events_after.json")


def session(**overrides) -> Session:
    base = dict(date="2026-11-13", start=495, end=585, event_id="1", course="WC",
                course_name="Wireless Communication", type="Laboratory", groups="5ETE - Erasmus 1",
                room="B9/i23 · 321A")
    base.update(overrides)
    return Session(**base)
