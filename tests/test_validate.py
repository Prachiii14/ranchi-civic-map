import pytest

from app.validate import CATEGORIES, clean_text, validate_report


def good(**kw):
    base = {"category": "pothole", "title": "Deep pothole near market", "description": "Two wheelers skid here.", "lat": 23.3441, "lon": 85.3096}
    base.update(kw)
    return base


def test_valid_report_is_cleaned():
    out = validate_report(good(title="  Deep   pothole near market  "))
    assert out["title"] == "Deep pothole near market"
    assert out["lat"] == 23.3441


@pytest.mark.parametrize("cat", [None, "", "nope", 5])
def test_bad_category(cat):
    with pytest.raises(ValueError, match="category"):
        validate_report(good(category=cat))


def test_all_categories_accepted():
    for c in CATEGORIES:
        assert validate_report(good(category=c))["category"] == c


def test_short_title_rejected():
    with pytest.raises(ValueError, match="title"):
        validate_report(good(title="ab"))


@pytest.mark.parametrize("lat,lon", [(None, 85.3), (23.3, "85.3"), (True, 85.3), (float("nan"), 85.3), (float("inf"), 85.3)])
def test_bad_coordinates(lat, lon):
    with pytest.raises(ValueError, match="pin"):
        validate_report(good(lat=lat, lon=lon))


def test_outside_ranchi_rejected():
    with pytest.raises(ValueError, match="Ranchi"):
        validate_report(good(lat=28.61, lon=77.2))


def test_links_are_limited():
    validate_report(good(description="see http://a.com"))  # one is tolerated
    with pytest.raises(ValueError, match="links"):
        validate_report(good(description="http://a.com and https://b.com"))


def test_lengths_capped_and_controls_stripped():
    assert len(validate_report(good(description="x" * 2000))["description"]) == 500
    assert clean_text("a\x00b\x07c", 10) == "abc"
    assert clean_text(None, 10) == "" and clean_text(5, 10) == ""
    assert clean_text("a\n\n\n\n\nb", 20) == "a\n\nb"
