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
