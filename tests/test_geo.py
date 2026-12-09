from datetime import datetime, timedelta, timezone

import pytest

from app.geo import find_duplicate, grid_cells, haversine_m, in_bounds

NOW = datetime(2026, 12, 9, tzinfo=timezone.utc)


def item(id, lat, lon, cat="pothole", status="open", days_ago=1):
    return {"id": id, "lat": lat, "lon": lon, "category": cat, "status": status, "created_at": NOW - timedelta(days=days_ago)}


def test_haversine_known_distance():
    # One hundredth of a degree of latitude is about 1.11 km
    assert haversine_m(23.34, 85.31, 23.35, 85.31) == pytest.approx(1112, abs=5)
    assert haversine_m(23.34, 85.31, 23.34, 85.31) == 0


def test_bounds():
    assert in_bounds(23.3441, 85.3096)
    assert not in_bounds(28.61, 77.20)  # Delhi
    assert not in_bounds(23.3441, 90.0)


def test_duplicate_found_within_radius():
    d = find_duplicate(23.3441, 85.3096, "pothole", [item(1, 23.34412, 85.30962)], now=NOW)
    assert d["id"] == 1 and d["distance_m"] < 10


def test_nearest_duplicate_wins():
    items = [item(1, 23.34430, 85.3096), item(2, 23.34415, 85.3096)]
    assert find_duplicate(23.3441, 85.3096, "pothole", items, now=NOW)["id"] == 2


@pytest.mark.parametrize(
    "other",
    [
        item(1, 23.3441, 85.3096, cat="garbage"),            # different category
        item(2, 23.3441, 85.3096, status="resolved"),         # already fixed
        item(3, 23.3441, 85.3096, days_ago=30),               # too old
        item(4, 23.3500, 85.3096),                            # ~650 m away
    ],
)
def test_not_duplicates(other):
    assert find_duplicate(23.3441, 85.3096, "pothole", [other], now=NOW) is None


def test_naive_datetimes_are_treated_as_utc():
    naive = item(1, 23.3441, 85.3096)
    naive["created_at"] = (NOW - timedelta(days=1)).replace(tzinfo=None)
    assert find_duplicate(23.3441, 85.3096, "pothole", [naive], now=NOW)["id"] == 1


def test_grid_cells_groups_and_sorts():
    pts = [{"lat": 23.3441, "lon": 85.3096}, {"lat": 23.34415, "lon": 85.30965}, {"lat": 23.40, "lon": 85.20}]
    cells = grid_cells(pts)
    assert len(cells) == 2 and cells[0]["count"] == 2 and cells[1]["count"] == 1
    assert 23.3441 <= cells[0]["lat"] <= 23.34415


def test_grid_cells_respects_weight_and_empty():
    assert grid_cells([]) == []
    assert grid_cells([{"lat": 23.34, "lon": 85.31, "weight": 4}])[0]["count"] == 4
