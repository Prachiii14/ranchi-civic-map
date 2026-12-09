"""Numbers for the public statistics page. Pure logic: no database, no network."""
from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping

from .validate import CATEGORIES, STATUSES


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _days(a: datetime, b: datetime) -> float:
    return (_aware(b) - _aware(a)).total_seconds() / 86400


def _r(x: float | None, places: int = 1):
    return None if x is None else round(x, places)


def week_start(d: datetime) -> datetime:
    d = _aware(d)
    return (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def summarise(issues: Iterable[Mapping], resolved_at: Mapping[int, datetime], now: datetime | None = None, weeks: int = 8) -> dict:
    """issues need: id, category, status, created_at, area. resolved_at maps id to the time it was marked resolved."""
    issues = list(issues)
    now = _aware(now or datetime.now(timezone.utc))

    by_status = Counter(i["status"] for i in issues)
    by_category = Counter(i["category"] for i in issues)
    by_area = Counter(i["area"] for i in issues)

    durations, per_cat = [], {k: [] for k in CATEGORIES}
    for i in issues:
        done = resolved_at.get(i["id"])
        if i["status"] != "resolved" or done is None:
            continue
        d = _days(i["created_at"], done)
        if d < 0:
            continue
        durations.append(d)
        per_cat.setdefault(i["category"], []).append(d)

    open_ages = [_days(i["created_at"], now) for i in issues if i["status"] != "resolved"]

    this_week = week_start(now)
    starts = [this_week - timedelta(weeks=n) for n in range(weeks - 1, -1, -1)]
    counts = Counter(week_start(i["created_at"]) for i in issues)

    total = len(issues)
    resolved = by_status.get("resolved", 0)
    return {
        "total": total,
        "resolved_share": _r(100 * resolved / total, 0) if total else None,
        "by_status": {k: by_status.get(k, 0) for k in STATUSES},
        "by_category": {k: by_category.get(k, 0) for k in CATEGORIES},
        "by_area": [{"area": k, "count": n} for k, n in sorted(by_area.items(), key=lambda kv: (-kv[1], kv[0]))],
        "resolution": {
            "count": len(durations),
            "median_days": _r(statistics.median(durations)) if durations else None,
            "by_category": {k: (_r(statistics.median(v)) if v else None) for k, v in per_cat.items() if k in CATEGORIES},
        },
        "open_median_age_days": _r(statistics.median(open_ages)) if open_ages else None,
        "weekly": [{"week_start": s.date().isoformat(), "count": counts.get(s, 0)} for s in starts],
    }
