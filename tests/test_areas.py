import pytest

from app.areas import AREAS, OTHER, area_key, area_names


def test_each_centre_maps_to_itself():
    for key, _en, _hi, lat, lon in AREAS:
        assert area_key(lat, lon) == key


def test_nearby_point_goes_to_nearest_area():
    # a few hundred metres from Kanke's centre
    assert area_key(23.4310, 85.3280) == "kanke"


def test_far_point_is_other():
    assert area_key(23.20, 85.45) == OTHER[0]
    assert area_key(23.4290, 85.3270, max_m=1) in ("kanke", OTHER[0])


def test_names_cover_every_key_in_both_languages():
    names = area_names()
    assert set(names) == {a[0] for a in AREAS} | {OTHER[0]}
    assert all(v["en"] and v["hi"] for v in names.values())


def test_keys_are_unique_and_inside_ranchi_box():
    from app.geo import in_bounds

    assert len({a[0] for a in AREAS}) == len(AREAS)
    assert all(in_bounds(a[3], a[4]) for a in AREAS)
