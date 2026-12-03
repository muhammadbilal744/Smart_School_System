# database.py - the only file that talks to PostgreSQL
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()   # reads the settings from the .env file


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "school_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        cursor_factory=RealDictCursor,   # rows come back like dictionaries: row["name"]
    )


def query_all(sql, params=None):
    """Run a SELECT and return all rows (a list).
    Always pass user input through params (never join it into the sql text),
    so nobody can inject their own SQL."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        conn.close()


def query_one(sql, params=None):
    """Run a SELECT and return the first row, or None if there is no row."""
    rows = query_all(sql, params)
    return rows[0] if rows else None
