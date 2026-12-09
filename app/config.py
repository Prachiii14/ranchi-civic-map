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
# how many residents must say "still not fixed" before a resolved report is reopened
REOPEN_THRESHOLD = int(os.getenv("REOPEN_THRESHOLD", "3"))
REPORTS_PER_HOUR = int(os.getenv("REPORTS_PER_HOUR", "5"))
VOTES_PER_HOUR = int(os.getenv("VOTES_PER_HOUR", "60"))

# ---- optional email alert for new reports (all empty = off) ----
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_TO = os.getenv("ALERT_TO", "")
# HTTPS alternative to SMTP (works on hosts that block SMTP ports, such as Render free). Get a key at resend.com
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
MAIL_FROM = os.getenv("MAIL_FROM", "") or SMTP_USER
SITE_URL = os.getenv("SITE_URL", "")          # e.g. https://ranchi-civic-map.onrender.com
ALERT_MAX_PER_HOUR = int(os.getenv("ALERT_MAX_PER_HOUR", "20"))  # stops a flood of mails
