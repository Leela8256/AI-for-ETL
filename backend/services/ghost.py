"""Ghost PostgreSQL client (agent database)."""
from __future__ import annotations

import os
import re
from typing import Iterable

import psycopg2
from psycopg2.extras import execute_values


def _dsn() -> str:
    url = os.getenv("GHOST_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "GHOST_DATABASE_URL is not set. Run `ghost create --json` and paste "
            "the connection string into .env."
        )
    return url


def get_conn():
    return psycopg2.connect(_dsn())


_IDENT = re.compile(r"[^a-zA-Z0-9_]")


def safe_ident(name: str) -> str:
    """Sanitize a string for use as a Postgres identifier (no quoting needed)."""
    cleaned = _IDENT.sub("_", name).lower().strip("_")
    return cleaned or "col"


def load_data(table_name: str, rows: list[dict]) -> int:
    """Create the table if needed and replace its contents with `rows`."""
    if not rows:
        return 0

    table = safe_ident(table_name)
    columns = [safe_ident(c) for c in rows[0].keys()]
    original_cols = list(rows[0].keys())
    col_defs = ", ".join(f'"{c}" TEXT' for c in columns)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({col_defs})')
        # Ensure columns exist (schema drift tolerance).
        for c in columns:
            cur.execute(
                f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS "{c}" TEXT'
            )
        cur.execute(f'TRUNCATE TABLE "{table}"')

        tuples = [
            tuple("" if r.get(oc) is None else str(r.get(oc)) for oc in original_cols)
            for r in rows
        ]
        quoted_cols = ", ".join('"' + c + '"' for c in columns)
        execute_values(
            cur,
            f'INSERT INTO "{table}" ({quoted_cols}) VALUES %s',
            tuples,
        )
    return len(tuples)


def run_query(sql: str) -> list[tuple]:
    """Run a query and return rows as list of tuples (no column names)."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql)
        try:
            return cur.fetchall()
        except psycopg2.ProgrammingError:
            return []


def run_query_with_columns(sql: str) -> dict:
    """Run a query and return both column names and rows as dicts.
    
    Returns: {"columns": ["col1", "col2", ...], "rows": [[val, val], ...]}
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql)
        try:
            columns = [desc[0] for desc in cur.description] if cur.description else []
            rows = cur.fetchall()
            return {
                "columns": columns,
                "rows": [list(r) for r in rows],
            }
        except psycopg2.ProgrammingError:
            return {"columns": [], "rows": []}


def run_queries(sqls: Iterable[str]) -> None:
    """Execute a series of statements in a single transaction."""
    with get_conn() as conn, conn.cursor() as cur:
        for s in sqls:
            if s.strip():
                cur.execute(s)


def count_rows(table_name: str) -> int:
    table = safe_ident(table_name)
    rows = run_query(f'SELECT COUNT(*) FROM "{table}"')
    return int(rows[0][0]) if rows else 0


def list_nulls(table_name: str, column: str) -> int:
    table = safe_ident(table_name)
    col = safe_ident(column)
    rows = run_query(
        f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" IS NULL OR "{col}" = \'\''
    )
    return int(rows[0][0]) if rows else 0


def unique_count(table_name: str, column: str) -> tuple[int, int]:
    """Return (distinct_count, total_count) for uniqueness testing."""
    table = safe_ident(table_name)
    col = safe_ident(column)
    rows = run_query(
        f'SELECT COUNT(DISTINCT "{col}"), COUNT(*) FROM "{table}"'
    )
    if not rows:
        return (0, 0)
    return (int(rows[0][0]), int(rows[0][1]))
