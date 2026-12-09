"""Optional: add a few clearly labelled demo reports so an empty map is not confusing.

    python -m app.seed

Every title starts with "[Demo]". Delete them later with the admin token.
"""
from .db import Base, SessionLocal, engine
from .models import Issue, Vote

DEMO = [
    ("pothole", "[Demo] Pothole on a busy road", 23.3700, 85.3250),
    ("garbage", "[Demo] Garbage pile near a market", 23.3560, 85.3340),
    ("streetlight", "[Demo] Street light not working", 23.3380, 85.3010),
    ("water", "[Demo] Water-logging after rain", 23.3290, 85.3190),
    ("drain", "[Demo] Blocked drain", 23.3470, 85.2900),
]


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for cat, title, lat, lon in DEMO:
            i = Issue(category=cat, title=title, description="Demo data.", lat=lat, lon=lon, reporter="demo")
            db.add(i)
            db.flush()
            db.add(Vote(issue_id=i.id, voter="demo"))
        db.commit()
    print(f"Added {len(DEMO)} demo reports.")


if __name__ == "__main__":
    main()
