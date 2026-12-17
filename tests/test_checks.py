import datetime as dt

from conftest import session
from tracker.checks import conflicts, tight_transfers

TODAY = dt.date(2026, 11, 2)


def test_overlap_between_courses_is_a_clash():
    a = session()
    b = session(event_id="2", course="DS", course_name="Digital Systems 1", start=540, end=630)
    assert conflicts([a, b], TODAY) == [(a, b)]


def test_parallel_groups_of_same_class_are_not_a_clash():
    a = session(groups="3CS - group 1", course="DS", type="Tutorials")
    b = session(event_id="2", groups="3CS - group 2", course="DS", type="Tutorials")
    assert conflicts([a, b], TODAY) == []


def test_back_to_back_is_not_a_clash():
    a = session()
    b = session(event_id="2", course="DS", start=585, end=675)
    assert conflicts([a, b], TODAY) == []


def test_tight_transfer_between_buildings():
    a = session(end=600)
    b = session(event_id="2", course="IoT", start=605, end=695, room="B18 · lab.M")
    same_building = session(event_id="3", course="DS", start=605, end=695, room="B9/i23 · 416")
    assert tight_transfers([a, b], TODAY, 15) == [(a, b)]
    assert tight_transfers([a, same_building], TODAY, 15) == []
