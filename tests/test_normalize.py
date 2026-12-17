from tracker.normalize import EVERYONE, normalize

NAMES = {
    "1105": {"1": {"name": "Lecture"}, "2": {"name": "Laboratory"}},
    "1001": {"10": {"name": "5CS - group 1"}, "11": {"name": "5CS - Erasmus 2"}, "12": {"name": "3CS - group 1"}},
    "1002": {"20": {"name": "Lecturer A"}},
    "1003": {"30": {"name": "BUILDING B18 ROOM lab.M"}},
}


def event(event_id, module, category, groups, **extra):
    e = {
        "eventId": event_id, "modules": [{"id": module}], "eventCategoryId": category,
        "studentSets": [{"id": g} for g in groups], "dayOfWeek": 3, "startTime": 18 * 3_600_000 + 15 * 60_000,
        "duration": 90, "weeks": [False, True, True], "facilities": [{"id": 30}], "staff": [{"id": 20}],
    }
    e.update(extra)
    return e


def test_keeps_only_my_lab_group(cfg):
    raw = {"names": NAMES, "events": [
        event(1, 3551, 2, [10]),          # IoT lab, someone else's group
        event(2, 3551, 2, [11]),          # IoT lab, my group
    ]}
    events = normalize(raw, cfg)
    assert [e["event_id"] for e in events] == ["2"]
    assert events[0]["groups"] == "5CS - Erasmus 2"


def test_lecture_kept_for_my_cohort_only(cfg):
    raw = {"names": NAMES, "events": [
        event(3, 3551, 1, [10]),          # IoT lecture for 5CS -> mine
        event(4, 3551, 1, [12]),          # IoT module but another cohort's lecture
    ]}
    events = normalize(raw, cfg)
    assert [e["event_id"] for e in events] == ["3"]
    assert events[0]["groups"] == EVERYONE


def test_unknown_module_is_ignored(cfg):
    raw = {"names": NAMES, "events": [event(5, 9999, 1, [10])]}
    assert normalize(raw, cfg) == []


def test_fields_are_converted(cfg):
    e = normalize({"names": NAMES, "events": [event(2, 3551, 2, [11], dateChanged=1_793_000_000_000)]}, cfg)[0]
    assert e["start"] == 18 * 60 + 15
    assert e["weeks"] == "011"
    assert e["room"] == "BUILDING B18 ROOM lab.M"
    assert e["staff"] == "Lecturer A"
    assert e["changed_at"].startswith("2026-")
