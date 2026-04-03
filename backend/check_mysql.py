from sqlalchemy import inspect, text

from database import SQLALCHEMY_DATABASE_URL, engine


def main():
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("Current DATABASE_URL points to SQLite. Please switch to MySQL before starting the project.")

    with engine.connect() as conn:
        version = conn.execute(text("SELECT VERSION()")).scalar()
        current_db = conn.execute(text("SELECT DATABASE()")).scalar()

    inspector = inspect(engine)
    tables = inspector.get_table_names()
    required_tables = [
        "sys_users",
        "sys_patients",
        "sys_doctors",
        "biz_consultations",
        "biz_chat_logs",
        "biz_medical_records",
    ]
    missing_tables = [name for name in required_tables if name not in tables]
    if missing_tables:
        raise RuntimeError(
            "MySQL schema is incomplete. Missing tables: "
            + ", ".join(missing_tables)
            + ". Please import mysql_schema.sql first."
        )

    print(f"MySQL version: {version}")
    print(f"Current database: {current_db}")
    print(f"Table count: {len(tables)}")
    for name in tables:
        print(f"- {name}")


if __name__ == "__main__":
    main()
