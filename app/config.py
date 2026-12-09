import os

try:  # read a local .env file if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./civic.db")
    # Render and Supabase give postgres:// ; SQLAlchemy needs the driver name
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _db_url()
# Used to hash visitors. Change it in production. Never commit the real value.
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
# Leave empty to switch the admin actions off completely.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
REPORTS_PER_HOUR = int(os.getenv("REPORTS_PER_HOUR", "5"))
VOTES_PER_HOUR = int(os.getenv("VOTES_PER_HOUR", "60"))