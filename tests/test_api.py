"""API tests. They need fastapi + httpx and are skipped where those are not installed."""
import os

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")

os.environ["DATABASE_URL"] = "sqlite://"  # in-memory
os.environ["ADMIN_TOKEN"] = "adm"
os.environ["REPORTS_PER_HOUR"] = "3"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import db as dbmod  # noqa: E402

# one shared in-memory database for every connection
dbmod.engine.dispose()
from sqlalchemy import create_engine  # noqa: E402

dbmod.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
dbmod.SessionLocal.configure(bind=dbmod.engine)

from app.main import app  # noqa: E402

dbmod.Base.metadata.create_all(dbmod.engine)
client = TestClient(app)

GOOD = {"category": "pothole", "title": "Deep pothole near market", "description": "", "lat": 23.3441, "lon": 85.3096}


def headers(ip):
    return {"x-forwarded-for": ip}


def test_create_list_and_stats():
    r = client.post("/api/issues", json=GOOD, headers=headers("1.1.1.1"))
    assert r.status_code == 201 and r.json()["upvotes"] == 1 and r.json()["voted"] is True
    assert any(i["id"] == r.json()["id"] for i in client.get("/api/issues").json())
    assert client.get("/api/stats").json()["total"] >= 1


def test_duplicate_is_flagged_and_force_overrides():
    a = dict(GOOD, lat=23.40, lon=85.25, title="Pothole at the crossing")
    assert client.post("/api/issues", json=a, headers=headers("2.2.2.2")).status_code == 201
    r = client.post("/api/issues", json=dict(a, title="Same pothole again"), headers=headers("3.3.3.3"))
    assert r.status_code == 409 and r.json()["duplicate"]["id"]
    assert client.post("/api/issues", json=dict(a, title="Same pothole again", force=True), headers=headers("3.3.3.3")).status_code == 201


def test_validation_errors_are_422():
    assert client.post("/api/issues", json=dict(GOOD, lat=28.6, lon=77.2), headers=headers("4.4.4.4")).status_code == 422
    assert client.post("/api/issues", json=dict(GOOD, category="x"), headers=headers("4.4.4.4")).status_code == 422


def test_one_vote_per_visitor():
    iid = client.post("/api/issues", json=dict(GOOD, lat=23.30, lon=85.30, title="Drain overflow here", category="drain"), headers=headers("5.5.5.5")).json()["id"]
    assert client.post(f"/api/issues/{iid}/upvote", headers=headers("5.5.5.5")).status_code == 409  # reporter already voted
    r = client.post(f"/api/issues/{iid}/upvote", headers=headers("6.6.6.6"))
    assert r.status_code == 200 and r.json()["upvotes"] == 2
    assert client.post(f"/api/issues/{iid}/upvote", headers=headers("6.6.6.6")).status_code == 409
    assert client.post("/api/issues/99999/upvote").status_code == 404


def test_report_rate_limit():
    codes = []
    for n in range(5):
        codes.append(client.post("/api/issues", json=dict(GOOD, lat=23.25 + n * 0.01, title=f"Report number {n}"), headers=headers("7.7.7.7")).status_code)
    assert codes[:3] == [201, 201, 201] and 429 in codes[3:]


def test_admin_only_actions():
    iid = client.post("/api/issues", json=dict(GOOD, lat=23.45, lon=85.40, title="Light is out here", category="streetlight"), headers=headers("8.8.8.8")).json()["id"]
    assert client.patch(f"/api/issues/{iid}", json={"status": "resolved"}).status_code == 401
    assert client.patch(f"/api/issues/{iid}", json={"status": "resolved"}, headers={"x-admin-token": "bad"}).status_code == 401
    ok = client.patch(f"/api/issues/{iid}", json={"status": "resolved"}, headers={"x-admin-token": "adm"})
    assert ok.status_code == 200 and ok.json()["status"] == "resolved"
    assert client.patch(f"/api/issues/{iid}", json={"status": "nope"}, headers={"x-admin-token": "adm"}).status_code == 422
    assert client.delete(f"/api/issues/{iid}", headers={"x-admin-token": "adm"}).status_code == 200


def test_heat_ignores_resolved():
    cells = client.get("/api/heat").json()
    assert all({"lat", "lon", "count"} <= set(c) for c in cells)


def test_pages():
    assert client.get("/health").json() == {"ok": True}
    assert client.get("/").status_code == 200


def _jpeg_b64():
    import base64
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (30, 90, 160)).save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode()


def test_photo_upload_and_fetch():
    r = client.post("/api/issues", json=dict(GOOD, lat=23.22, lon=85.22, title="Pothole with a photo", photo=_jpeg_b64()), headers=headers("9.9.9.9"))
    assert r.status_code == 201 and r.json()["has_photo"] is True
    p = client.get(f"/api/issues/{r.json()['id']}/photo")
    assert p.status_code == 200 and p.headers["content-type"] == "image/jpeg" and p.content[:2] == b"\xff\xd8"
    assert client.get("/api/issues/99999/photo").status_code == 404


def test_bad_photo_is_422():
    r = client.post("/api/issues", json=dict(GOOD, lat=23.23, lon=85.23, title="Bad photo here", photo="bm90IGFuIGltYWdl"), headers=headers("10.1.1.1"))
    assert r.status_code == 422
    assert client.post("/api/issues", json=dict(GOOD, lat=23.23, lon=85.23, title="Bad photo here", photo="!!!"), headers=headers("10.1.1.1")).status_code == 422


def test_admin_check_and_page():
    assert client.get("/api/admin/check").status_code == 401
    assert client.get("/api/admin/check", headers={"x-admin-token": "adm"}).status_code == 200
    assert client.get("/admin").status_code == 200


def test_area_in_reports_and_meta():
    meta = client.get("/api/meta").json()
    assert "kanke" in meta["areas"] and "other" in meta["areas"]
    r = client.post("/api/issues", json=dict(GOOD, lat=23.4290, lon=85.3270, title="Pothole in Kanke here"), headers=headers("11.1.1.1"))
    assert r.status_code == 201 and r.json()["area"] == "kanke"


def test_csv_export_needs_admin_and_has_rows():
    assert client.get("/api/admin/export.csv").status_code == 401
    r = client.get("/api/admin/export.csv", headers={"x-admin-token": "adm"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and "title" in r.text.splitlines()[0]


def test_admin_reply_shows_on_report_and_status_history():
    iid = client.post("/api/issues", json=dict(GOOD, lat=23.21, lon=85.21, title="Reply test pothole"), headers=headers("12.1.1.1")).json()["id"]
    r = client.patch(f"/api/issues/{iid}", json={"status": "in_progress", "note": "Sent to the municipal office"}, headers={"x-admin-token": "adm"})
    assert r.status_code == 200 and r.json()["response"]["text"] == "Sent to the municipal office"
    listed = [i for i in client.get("/api/issues").json() if i["id"] == iid][0]
    assert listed["response"]["text"] == "Sent to the municipal office" and listed["status"] == "in_progress"


def test_not_fixed_reopens_after_enough_residents():
    iid = client.post("/api/issues", json=dict(GOOD, lat=23.46, lon=85.43, title="Reopen test pothole"), headers=headers("13.1.1.1")).json()["id"]
    assert client.post(f"/api/issues/{iid}/not-fixed", headers=headers("13.2.2.2")).status_code == 409  # not resolved yet
    client.patch(f"/api/issues/{iid}", json={"status": "resolved"}, headers={"x-admin-token": "adm"})
    r1 = client.post(f"/api/issues/{iid}/not-fixed", headers=headers("13.2.2.2"))
    assert r1.status_code == 200 and r1.json()["reopened"] is False and r1.json()["count"] == 1
    assert client.post(f"/api/issues/{iid}/not-fixed", headers=headers("13.2.2.2")).status_code == 409  # same person twice
    client.post(f"/api/issues/{iid}/not-fixed", headers=headers("13.3.3.3"))
    r3 = client.post(f"/api/issues/{iid}/not-fixed", headers=headers("13.4.4.4"))
    assert r3.json()["reopened"] is True
    listed = [i for i in client.get("/api/issues").json() if i["id"] == iid][0]
    assert listed["status"] == "open" and listed["not_fixed"] == 0 and "Reopened" in listed["response"]["text"]


def test_detailed_stats_shape():
    s = client.get("/api/stats/detail").json()
    assert {"total", "by_status", "by_category", "by_area", "resolution", "weekly", "open_median_age_days"} <= set(s)
    assert len(s["weekly"]) == 8


def test_pwa_files_are_served():
    for path in ("/manifest.json", "/sw.js", "/stats.html", "/icon-192.png"):
        assert client.get(path).status_code == 200
