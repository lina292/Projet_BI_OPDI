"""Shared pytest fixtures for the OPDI ETL pipeline tests."""

import sys
from pathlib import Path

import pytest

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="session")
def project_root():
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def settings():
    from configuration.settings import get_settings
    return get_settings()


@pytest.fixture(scope="session")
def duckdb_con():
    """Provide a shared DuckDB in-memory connection for tests."""
    import duckdb
    con = duckdb.connect(":memory:")
    yield con
    con.close()
