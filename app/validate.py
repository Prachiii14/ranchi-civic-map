"""Input rules for a new report. Pure logic."""
from __future__ import annotations

import math
import re

from .geo import RANCHI_BBOX, in_bounds

CATEGORIES = {
    "pothole": "Pothole or broken road",
    "water": "Water-logging or leak",
    "garbage": "Garbage not collected",
    "streetlight": "Street light not working",
    "drain": "Blocked drain or sewage",
    "other": "Something else",
}
STATUSES = ("open", "in_progress", "resolved")

TITLE_MIN, TITLE_MAX, DESC_MAX = 4, 80, 500
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_LINK = re.compile(r"https?://|www\.", re.I)


def clean_text(value, limit: int) -> str:
    """Strip control characters, collapse blank runs, trim, cut to `limit`."""
    if not isinstance(value, str):
        return ""
    text = _CONTROL.sub("", value).replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:limit]


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def validate_report(raw: dict) -> dict:
    """Return a cleaned report or raise ValueError with a message safe to show the user."""
    category = raw.get("category")
    if category not in CATEGORIES:
        raise ValueError("Choose a category from the list.")

    title = clean_text(raw.get("title"), TITLE_MAX)
    if len(title) < TITLE_MIN:
        raise ValueError(f"Add a short title of at least {TITLE_MIN} characters.")

    description = clean_text(raw.get("description"), DESC_MAX)
    if len(_LINK.findall(title + " " + description)) > 1:
        raise ValueError("Please remove the links. Reports are about a place, not a website.")

    lat, lon = _number(raw.get("lat")), _number(raw.get("lon"))
    if lat is None or lon is None:
        raise ValueError("Tap the map to place the pin.")
    if not in_bounds(lat, lon, RANCHI_BBOX):
        raise ValueError("This map covers Ranchi only. Move the pin inside the city.")

    return {
        "category": category,
        "title": title,
        "description": description,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
    }
