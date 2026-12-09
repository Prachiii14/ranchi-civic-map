"""CSV export for the admin page."""
from __future__ import annotations

import csv
import io

FIELDS = ["id", "created_at", "category", "area", "title", "description", "latitude", "longitude", "status", "supporters", "not_fixed_votes", "official_response", "has_photo", "map_link"]
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """Stop spreadsheets from running a cell as a formula (CSV injection)."""
    s = "" if value is None else str(value)
    return "'" + s if s.startswith(_DANGEROUS) else s


def issues_to_csv(rows: list[dict], area_label=lambda k: k) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(FIELDS)
    for r in rows:
        w.writerow([
            r["id"],
            r["created_at"],
            safe_cell(r["category"]),
            safe_cell(area_label(r.get("area", ""))),
            safe_cell(r["title"]),
            safe_cell(r["description"]),
            r["lat"],
            r["lon"],
            safe_cell(r["status"]),
            r["upvotes"],
            r.get("not_fixed", 0),
            safe_cell((r.get("response") or {}).get("text", "")),
            "yes" if r.get("has_photo") else "no",
            f"https://www.openstreetmap.org/?mlat={r['lat']}&mlon={r['lon']}#map=18/{r['lat']}/{r['lon']}",
        ])
    return buf.getvalue()
