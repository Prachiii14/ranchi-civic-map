"""Pure geography helpers. No database, no network, easy to test."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping

# south, west, north, east. A box around Ranchi city; reports outside it are refused.
RANCHI_BBOX = (23.20, 85.20, 23.50, 85.45)
RANCHI_CENTER = (23.3441, 85.3096)


def in_bounds(lat: float, lon: float, bbox=RANCHI_BBOX) -> bool:
    south, west, north, east = bbox
    return south <= lat <= north and west <= lon <= east


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in metres between two points on the Earth."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def find_duplicate(
    lat: float,
    lon: float,
    category: str,
    existing: Iterable[Mapping],
    *,
    radius_m: float = 50,
    days: int = 14,
    now: datetime | None = None,
):
    """Nearest unresolved report of the same category within radius_m and `days` days.

    `existing` items need: lat, lon, category, status, created_at.
    Returns the matching item (with its distance added as "distance_m") or None.
    """
    now = _aware(now or datetime.now(timezone.utc))
    cutoff = now - timedelta(days=days)
    best, best_d = None, None
    for item in existing:
        if item["category"] != category or item["status"] == "resolved":
            continue
        if _aware(item["created_at"]) < cutoff:
            continue
        d = haversine_m(lat, lon, item["lat"], item["lon"])
        if d <= radius_m and (best_d is None or d < best_d):
            best, best_d = item, d
    if best is None:
        return None
    return {**best, "distance_m": round(best_d)}


def grid_cells(points: Iterable[Mapping], cell_deg: float = 0.001):
    """Group points into ~100 m cells for a heatmap.

    Each point needs lat, lon and an optional weight (default 1).
    Returns [{"lat", "lon", "count"}] with the weighted centre of every cell, busiest first.
    """
    cells: dict[tuple[int, int], list[float]] = {}
    for p in points:
        w = p.get("weight", 1) or 1
        key = (math.floor(p["lat"] / cell_deg), math.floor(p["lon"] / cell_deg))
        c = cells.setdefault(key, [0.0, 0.0, 0.0])
        c[0] += p["lat"] * w
        c[1] += p["lon"] * w
        c[2] += w
    out = [
        {"lat": round(c[0] / c[2], 6), "lon": round(c[1] / c[2], 6), "count": round(c[2])}
        for c in cells.values()
    ]
    out.sort(key=lambda x: -x["count"])
    return out
