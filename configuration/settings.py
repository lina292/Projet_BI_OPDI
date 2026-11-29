"""Configuration centralisée du pipeline ETL/ELT OPDI."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    """Paramètres d'exécution chargés depuis les variables d'environnement."""

    project_root: Path = PROJECT_ROOT
    data_dir: Path = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))
    log_dir: Path = Path(os.getenv("LOG_DIR", str(PROJECT_ROOT / "logs")))

    opdi_version: str = os.getenv("OPDI_VERSION", "v0.0.2")
    opdi_base_url: str = "https://www.eurocontrol.int/performance/data/download/OPDI/v002"
    ourairports_airports_url: str = (
        "https://davidmegginson.github.io/ourairports-data/airports.csv"
    )
    ourairports_runways_url: str = (
        "https://davidmegginson.github.io/ourairports-data/runways.csv"
    )

    sample_flight_list_month: str = os.getenv("OPDI_SAMPLE_FLIGHT_LIST_MONTH", "202609")
    sample_event_window: str = os.getenv("OPDI_SAMPLE_EVENT_WINDOW", "20260927_20261007")

    http_timeout_seconds: int = int(os.getenv("HTTP_TIMEOUT_SECONDS", "60"))
    http_max_retries: int = int(os.getenv("HTTP_MAX_RETRIES", "4"))
    pyarrow_batch_size: int = int(os.getenv("PYARROW_BATCH_SIZE", "100000"))

    duckdb_memory_limit: str = os.getenv("DUCKDB_MEMORY_LIMIT", "4GB")
    duckdb_threads: int = int(os.getenv("DUCKDB_THREADS", "4"))

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def staging_dir(self) -> Path:
        return self.data_dir / "staging"

    @property
    def cleaned_dir(self) -> Path:
        return self.staging_dir / "cleaned"

    @property
    def normalized_dir(self) -> Path:
        return self.staging_dir / "normalized"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def business_ready_dir(self) -> Path:
        return self.processed_dir / "business_ready"

    @property
    def quality_reports_dir(self) -> Path:
        return self.data_dir / "quality_reports"

    @property
    def manifest_path(self) -> Path:
        return self.raw_dir / "_manifest" / "ingestion_manifest.jsonl"


def get_settings() -> Settings:
    """Retourne les paramètres de configuration et garantit l'existence des dossiers."""
    s = Settings()
    for d in (
        s.raw_dir,
        s.raw_dir / "_manifest",
        s.normalized_dir,
        s.cleaned_dir,
        s.business_ready_dir,
        s.quality_reports_dir,
        s.log_dir,
    ):
        d.mkdir(parents=True, exist_ok=True)
    return s


def configure_logging(name: str = "opdi_etl") -> logging.Logger:
    """Configure la journalisation console et fichier sans duplication de handlers."""
    settings = get_settings()
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    fh = logging.FileHandler(settings.log_dir / "etl_pipeline.log", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(ch)
    logger.addHandler(fh)
    return logger
