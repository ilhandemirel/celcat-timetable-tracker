"""Celcat Timetable Tracker.

Watches a university timetable hosted on Celcat, keeps only the classes of the
groups you actually attend, and publishes an always-current calendar feed.
When something changes (time, room, group, cancellation, new session) it
sends an e-mail with the new calendar attached.
"""

__version__ = "1.0.0"
