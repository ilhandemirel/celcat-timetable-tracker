"""E-mail notifications over SMTP (Gmail by default), with the new files attached.

Settings come from environment variables (GitHub Actions secrets):
SMTP_USER, SMTP_PASSWORD, MAIL_TO and optionally SMTP_HOST / SMTP_PORT.
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

ATTACHMENTS = {
    "timetable.ics": ("text", "calendar"),
    "timetable.xlsx": ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}


def compose(status: str, report: str, site_url: str = "") -> tuple[str, str]:
    if status == "changed":
        subject = "⚠️ Your timetable changed"
        body = report + "\n\nThe new calendar (.ics) and spreadsheet are attached."
        if site_url:
            body += f"\nWeb view: {site_url}\nSubscribed calendars update by themselves: {site_url}timetable.ics"
    elif status == "test":
        subject = "Timetable tracker: test notification"
        body = "The tracker is set up and Celcat was read successfully.\n\n" + report
    else:
        subject = "Timetable tracker: today's check failed"
        body = report + "\n\nIt will try again at the next scheduled run."
    return subject, body


def send(status: str, out_dir: Path, site_url: str = "", env=os.environ) -> bool:
    user, password, to = env.get("SMTP_USER"), env.get("SMTP_PASSWORD"), env.get("MAIL_TO")
    if not (user and password and to):
        print("E-mail settings missing (SMTP_USER / SMTP_PASSWORD / MAIL_TO), notification skipped")
        return False

    report = (out_dir / "report.txt").read_text(encoding="utf-8").strip()
    subject, body = compose(status, report, site_url)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(body)
    if status in ("changed", "test"):
        for name, (main, sub) in ATTACHMENTS.items():
            path = out_dir / name
            if path.exists():
                msg.add_attachment(path.read_bytes(), maintype=main, subtype=sub, filename=name)

    host, port = env.get("SMTP_HOST") or "smtp.gmail.com", int(env.get("SMTP_PORT") or 465)
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context()) as smtp:
        smtp.login(user, password.replace(" ", ""))   # Google shows app passwords in groups of four
        smtp.send_message(msg)
    print(f"Notification e-mail sent ({status})")
    return True
