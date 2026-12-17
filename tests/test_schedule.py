from tracker.schedule import NO_ROOM, clean_note, expand, pretty_room


def weekly(**overrides):
    e = dict(event_id="7", course="WC", type="Laboratory", weekday=5, start=495, duration=90,
             weeks="1101", groups="5ETE - Erasmus 1", room="BUILDING B9/i23 ROOM 321A")
    e.update(overrides)
    return e


def test_week_flags_become_dates(cfg):
    # week 0 starts Mon 28 Sep 2026; weekday 5 = Friday
    dates = [s.date for s in expand([weekly(weeks="0101")], cfg)]
    assert dates == ["2026-10-09", "2026-10-23"]


def test_sessions_before_semester_start_are_dropped(cfg):
    # week 0 Friday is 2 Oct, after the 1 Oct start; Monday of week 0 (28 Sep) is before it
    assert [s.date for s in expand([weekly(weeks="1")], cfg)] == ["2026-10-02"]
    assert expand([weekly(weeks="1", weekday=1)], cfg) == []


def test_skip_rule_removes_one_occurrence(cfg):
    lecture = weekly(event_id="23571", course="CC", type="Lecture", weekday=2, weeks="000001110")
    dates = [s.date for s in expand([lecture], cfg)]
    assert "2026-11-03" not in dates and dates == ["2026-11-10", "2026-11-17"]


def test_suspended_events_are_ignored(cfg):
    assert expand([weekly(suspended=True)], cfg) == []


def test_session_fields(cfg):
    s = expand([weekly(weeks="01")], cfg)[0]
    assert (s.start, s.end) == (495, 585)
    assert s.course_name == "Wireless Communication"
    assert s.room == "B9/i23 · 321A"
    assert s.building == "B9/i23"


def test_pretty_room():
    assert pretty_room("BUILDING B18 ROOM lab.M / BUILDING B9 ROOM 415") == "B18 · lab.M / B9 · 415"
    assert pretty_room("IFE-103") == "IFE-103"
    assert pretty_room("") == NO_ROOM


def test_redundant_week_notes_are_hidden():
    assert clean_note("odd weeks") == ""
    assert clean_note("Start from 12.10") == ""
    assert clean_note("The White Factory - trip") == "The White Factory - trip"
