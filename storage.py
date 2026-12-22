"""Postgres (Neon) storage for the API's rate limits, its log of unanswered questions and every question asked.

Used when DATABASE_URL is set, as on Vercel: each request may run in a different instance,
so limits kept in memory would not hold. Without DATABASE_URL (local runs) the API keeps its
limits in memory and the log goes to data/log.jsonl.
"""

import hashlib
import hmac
import os

import psycopg
from psycopg.types.json import Jsonb

# Any fixed numbers: they serialise the limit check, so concurrent requests cannot pass the cap
# together, and the table creation.
LIMITS_LOCK = 734_201
SCHEMA_LOCK = 734_202

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS assistant_requests (
        id bigserial PRIMARY KEY,
        visitor text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX IF NOT EXISTS assistant_requests_created_at ON assistant_requests (created_at)",
    """CREATE TABLE IF NOT EXISTS assistant_log (
        id bigserial PRIMARY KEY,
        kind text NOT NULL,
        payload jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE IF NOT EXISTS assistant_questions (
        id bigserial PRIMARY KEY,
        visitor text NOT NULL,
        country text,
        city text,
        question text NOT NULL,
        kind text NOT NULL,
        answer text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
]

_schema_ready = False


def enabled() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def _connect() -> psycopg.Connection:
    global _schema_ready
    # prepare_threshold=None: Neon's pooled connection string goes through PgBouncer, which does not keep prepared statements.
    conn = psycopg.connect(os.environ["DATABASE_URL"], prepare_threshold=None, connect_timeout=10)
    if not _schema_ready:
        # CREATE ... IF NOT EXISTS is not safe when two new instances start at once, hence the lock.
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK,))
            for statement in SCHEMA:
                conn.execute(statement)
        _schema_ready = True
    return conn


def visitor_id(ip: str) -> str:
    """A keyed hash of the visitor's IP address, so the address itself is never stored."""
    key = os.getenv("VISITOR_SALT") or os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY") or ""
    return hmac.new(key.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def check_and_count(visitor: str, daily_limit: int, per_minute: int, per_visitor_day: int) -> str | None:
    """Returns an error code, or None and counts the request. Days are UTC days."""
    with _connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LIMITS_LOCK,))
        conn.execute("DELETE FROM assistant_requests WHERE created_at < now() - interval '2 days'")
        total, visitor_day, visitor_minute = conn.execute(
            """SELECT count(*),
                      count(*) FILTER (WHERE visitor = %(v)s),
                      count(*) FILTER (WHERE visitor = %(v)s AND created_at > now() - interval '60 seconds')
               FROM assistant_requests
               WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'""",
            {"v": visitor},
        ).fetchone()
        if total >= daily_limit:
            return "daily_limit_reached"
        if visitor_minute >= per_minute or visitor_day >= per_visitor_day:
            return "rate_limited"
        conn.execute("INSERT INTO assistant_requests (visitor) VALUES (%s)", (visitor,))
    return None


def log(kind: str, payload: dict) -> None:
    with _connect() as conn:
        conn.execute("INSERT INTO assistant_log (kind, payload) VALUES (%s, %s)", (kind, Jsonb(payload)))


def save_question(entry: dict) -> None:
    """One row per answered question. Kept until deleted by hand, unlike assistant_requests."""
    with _connect() as conn:
        conn.execute(
            """INSERT INTO assistant_questions (visitor, country, city, question, kind, answer)
               VALUES (%(visitor)s, %(country)s, %(city)s, %(question)s, %(kind)s, %(answer)s)""",
            entry,
        )
