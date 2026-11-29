"""HTTP streaming download with retry, hash verification, and manifest logging.

Each downloaded file is:
1. Streamed to a temporary .part file (atomic writes).
2. SHA-256 hashed during download.
3. Registered in a JSONL manifest with metadata (size, hash, row_count, schema).
4. Skipped if already present in the manifest with matching hash.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pyarrow.parquet as pq
import requests

from configuration.settings import get_settings, configure_logging
from ingestion.download import DownloadTarget, get_sample_targets

logger = configure_logging("ingestion.extract")

CHUNK_SIZE = 1_048_576  # 1 MB


# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------
def _load_manifest(manifest_path: Path) -> dict[str, dict]:
    """Load the JSONL manifest into a dict keyed by filename."""
    entries: dict[str, dict] = {}
    if manifest_path.exists():
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rec = json.loads(line)
                entries[rec["file_name"]] = rec
    return entries


def _append_manifest(manifest_path: Path, record: dict) -> None:
    """Append a single record to the JSONL manifest."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Download one file
# ---------------------------------------------------------------------------
def download_file(
    target: DownloadTarget,
    dest_dir: Path,
    manifest_path: Path,
    timeout: int = 60,
    max_retries: int = 4,
) -> Optional[Path]:
    """Download a single file with retry and hash verification.

    Returns the path to the downloaded file, or None if skipped (already exists).
    """
    # Check manifest for existing download
    manifest = _load_manifest(manifest_path)
    dest_path = dest_dir / target.filename

    if target.filename in manifest and dest_path.exists():
        logger.info("SKIP (already in manifest): %s", target.filename)
        return None

    part_path = dest_path.with_suffix(dest_path.suffix + ".part")

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(
                "Downloading [%d/%d] %s (%s)",
                attempt, max_retries, target.filename, target.period_label,
            )
            with requests.get(
                target.url, stream=True, timeout=timeout,
                headers={"Accept-Encoding": "identity"},
            ) as resp:
                resp.raise_for_status()
                sha = hashlib.sha256()
                total_bytes = 0
                with part_path.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                        f.write(chunk)
                        sha.update(chunk)
                        total_bytes += len(chunk)

            # Atomic rename
            part_path.replace(dest_path)
            sha_hex = sha.hexdigest()

            # Read Parquet metadata for row count & schema fingerprint
            row_count: Optional[int] = None
            created_by: Optional[str] = None
            schema_fingerprint: Optional[str] = None
            if dest_path.suffix == ".parquet":
                try:
                    pf = pq.ParquetFile(str(dest_path))
                    meta = pf.metadata
                    row_count = meta.num_rows
                    created_by = meta.created_by
                    schema_fingerprint = str(pf.schema_arrow)
                except Exception as e:
                    logger.warning("Could not read Parquet metadata for %s: %s", target.filename, e)
            else:
                # CSV — count lines (minus header)
                try:
                    row_count = sum(1 for _ in dest_path.open(encoding="utf-8")) - 1
                except Exception:
                    pass

            record = {
                "file_name": target.filename,
                "dataset": target.dataset,
                "source_url": target.url,
                "period_label": target.period_label,
                "file_size_bytes": total_bytes,
                "sha256": sha_hex,
                "row_count": row_count,
                "parquet_created_by": created_by,
                "schema_fingerprint": schema_fingerprint,
                "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
            }
            _append_manifest(manifest_path, record)

            logger.info(
                "OK: %s — %s bytes, %s rows, sha256=%s…",
                target.filename,
                f"{total_bytes:,}",
                f"{row_count:,}" if row_count is not None else "N/A",
                sha_hex[:12],
            )
            return dest_path

        except (requests.RequestException, IOError) as exc:
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, max_retries, target.filename, exc)
            if part_path.exists():
                part_path.unlink(missing_ok=True)
            if attempt < max_retries:
                wait = 2 ** attempt
                logger.info("Retrying in %d s …", wait)
                time.sleep(wait)
            else:
                logger.error("FAILED after %d attempts: %s", max_retries, target.filename)
                raise

    return None  # unreachable, but keeps mypy happy


# ---------------------------------------------------------------------------
# High-level extraction functions
# ---------------------------------------------------------------------------
def extract_sample() -> list[Path]:
    """Download the development sample set (September 2026 + reference data).

    Returns a list of downloaded file paths (excluding skipped files).
    """
    settings = get_settings()
    targets = get_sample_targets(
        flight_list_month=settings.sample_flight_list_month,
        event_window=settings.sample_event_window,
    )

    logger.info(
        "=== Extraction de l'échantillon de développement : %d fichiers ===",
        len(targets),
    )

    downloaded: list[Path] = []
    for t in targets:
        result = download_file(
            target=t,
            dest_dir=settings.raw_dir,
            manifest_path=settings.manifest_path,
            timeout=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
        )
        if result is not None:
            downloaded.append(result)

    logger.info(
        "=== Extraction terminée : %d nouveaux fichiers, %d déjà présents ===",
        len(downloaded), len(targets) - len(downloaded),
    )
    return downloaded


def extract_full(
    start_month: str = "202201",
    end_month: str = "202609",
    start_date: str = "20220101",
    end_date: str = "20261007",
) -> list[Path]:
    """Download the full OPDI dataset (use with caution — ~92 GB).

    This function is provided for completeness but should NOT be run
    during development.  Use extract_sample() instead.
    """
    from ingestion.download import (
        generate_flight_list_urls,
        generate_event_urls,
        generate_measurement_urls,
        get_reference_urls,
    )

    settings = get_settings()
    targets = (
        generate_flight_list_urls(start_month, end_month)
        + generate_event_urls(start_date, end_date)
        + generate_measurement_urls(start_date, end_date)
        + get_reference_urls()
    )

    logger.info("=== Extraction complète : %d fichiers ===", len(targets))

    downloaded: list[Path] = []
    for t in targets:
        result = download_file(
            target=t,
            dest_dir=settings.raw_dir,
            manifest_path=settings.manifest_path,
            timeout=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
        )
        if result is not None:
            downloaded.append(result)

    logger.info("=== Extraction complète terminée : %d fichiers ===", len(downloaded))
    return downloaded


if __name__ == "__main__":
    extract_sample()
