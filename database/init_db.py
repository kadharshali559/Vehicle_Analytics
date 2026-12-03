"""Initialize the PostgreSQL database and apply schema.sql."""

import sys
from pathlib import Path

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import settings  # noqa: E402


def ensure_database_exists() -> None:
    """Create the target database if it does not already exist."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database="postgres",
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (settings.DB_NAME,),
            )
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(f'CREATE DATABASE "{settings.DB_NAME}"')
                print(f"Created database '{settings.DB_NAME}'.")
            else:
                print(f"Database '{settings.DB_NAME}' already exists.")
    finally:
        conn.close()


def apply_schema() -> None:
    """Execute database/schema.sql against the target database."""
    schema_path = BASE_DIR / "database" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
    )
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(schema_sql)
        print("Applied schema.sql successfully.")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        ensure_database_exists()
        apply_schema()
    except Exception as exc:
        print(f"Database initialization failed: {exc}")
        sys.exit(1)
