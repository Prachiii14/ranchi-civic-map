import csv
import io

import pytest

from app.exporter import FIELDS, issues_to_csv, safe_cell


def row(**kw):
    base = {"id": 1, "created_at": "2026-12-09T10:00:00+00:00", "category": "pothole", "area": "kanke", "title": "Deep pothole",
            "description": "Near the market, two wheelers skid", "lat": 23.43, "lon": 85.32, "status": "open", "upvotes": 3, "has_photo": True}
    base.update(kw)
    return base


def parse(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_header_and_row():
    rows = parse(issues_to_csv([row()], lambda k: "Kanke"))
    assert list(rows[0].keys()) == FIELDS
    assert rows[0]["area"] == "Kanke" and rows[0]["supporters"] == "3" and rows[0]["has_photo"] == "yes"
    assert rows[0]["not_fixed_votes"] == "0" and rows[0]["official_response"] == ""
    r2 = parse(issues_to_csv([row(response={"text": "=cmd", "at": "x"}, not_fixed=2)]))[0]
    assert r2["official_response"] == "'=cmd" and r2["not_fixed_votes"] == "2"
    assert rows[0]["map_link"].startswith("https://www.openstreetmap.org/?mlat=23.43")


@pytest.mark.parametrize("bad", ["=HYPERLINK(\"http://x\")", "+1+1", "-2", "@SUM(A1)", "\tcmd"])
def test_formula_cells_are_neutralised(bad):
    assert safe_cell(bad) == "'" + bad
    assert parse(issues_to_csv([row(title=bad)]))[0]["title"] == "'" + bad


def test_normal_text_unchanged_and_commas_quotes_newlines_survive():
    tricky = 'He said "stop", then\nleft'
    out = parse(issues_to_csv([row(description=tricky)]))
    assert out[0]["description"] == tricky
    assert safe_cell(None) == "" and safe_cell("Pothole") == "Pothole"


def test_hindi_text_roundtrips():
    assert parse(issues_to_csv([row(title="गहरा गड्ढा")]))[0]["title"] == "गहरा गड्ढा"


def test_empty_list_gives_header_only():
    assert parse(issues_to_csv([])) == []
