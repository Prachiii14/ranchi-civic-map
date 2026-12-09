from __future__ import annotations

import base64
import binascii
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .db import Base, engine, get_db
from .analytics import summarise
from .areas import area_key, area_names
from .exporter import issues_to_csv
from .geo import RANCHI_BBOX, RANCHI_CENTER, find_duplicate, grid_cells
from .models import Issue, Photo, Reopen, Update, Vote
from .mailer import build_alert, send_message, send_via_resend
from .photo import MESSAGE as PHOTO_ERROR, process_photo
from .schemas import ReportIn, StatusIn
from .security import admin_ok, client_ip, visitor_hash
from .validate import CATEGORIES, STATUSES, clean_text, validate_report

Base.metadata.create_all(engine)

app = FastAPI(title="Ranchi Civic Issue Map", docs_url=None, redoc_url=None)


def me(request: Request) -> str:
    ip = client_ip({k.lower(): v for k, v in request.headers.items()}, request.client.host if request.client else None)
    return visitor_hash(config.SECRET_KEY, ip)


def require_admin(x_admin_token: str | None = Header(default=None)):
    if not admin_ok(config.ADMIN_TOKEN, x_admin_token):
        raise HTTPException(401, "Admin token missing or wrong.")


def build_ctx(db: Session, who: str | None) -> dict:
    """Everything the report cards need besides the report itself, fetched in a few small queries."""
    voted = set(db.scalars(select(Vote.issue_id).where(Vote.voter == who)).all()) if who else set()
    my_reopens = set(db.scalars(select(Reopen.issue_id).where(Reopen.voter == who)).all()) if who else set()
    reopen_counts = dict(db.execute(select(Reopen.issue_id, func.count()).group_by(Reopen.issue_id)).all())
    photos = set(db.scalars(select(Photo.issue_id)).all())
    responses: dict[int, dict] = {}
    for u in db.scalars(select(Update).where(Update.note != "").order_by(Update.id)).all():  # later notes replace earlier ones
        responses[u.issue_id] = {"text": u.note, "at": u.created_at.isoformat() if u.created_at else None}
    return {"who": who, "voted": voted, "my_reopens": my_reopens, "reopen_counts": reopen_counts, "photos": photos, "responses": responses}


def out(i: Issue, ctx: dict) -> dict:
    return {
        "id": i.id,
        "category": i.category,
        "title": i.title,
        "description": i.description,
        "lat": i.lat,
        "lon": i.lon,
        "status": i.status,
        "upvotes": i.upvotes,
        "created_at": i.created_at.isoformat() if i.created_at else None,
        "voted": i.id in ctx["voted"],
        "mine": bool(ctx["who"] and i.reporter == ctx["who"]),
        "area": area_key(i.lat, i.lon),
        "has_photo": i.id in ctx["photos"],
        "response": ctx["responses"].get(i.id),
        "not_fixed": ctx["reopen_counts"].get(i.id, 0),
        "not_fixed_by_me": i.id in ctx["my_reopens"],
        "reopen_needed": config.REOPEN_THRESHOLD,
    }


def since_hour() -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=1)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    return {
        "categories": CATEGORIES,
        "statuses": STATUSES,
        "bbox": RANCHI_BBOX,
        "areas": area_names(),
        "center": RANCHI_CENTER,
    }


@app.get("/api/issues")
def list_issues(
    request: Request,
    category: str | None = None,
    status: str | None = None,
    limit: int = Query(500, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    q = select(Issue).order_by(Issue.created_at.desc()).limit(limit)
    if category:
        q = q.where(Issue.category == category)
    if status:
        q = q.where(Issue.status == status)
    who = me(request)
    rows = db.scalars(q).all()
    ctx = build_ctx(db, who)
    return [out(i, ctx) for i in rows]


@app.post("/api/issues")
def create_issue(body: ReportIn, request: Request, db: Session = Depends(get_db)):
    try:
        clean = validate_report(body.model_dump())
    except ValueError as e:
        raise HTTPException(422, str(e))

    photo_bytes = None
    if body.photo:
        try:
            photo_bytes = process_photo(base64.b64decode(body.photo, validate=True))
        except (binascii.Error, ValueError):
            raise HTTPException(422, PHOTO_ERROR)

    who = me(request)
    recent = db.scalar(select(func.count()).select_from(Issue).where(Issue.reporter == who, Issue.created_at > since_hour()))
    if recent >= config.REPORTS_PER_HOUR:
        raise HTTPException(429, "You have sent several reports in the last hour. Please try again later.")

    if not body.force:
        near = db.scalars(
            select(Issue).where(Issue.category == clean["category"], Issue.status != "resolved")
        ).all()
        dup = find_duplicate(
            clean["lat"],
            clean["lon"],
            clean["category"],
            [{"id": i.id, "lat": i.lat, "lon": i.lon, "category": i.category, "status": i.status, "created_at": i.created_at, "title": i.title} for i in near],
        )
        if dup:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": "A similar report is already within about %d m of this spot." % dup["distance_m"],
                    "duplicate": {"id": dup["id"], "title": dup["title"], "distance_m": dup["distance_m"]},
                },
            )

    issue = Issue(**clean, reporter=who)
    db.add(issue)
    db.flush()
    db.add(Vote(issue_id=issue.id, voter=who))  # the reporter counts as the first vote
    if photo_bytes:
        db.add(Photo(issue_id=issue.id, data=photo_bytes))
    db.commit()

    alert = None
    if config.ALERT_TO and (config.RESEND_API_KEY or config.SMTP_HOST):
        last_hour = db.scalar(select(func.count()).select_from(Issue).where(Issue.created_at > since_hour()))
        if last_hour <= config.ALERT_MAX_PER_HOUR:  # a flood of reports must not become a flood of mail
            names = area_names()
            msg = build_alert(
                {"id": issue.id, "title": issue.title, "description": issue.description, "lat": issue.lat, "lon": issue.lon, "has_photo": bool(photo_bytes)},
                names[area_key(issue.lat, issue.lon)]["en"],
                CATEGORIES[issue.category],
                config.SITE_URL or str(request.base_url),
                config.ALERT_TO,
                config.MAIL_FROM or config.SMTP_USER or "onboarding@resend.dev",
            )
            if config.RESEND_API_KEY:
                alert = BackgroundTask(send_via_resend, msg, config.RESEND_API_KEY)
            else:
                alert = BackgroundTask(send_message, msg, config.SMTP_HOST, config.SMTP_PORT, config.SMTP_USER, config.SMTP_PASSWORD)
    return JSONResponse(status_code=201, content=out(issue, build_ctx(db, who)), background=alert)


@app.post("/api/issues/{issue_id}/upvote")
def upvote(issue_id: int, request: Request, db: Session = Depends(get_db)):
    issue = db.get(Issue, issue_id)
    if not issue:
        raise HTTPException(404, "Report not found.")
    who = me(request)
    recent = db.scalar(select(func.count()).select_from(Vote).where(Vote.voter == who, Vote.created_at > since_hour()))
    if recent >= config.VOTES_PER_HOUR:
        raise HTTPException(429, "Too many votes in the last hour.")
    try:
        db.add(Vote(issue_id=issue_id, voter=who))
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You have already supported this report.")
    # count from the table so two simultaneous votes cannot be lost
    issue.upvotes = db.scalar(select(func.count()).select_from(Vote).where(Vote.issue_id == issue_id))
    db.commit()
    return {"id": issue_id, "upvotes": issue.upvotes, "voted": True}


@app.post("/api/issues/{issue_id}/not-fixed")
def not_fixed(issue_id: int, request: Request, db: Session = Depends(get_db)):
    """A resident says a resolved report is still a problem. Enough of them reopen it."""
    issue = db.get(Issue, issue_id)
    if not issue:
        raise HTTPException(404, "Report not found.")
    if issue.status != "resolved":
        raise HTTPException(409, "Only resolved reports can be marked as not fixed.")
    who = me(request)
    recent = db.scalar(select(func.count()).select_from(Reopen).where(Reopen.voter == who, Reopen.created_at > since_hour()))
    if recent >= config.VOTES_PER_HOUR:
        raise HTTPException(429, "Too many votes in the last hour.")
    try:
        db.add(Reopen(issue_id=issue_id, voter=who))
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You have already said this is not fixed.")
    count = db.scalar(select(func.count()).select_from(Reopen).where(Reopen.issue_id == issue_id))
    reopened = count >= config.REOPEN_THRESHOLD
    if reopened:
        issue.status = "open"
        db.add(Update(issue_id=issue_id, status="open", note="Reopened: several residents report that the problem is still not fixed."))
        db.execute(delete(Reopen).where(Reopen.issue_id == issue_id))  # a fresh cycle starts
    db.commit()
    return {"id": issue_id, "reopened": reopened, "count": 0 if reopened else count, "needed": config.REOPEN_THRESHOLD}


@app.get("/api/issues/{issue_id}/photo")
def photo(issue_id: int, db: Session = Depends(get_db)):
    row = db.scalar(select(Photo).where(Photo.issue_id == issue_id))
    if not row:
        raise HTTPException(404, "No photo.")
    return Response(row.data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"})


@app.get("/api/heat")
def heat(db: Session = Depends(get_db)):
    rows = db.execute(select(Issue.lat, Issue.lon, Issue.upvotes).where(Issue.status != "resolved")).all()
    return grid_cells([{"lat": r.lat, "lon": r.lon, "weight": min(r.upvotes, 5)} for r in rows])


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    by_cat = dict(db.execute(select(Issue.category, func.count()).group_by(Issue.category)).all())
    by_status = dict(db.execute(select(Issue.status, func.count()).group_by(Issue.status)).all())
    return {
        "total": sum(by_status.values()),
        "by_category": {k: by_cat.get(k, 0) for k in CATEGORIES},
        "by_status": {k: by_status.get(k, 0) for k in STATUSES},
    }


@app.get("/api/stats/detail")
def stats_detail(db: Session = Depends(get_db)):
    rows = db.scalars(select(Issue)).all()
    done = {}
    for u in db.scalars(select(Update).where(Update.status == "resolved").order_by(Update.id)).all():
        done[u.issue_id] = u.created_at  # the latest time it was marked resolved
    return summarise(
        [{"id": i.id, "category": i.category, "status": i.status, "created_at": i.created_at, "area": area_key(i.lat, i.lon)} for i in rows],
        done,
    )


@app.get("/api/admin/export.csv", dependencies=[Depends(require_admin)])
def export_csv(db: Session = Depends(get_db)):
    rows = db.scalars(select(Issue).order_by(Issue.id)).all()
    ctx = build_ctx(db, None)
    names = area_names()
    data = [out(i, ctx) for i in rows]
    text = issues_to_csv(data, lambda k: names.get(k, {}).get("en", k))
    return Response(
        "\ufeff" + text,  # BOM so Excel shows Hindi text correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ranchi-civic-reports.csv"', "Cache-Control": "no-store"},
    )


@app.get("/api/admin/check", dependencies=[Depends(require_admin)])
def admin_check():
    return JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})


@app.patch("/api/issues/{issue_id}", dependencies=[Depends(require_admin)])
def set_status(issue_id: int, body: StatusIn, db: Session = Depends(get_db)):
    if body.status not in STATUSES:
        raise HTTPException(422, "Status must be one of: " + ", ".join(STATUSES))
    issue = db.get(Issue, issue_id)
    if not issue:
        raise HTTPException(404, "Report not found.")
    note = clean_text(body.note, 600)
    if body.status != issue.status or note:
        db.add(Update(issue_id=issue_id, status=body.status, note=note))
    issue.status = body.status
    if body.status != "resolved":
        db.execute(delete(Reopen).where(Reopen.issue_id == issue_id))
    db.commit()
    return out(issue, build_ctx(db, None))


@app.delete("/api/issues/{issue_id}", dependencies=[Depends(require_admin)])
def delete_issue(issue_id: int, db: Session = Depends(get_db)):
    if not db.get(Issue, issue_id):
        raise HTTPException(404, "Report not found.")
    db.execute(delete(Vote).where(Vote.issue_id == issue_id))
    db.execute(delete(Photo).where(Photo.issue_id == issue_id))
    db.execute(delete(Update).where(Update.issue_id == issue_id))
    db.execute(delete(Reopen).where(Reopen.issue_id == issue_id))
    db.execute(delete(Issue).where(Issue.id == issue_id))
    db.commit()
    return {"deleted": issue_id}


STATIC = Path(__file__).resolve().parent.parent / "static"


@app.get("/admin", include_in_schema=False)
def admin_page():
    return FileResponse(STATIC / "admin.html", headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
