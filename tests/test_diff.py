import datetime as dt

from conftest import session
from tracker.diff import CANCELLED, CHANGED, NEW, diff

TODAY = dt.date(2026, 11, 2)


def test_no_change():
    s = [session()]
    assert diff(s, s, TODAY) == []


def test_time_and_room_change():
    changes = diff([session()], [session(start=510, end=600, room="B9/i23 · 415")], TODAY)
    assert len(changes) == 1 and changes[0].kind == CHANGED
    assert "time 08:15–09:45 → 08:30–10:00" in changes[0].detail
    assert "room B9/i23 · 321A → B9/i23 · 415" in changes[0].detail


def test_cancelled_and_new():
    old = [session(date="2026-11-13")]
    new = [session(date="2026-11-20", event_id="2", course="IoT", course_name="Internet of Things")]
    kinds = sorted(c.kind for c in diff(old, new, TODAY))
    assert kinds == [CANCELLED, NEW]


def test_recreated_event_with_same_content_is_not_a_change():
    """Celcat deleted the series and re-created it under a new id: nothing changed for the student."""
    old = [session(event_id="100", date=d) for d in ("2026-11-06", "2026-11-13")]
    new = [session(event_id="900", date=d) for d in ("2026-11-06", "2026-11-13")]
    assert diff(old, new, TODAY) == []


def test_recreated_event_with_new_room_is_one_change():
    changes = diff([session(event_id="100")], [session(event_id="900", room="B9/i23 · 415")], TODAY)
    assert [c.kind for c in changes] == [CHANGED]
    assert changes[0].detail == "room B9/i23 · 321A → B9/i23 · 415"


def test_same_change_on_many_dates_is_merged():
    dates = ["2026-11-06", "2026-11-13", "2026-11-20"]
    changes = diff([session(date=d) for d in dates], [session(date=d, start=525, end=615) for d in dates], TODAY)
    assert len(changes) == 1
    assert changes[0].dates == dates


def test_past_sessions_are_not_reported():
    assert diff([session(date="2026-10-30")], [], TODAY) == []
