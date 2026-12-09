from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .db import Base, engine, get_db
from .geo import RANCHI_BBOX, RANCHI_CENTER, find_duplicate, grid_cells
from .models import Issue, Vote
from .schemas import ReportIn, StatusIn
from .security import admin_ok, client_ip, visitor_hash
from .validate import CATEGORIES, STATUSES, validate_report

Base.metadata.create_all(engine)

app = FastAPI(title="Ranchi Civic Issue Map", docs_url=None, redoc_url=None)


def me(request: Request) -> str:
    ip = client_ip({k.lower(): v for k, v in request.headers.items()}, request.client.host if request.client else None)
    return visitor_hash(config.SECRET_KEY, ip)


def require_admin(x_admin_token: str | None = Header(default=None)):
    if not admin_ok(config.ADMIN_TOKEN, x_admin_token):
        raise HTTPException(401, "Admin token missing or wrong.")


def out(i: Issue, voted: set[int] | None = None, mine: str | None = None) -> dict:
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
        "voted": bool(voted and i.id in voted),
        "mine": bool(mine and i.reporter == mine),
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
    voted = set(db.scalars(select(Vote.issue_id).where(Vote.voter == who)).all())
    return [out(i, voted, who) for i in rows]


@app.post("/api/issues")
def create_issue(body: ReportIn, request: Request, db: Session = Depends(get_db)):
    try:
        clean = validate_report(body.model_dump())
    except ValueError as e:
        raise HTTPException(422, str(e))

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
    db.commit()
    return JSONResponse(status_code=201, content=out(issue, {issue.id}, who))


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
        raise HTTPException(409, "You have already backed this report.")
    # count from the table so two simultaneous votes cannot be lost
    issue.upvotes = db.scalar(select(func.count()).select_from(Vote).where(Vote.issue_id == issue_id))
    db.commit()
    return {"id": issue_id, "upvotes": issue.upvotes, "voted": True}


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


@app.patch("/api/issues/{issue_id}", dependencies=[Depends(require_admin)])
def set_status(issue_id: int, body: StatusIn, db: Session = Depends(get_db)):
    if body.status not in STATUSES:
        raise HTTPException(422, "Status must be one of: " + ", ".join(STATUSES))
    issue = db.get(Issue, issue_id)
    if not issue:
        raise HTTPException(404, "Report not found.")
    issue.status = body.status
    db.commit()
    return out(issue)


@app.delete("/api/issues/{issue_id}", dependencies=[Depends(require_admin)])
def delete_issue(issue_id: int, db: Session = Depends(get_db)):
    if not db.get(Issue, issue_id):
        raise HTTPException(404, "Report not found.")
    db.execute(delete(Vote).where(Vote.issue_id == issue_id))
    db.execute(delete(Issue).where(Issue.id == issue_id))
    db.commit()
    return {"deleted": issue_id}


STATIC = Path(__file__).resolve().parent.parent / "static"
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
