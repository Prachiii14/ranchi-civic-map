from datetime import datetime, timedelta, timezone

from app.analytics import summarise, week_start

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)  # a Wednesday


def issue(id, cat="pothole", status="open", days_ago=1, area="kanke"):
    return {"id": id, "category": cat, "status": status, "area": area, "created_at": NOW - timedelta(days=days_ago)}


def test_week_start_is_monday_midnight():
    assert week_start(NOW) == datetime(2026, 12, 7, tzinfo=timezone.utc)
    assert week_start(datetime(2026, 12, 13, 23, 59)) == datetime(2026, 12, 7, tzinfo=timezone.utc)  # Sunday, naive


def test_counts_and_sorting():
    s = summarise([issue(1), issue(2, "water", area="namkum"), issue(3, area="kanke"), issue(4, status="resolved")], {}, NOW)
    assert s["total"] == 4 and s["by_status"] == {"open": 3, "in_progress": 0, "resolved": 1}
    assert s["by_category"]["pothole"] == 3 and s["by_category"]["water"] == 1 and s["by_category"]["drain"] == 0
    assert s["by_area"][0] == {"area": "kanke", "count": 3}
    assert s["resolved_share"] == 25


def test_resolution_time_uses_median_and_only_resolved():
    issues = [issue(1, status="resolved", days_ago=10), issue(2, status="resolved", days_ago=10), issue(3, status="resolved", days_ago=10),
              issue(4, "water", status="resolved", days_ago=5), issue(5, status="open", days_ago=9)]
    done = {1: NOW - timedelta(days=8), 2: NOW - timedelta(days=4), 3: NOW - timedelta(days=0), 4: NOW - timedelta(days=3), 5: NOW}
    s = summarise(issues, done, NOW)["resolution"]
    assert s["count"] == 4                       # the open report is ignored even though it has a time
    assert s["median_days"] == 4.0               # durations 2, 6, 10, 2 -> median of [2, 2, 6, 10] = 4
    assert s["by_category"]["pothole"] == 6.0 and s["by_category"]["water"] == 2.0 and s["by_category"]["drain"] is None


def test_resolved_without_a_time_and_negative_times_are_skipped():
    s = summarise([issue(1, status="resolved"), issue(2, status="resolved", days_ago=2)], {2: NOW - timedelta(days=5)}, NOW)
    assert s["resolution"]["count"] == 0 and s["resolution"]["median_days"] is None


def test_weekly_has_fixed_length_and_zero_fills():
    s = summarise([issue(1, days_ago=1), issue(2, days_ago=2), issue(3, days_ago=20)], {}, NOW, weeks=8)
    w = s["weekly"]
    assert len(w) == 8 and w[-1]["week_start"] == "2026-12-07"
    assert w[-1]["count"] == 2 and sum(x["count"] for x in w) == 3 and w[0]["count"] == 0


def test_empty():
    s = summarise([], {}, NOW)
    assert s["total"] == 0 and s["resolved_share"] is None and s["open_median_age_days"] is None and s["by_area"] == []
    assert len(s["weekly"]) == 8
