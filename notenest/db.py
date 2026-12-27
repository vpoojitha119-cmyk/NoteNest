"""MySQL database helper module using PyMySQL."""

from pathlib import Path
import pymysql
from pymysql.cursors import DictCursor
from flask import current_app, g


def _connect(include_db: bool = True):
    """Create a new PyMySQL connection."""
    kwargs = {
        "host": current_app.config["DB_HOST"],
        "port": current_app.config["DB_PORT"],
        "user": current_app.config["DB_USER"],
        "password": current_app.config["DB_PASSWORD"],
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": True,
        "connect_timeout": 10,
        "ssl_ca": current_app.config["DB_SSL_CA"],
        "ssl_verify_cert": True,
        "ssl_verify_identity": True,
    }
    if include_db:
        kwargs["database"] = current_app.config["DB_NAME"]
    return pymysql.connect(**kwargs)


def get_db():
    """Return a per-request MySQL connection."""
    conn = g.get("db_conn")
    if conn is None or not conn.open:
        conn = _connect(include_db=True)
        g.db_conn = conn
    return conn


def close_db(e=None):
    """Close the per-request MySQL connection."""
    conn = g.pop("db_conn", None)
    if conn is not None and conn.open:
        conn.close()


def query_all(sql: str, params=()):
    """Execute a SELECT query and return all rows as dicts."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def query_one(sql: str, params=()):
    """Execute a SELECT query and return a single row dict or None."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def execute(sql: str, params=()) -> int:
    """Execute INSERT/UPDATE/DELETE and return lastrowid (or rowcount for updates)."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid if cursor.lastrowid else cursor.rowcount


def execute_rowcount(sql: str, params=()) -> int:
    """Execute INSERT/UPDATE/DELETE and return affected row count."""
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount


def get_subjects_list() -> list[str]:
    """Return sorted distinct subject names from subjects table and existing notes."""
    try:
        rows = query_all(
            "SELECT name FROM subjects "
            "UNION "
            "SELECT DISTINCT subject AS name FROM notes WHERE subject IS NOT NULL AND subject <> '' "
            "ORDER BY name ASC"
        )
        return [r["name"] for r in rows]
    except Exception:
        return []


def init_schema(app):
    """Execute database/schema.sql to initialize database and tables."""
    schema_path = Path(app.root_path).parent / "database" / "schema.sql"
    sql_text = schema_path.read_text(encoding="utf-8")

    # Split statements safely stripping single-line comments
    statements = []
    buffer = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buffer).strip()
            if stmt:
                statements.append(stmt)
            buffer = []

    conn = pymysql.connect(
        host=app.config["DB_HOST"],
        port=app.config["DB_PORT"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        ssl_ca=app.config["DB_SSL_CA"],
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
        database=app.config["DB_NAME"],
    )
    try:
        with conn.cursor() as cursor:
            for stmt in statements:
                cursor.execute(stmt)
    finally:
        conn.close()
