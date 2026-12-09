"""Email alert when a new report arrives. Off unless SMTP settings are present."""
from __future__ import annotations

import json
import logging
import re
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage

log = logging.getLogger("civic.mail")


def _one_line(text: str, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


def build_alert(issue: dict, area_name: str, category_name: str, site: str, to: str, sender: str) -> EmailMessage:
    site = site.rstrip("/")
    lat, lon = issue["lat"], issue["lon"]
    msg = EmailMessage()
    msg["Subject"] = _one_line(f"New civic report: {issue['title']} ({area_name})")  # one line only: no header injection
    msg["From"] = sender
    msg["To"] = to
    msg.set_content(
        "\n".join([
            "A new report was submitted on Ranchi Civic Map.",
            "",
            f"Title:     {_one_line(issue['title'], 200)}",
            f"Type:      {category_name}",
            f"Area:      {area_name} (nearest listed area)",
            f"Photo:     {'yes' if issue.get('has_photo') else 'no'}",
            "",
            (issue.get("description") or "(no description)").strip(),
            "",
            f"Open the report: {site}/#issue-{issue['id']}",
            f"See the spot:    https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}",
            f"Manage reports:  {site}/admin",
        ])
    )
    return msg


def send_message(msg: EmailMessage, host: str, port: int, user: str, password: str) -> None:
    """Send and never raise: a mail problem must not break a citizen's report."""
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=15) as s:
                if user:
                    s.login(user, password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as s:
                s.starttls(context=ctx)
                if user:
                    s.login(user, password)
                s.send_message(msg)
    except Exception as e:  # noqa: BLE001
        log.warning("alert email failed: %s", e)


def send_via_resend(msg: EmailMessage, api_key: str) -> None:
    """Send over HTTPS (port 443). Hosts such as Render's free plan block SMTP ports but allow this.

    Never raises, for the same reason as send_message.
    """
    try:
        payload = json.dumps({
            "from": msg["From"],
            "to": [a.strip() for a in msg["To"].split(",")],
            "subject": msg["Subject"],
            "text": msg.get_content(),
        }).encode()
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "User-Agent": "ranchi-civic-map/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
    except Exception as e:  # noqa: BLE001
        log.warning("resend alert failed: %s", e)
