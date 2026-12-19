import os

from dotenv import load_dotenv
from sqlalchemy import URL

load_dotenv()

POSTGRES_URL = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg",
    username=os.getenv("POSTGRES_USER", "ticketing"),
    password=os.getenv("POSTGRES_PASSWORD", "ticketing_local"),
    host=os.getenv("POSTGRES_HOST", "localhost"),
    port=int(os.getenv("POSTGRES_PORT", "5432")),
    database=os.getenv("POSTGRES_DB", "ticketing"),
)
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "ticketing")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
EVENT_CACHE_TTL = int(os.getenv("EVENT_CACHE_TTL", "60"))
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() in {"true", "1"}
DEMO_SECRET = "local-demo-secret-change-before-sharing"
AUTH_SECRET = os.getenv("AUTH_SECRET", DEMO_SECRET)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "none")
SMTP_FROM = os.getenv("SMTP_FROM", "tickets@example.test")
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

if EVENT_CACHE_TTL <= 0:
    raise ValueError("EVENT_CACHE_TTL must be positive")
if not DEMO_MODE and (AUTH_SECRET == DEMO_SECRET or len(AUTH_SECRET) < 32):
    raise ValueError("Set a unique AUTH_SECRET of at least 32 characters outside demo mode")
if SMTP_SECURITY not in {"none", "starttls", "tls"}:
    raise ValueError("SMTP_SECURITY must be none, starttls, or tls")
