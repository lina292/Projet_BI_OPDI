"""Read-only DuckDB access layer with TTL caching for analytical queries."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

import duckdb

from backend.config import get_config

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, Any]] = {}


def get_connection() -> duckdb.DuckDBPyConnection:
    """Open a read-only connection to the local DuckDB warehouse."""
    cfg = get_config()
    if not cfg.duckdb_path.exists():
        raise FileNotFoundError(f"DuckDB warehouse not found: {cfg.duckdb_path}")
    return duckdb.connect(str(cfg.duckdb_path), read_only=True)


def query_all(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    """Execute a parameterized read-only SQL query and return list of dicts."""
    con = get_connection()
    try:
        cur = con.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return [dict(zip(cols, row)) for row in rows]
    finally:
        con.close()


def query_one(sql: str, params: list[Any] | None = None) -> dict[str, Any]:
    """Execute a parameterized read-only SQL query and return the first row as dict."""
    rows = query_all(sql, params)
    return rows[0] if rows else {}


def cached(key: str, ttl_seconds: int, loader: Callable[[], Any]) -> Any:
    """Thread-safe in-memory TTL cache for expensive analytical aggregations."""
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry is not None and (now - entry[0]) < ttl_seconds:
            return entry[1]
    value = loader()
    with _CACHE_LOCK:
        _CACHE[key] = (time.monotonic(), value)
    return value
