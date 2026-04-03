import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


DEFAULT_SQLITE_URL = "sqlite:///./medical.db"
ALLOW_SQLITE_FALLBACK = os.getenv("ALLOW_SQLITE_FALLBACK", "0") == "1"
ENV_DATABASE_URL = os.getenv("DATABASE_URL")

if ENV_DATABASE_URL:
    SQLALCHEMY_DATABASE_URL = ENV_DATABASE_URL
elif ALLOW_SQLITE_FALLBACK:
    SQLALCHEMY_DATABASE_URL = DEFAULT_SQLITE_URL
else:
    raise RuntimeError(
        "DATABASE_URL is not set. To avoid silently writing to SQLite, "
        "this project now requires an explicit MySQL connection string. "
        "If you really want SQLite for a local fallback, set ALLOW_SQLITE_FALLBACK=1."
    )

engine_kwargs = {"pool_pre_ping": True}
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(SQLALCHEMY_DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
