import datetime as dt
from zoneinfo import ZoneInfo

from conftest import session
from tracker.ics import build_calendar, escape, fold, local_to_utc, without_timestamps

WARSAW = ZoneInfo("Europe/Warsaw")
NOW = dt.datetime(2026, 11, 2, 19, 52, tzinfo=WARSAW)


def test_escape():
    assert escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"


def test_fold_respects_75_octets_and_utf8():
    line = "SUMMARY:" + "Łódź – zażółć gęślą jaźń " * 10
    folded = fold(line)
    physical = folded.split("\r\n")
    assert all(len(p.encode("utf-8")) <= 75 for p in physical)
    assert all(p.startswith(" ") for p in physical[1:])
    assert folded.replace("\r\n ", "") == line          # unfolding restores the original exactly


def test_daylight_saving_is_handled():
    # 12:15 in Warsaw is 10:15 UTC in summer time and 11:15 UTC in winter time (switch on 25 Oct 2026)
    assert local_to_utc(dt.date(2026, 10, 23), 12 * 60 + 15, WARSAW) == "20261023T101500Z"
    assert local_to_utc(dt.date(2026, 10, 30), 12 * 60 + 15, WARSAW) == "20261030T111500Z"


def test_calendar_structure(cfg):
    text = build_calendar([session()], cfg, NOW)
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")              # CRLF only
    assert "UID:1-2026-11-13@celcat-timetable-tracker" in text  # stable id: phones update in place
    assert "DTSTART:20261113T071500Z" in text


def test_dtstamp_is_ignored_when_comparing(cfg):
    a = build_calendar([session()], cfg, NOW)
    b = build_calendar([session()], cfg, NOW + dt.timedelta(days=1))
    assert a != b and without_timestamps(a) == without_timestamps(b)
