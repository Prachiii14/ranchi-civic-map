# Ranchi Civic Issue Map

A small web app where people in Ranchi report potholes, water-logging, garbage, broken street lights and blocked drains on a map, and back reports that already exist.

**Stack:** FastAPI, SQLAlchemy 2, SQLite (local) or PostgreSQL (Supabase), Leaflet + OpenStreetMap. The frontend is plain HTML, CSS and JavaScript served by the same app, so there is nothing to build.

## What it does

- Tap the map to drop a pin, pick a type, add a title. Drag the pin to adjust, or use your location.
- Nearby duplicates are caught: a similar open report of the same type within 50 m in the last 14 days makes the app suggest backing it instead.
- One vote per person per report. People are told apart by a salted hash of their IP address; the address itself is never stored.
- Heatmap of unresolved reports (busier places glow more), filters by type and status, live counts.
- Reports outside Ranchi are refused. Links are limited to keep spam out. A visitor can send 5 reports an hour.
- Admin actions (mark in progress / resolved, delete spam) need an `ADMIN_TOKEN`. Leave it empty and they are off.

## Areas, CSV and email alerts

- **Areas:** every report is placed in the nearest of about 17 Ranchi localities (`app/areas.py`) and can be filtered by area. The centre points are approximate and are not official ward boundaries. Edit the list to fix a position or add a locality.
- **CSV:** on `/admin`, "Download CSV" saves every report (with area, status, support count and a map link). Cells that start with `=`, `+`, `-` or `@` get a leading apostrophe so spreadsheets cannot run them as formulas.
- **Email alert:** set `ALERT_TO` plus either `RESEND_API_KEY` or the `SMTP_*` values (see `.env.example`). Mail is sent after the report is saved, a mail failure never breaks a report, and at most `ALERT_MAX_PER_HOUR` (20) alerts go out per hour. Render's free plan blocks SMTP ports, so use Resend there: sign up at resend.com, create an API key, set `RESEND_API_KEY`, and set `ALERT_TO` to the e-mail you signed up with.

## Replies, reopening, statistics, search and install

- **Official reply:** on `/admin`, type a short public reply under a report and press "Save reply", or write it while changing the status. The reply appears on the report card for everyone. Every status change and reply is kept in the `updates` table, which is also how "time to resolve" is measured.
- **"Still not fixed":** residents can press it on a resolved report, once each. When `REOPEN_THRESHOLD` (default 3) different people have done so, the report is reopened and a note says why.
- **Statistics:** `/stats.html` shows reports by type and area, new reports per week, how many are resolved, and the median days to resolve. It shows only totals, nothing personal. Reports resolved before this update have no recorded time, so they are left out of the resolve-time figures.
- **Clusters:** nearby pins merge into a numbered circle when zoomed out.
- **Place search:** the box on the map asks OpenStreetMap's Nominatim service, limited to Ranchi, at most one request a second. The search text is sent to OpenStreetMap.
- **Install on a phone:** the app is a PWA. In Chrome, open the menu and choose "Add to Home screen" (or "Install app"). Only the page files are cached; reports always come from the server.

## Run it on your computer

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows. On Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env          # optional; without it a local SQLite file is used
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. For a few labelled sample reports: `python -m app.seed`.

Tests: `pytest` (the pure-logic tests need nothing extra; the API tests run when fastapi and httpx are installed).

## Mark a report resolved

```bash
curl -X PATCH https://YOUR-APP.onrender.com/api/issues/3 \
  -H "x-admin-token: YOUR_ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"status": "resolved"}'
```

## Deploy on Render with Supabase

1. Push this folder to a GitHub repo.
2. In Supabase: Project Settings, Database, Connection string, **Session pooler** (port 5432). Render's free plan is IPv4 only, so the direct connection will not work.
3. In Render: New, Blueprint, pick the repo. When asked for `DATABASE_URL`, paste the pooler string. `SECRET_KEY` and `ADMIN_TOKEN` are generated for you (see Environment in the dashboard).
4. Tables are created on the first start. In Supabase, turn on Row Level Security for `issues` and `votes`; the app connects as the database owner, so it keeps working.

The free plan sleeps when idle, so the first visit can take 30 to 60 seconds.

## Notes and limits

- Reports are public and anyone can add one. This is a demo of the idea, not an official complaint channel.
- Duplicate checks and the heatmap run in Python over the open reports, which is fine for thousands of rows. For a whole city over years, move them to PostGIS.
