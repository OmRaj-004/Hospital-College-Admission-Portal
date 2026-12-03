from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from config import Config


def get_dsn() -> str:
    """Build PostgreSQL connection string from Config."""
    return (
        f"host={Config.DB_HOST} "
        f"port={Config.DB_PORT} "
        f"dbname={Config.DB_NAME} "
        f"user={Config.DB_USER} "
        f"password={Config.DB_PASSWORD}"
    )


@contextmanager
def get_connection():
    """Yield a PostgreSQL connection with dict_row factory and automatic commit/rollback."""
    conn = psycopg.connect(get_dsn(), row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_all(sql: str, params=None):
    """Execute a SELECT query and return all matching rows as dicts."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


def query_one(sql: str, params=None):
    """Execute a SELECT query and return a single row as dict or None."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchone()


def execute(sql: str, params=None, returning: bool = False):
    """Execute an INSERT/UPDATE/DELETE statement. Optionally return the first row."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            if returning:
                return cur.fetchone()
            return cur.rowcount


def audit_log(actor_id, action: str, record_type: str, record_id, details: str):
    """Write an audit log entry without breaking the main request flow."""
    try:
        execute(
            """
            INSERT INTO audit_logs (actor_id, action, record_type, record_id, details)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (actor_id, action, record_type, record_id, details),
        )
    except Exception as exc:
        print(f"Audit log error: {exc}")
