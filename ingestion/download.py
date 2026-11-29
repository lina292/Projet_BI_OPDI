"""URL generation for all OPDI dataset types and OurAirports reference data.

OPDI v002 URL patterns (verified via HTTP HEAD on real endpoints):
- flight_list:    /OPDI/v002/flight_list/flight_list_{YYYYMM}.parquet
- flight_events:  /OPDI/v002/flight_events/flight_events_{start}_{end}.parquet   (10-day windows)
- measurements:   /OPDI/v002/measurements/measurements_{start}_{end}.parquet     (10-day windows)

OurAirports (CSV):
- airports:  https://davidmegginson.github.io/ourairports-data/airports.csv
- runways:   https://davidmegginson.github.io/ourairports-data/runways.csv
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import List


OPDI_BASE = "https://www.eurocontrol.int/performance/data/download/OPDI/v002"
OURAIRPORTS_BASE = "https://davidmegginson.github.io/ourairports-data"


@dataclass
class DownloadTarget:
    """Represents a single file to download."""
    dataset: str          # "flight_list", "flight_events", "measurements", "airports", "runways"
    url: str
    filename: str
    period_label: str     # human-readable, e.g. "2026-09" or "2026-09-27 to 2026-10-07"


# ---------------------------------------------------------------------------
# flight_list — one file per month
# ---------------------------------------------------------------------------
def generate_flight_list_urls(
    start_month: str = "202201",
    end_month: str = "202609",
) -> List[DownloadTarget]:
    """Generate download targets for flight_list files.

    Args:
        start_month: First month as YYYYMM (inclusive).
        end_month:   Last month as YYYYMM (inclusive).

    Returns:
        List of DownloadTarget objects.
    """
    targets: List[DownloadTarget] = []
    y, m = int(start_month[:4]), int(start_month[4:6])
    ey, em = int(end_month[:4]), int(end_month[4:6])

    while (y, m) <= (ey, em):
        ym = f"{y}{m:02d}"
        fname = f"flight_list_{ym}.parquet"
        targets.append(DownloadTarget(
            dataset="flight_list",
            url=f"{OPDI_BASE}/flight_list/{fname}",
            filename=fname,
            period_label=f"{y}-{m:02d}",
        ))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return targets


# ---------------------------------------------------------------------------
# flight_events & measurements — one file per 10-day window
# ---------------------------------------------------------------------------
def _generate_10day_urls(
    dataset: str,
    start_date: str = "20220101",
    end_date: str = "20261007",
) -> List[DownloadTarget]:
    """Generate download targets for 10-day windowed datasets.

    Args:
        dataset:    "flight_events" or "measurements".
        start_date: First window start as YYYYMMDD.
        end_date:   Upper bound date (exclusive — last window start < this).
    """
    targets: List[DownloadTarget] = []
    dt = date(int(start_date[:4]), int(start_date[4:6]), int(start_date[6:8]))
    limit = date(int(end_date[:4]), int(end_date[4:6]), int(end_date[6:8]))

    while dt < limit:
        window_end = dt + timedelta(days=10)
        ds = dt.strftime("%Y%m%d")
        de = window_end.strftime("%Y%m%d")
        fname = f"{dataset}_{ds}_{de}.parquet"
        targets.append(DownloadTarget(
            dataset=dataset,
            url=f"{OPDI_BASE}/{dataset}/{fname}",
            filename=fname,
            period_label=f"{dt.isoformat()} to {window_end.isoformat()}",
        ))
        dt = window_end
    return targets


def generate_event_urls(
    start_date: str = "20220101",
    end_date: str = "20261007",
) -> List[DownloadTarget]:
    """Generate download targets for flight_events files."""
    return _generate_10day_urls("flight_events", start_date, end_date)


def generate_measurement_urls(
    start_date: str = "20220101",
    end_date: str = "20261007",
) -> List[DownloadTarget]:
    """Generate download targets for measurements files."""
    return _generate_10day_urls("measurements", start_date, end_date)


# ---------------------------------------------------------------------------
# OurAirports reference data
# ---------------------------------------------------------------------------
def get_reference_urls() -> List[DownloadTarget]:
    """Return download targets for OurAirports CSV reference files."""
    return [
        DownloadTarget(
            dataset="airports",
            url=f"{OURAIRPORTS_BASE}/airports.csv",
            filename="airports.csv",
            period_label="latest snapshot",
        ),
        DownloadTarget(
            dataset="runways",
            url=f"{OURAIRPORTS_BASE}/runways.csv",
            filename="runways.csv",
            period_label="latest snapshot",
        ),
    ]


# ---------------------------------------------------------------------------
# Convenience: sample set for development (September 2026)
# ---------------------------------------------------------------------------
def get_sample_targets(
    flight_list_month: str = "202609",
    event_window: str = "20260927_20261007",
) -> List[DownloadTarget]:
    """Return the minimal sample set for pipeline development.

    Default: September 2026 flight_list + last 10-day window + reference data.
    """
    start, end = event_window.split("_")
    targets = generate_flight_list_urls(flight_list_month, flight_list_month)
    targets += _generate_10day_urls("flight_events", start, end)
    targets += _generate_10day_urls("measurements", start, end)
    targets += get_reference_urls()
    return targets
