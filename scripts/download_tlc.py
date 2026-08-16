"""
Download raw NYC TLC source data into data/raw/.

Sources
-------
Yellow taxi trip records : monthly Parquet, one row per completed trip
Taxi zone lookup         : CSV, one row per TLC zone (dimension source)

This script is idempotent: files already on disk are skipped, so it is
safe to re-run when adding months. Nothing here is written to Git —
data/ is gitignored.
"""

from pathlib import Path

import requests
from tqdm import tqdm

# --- Configuration -------------------------------------------------------

TRIP_BASE = "https://d37ci6vzurychx.cloudfront.net/trip-data"
ZONE_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"

# The declared build window. Bronze globs 'yellow_tripdata_2024-*.parquet', so
# ONLY these months feed Silver and Gold. Widening this is a scope decision that
# changes every documented row count — do it deliberately, not by accident.
MONTHS = ["2024-01", "2024-02", "2024-03"]

# Schema-drift evidence, NOT part of the build window.
#
# The TLC added `cbd_congestion_fee` to the yellow files from 2025 onward. ADR-009
# proves the Bronze read survives that using synthetic Parquet fixtures; this file
# proves it against the real thing. It is deliberately outside the 2024 glob so it
# cannot leak into Silver, and tests/test_schema_drift.py skips if it is absent.
DRIFT_MONTHS = ["2025-01"]

OUT = Path("data/raw")


# --- Helpers -------------------------------------------------------------

def download_stream(url: str, dest: Path) -> None:
    """Download a URL to dest, streaming in chunks with a progress bar.

    Streaming avoids holding the whole file in memory — this matters once
    the download list grows beyond a few months.
    """
    if dest.exists():
        print(f"skip   {dest.name}")
        return

    response = requests.get(url, stream=True, timeout=60)
    response.raise_for_status()  # turn a 404/500 into a loud failure

    total = int(response.headers.get("content-length", 0))

    with open(dest, "wb") as file, tqdm(
        total=total, unit="B", unit_scale=True, desc=dest.name
    ) as bar:
        for chunk in response.iter_content(chunk_size=8192):
            file.write(chunk)
            bar.update(len(chunk))


def download_trips(month: str) -> None:
    """Download one month of yellow taxi trip records."""
    filename = f"yellow_tripdata_{month}.parquet"
    download_stream(f"{TRIP_BASE}/{filename}", OUT / filename)


def download_zone_lookup() -> None:
    """Download the taxi zone lookup table (source for dim_zone)."""
    download_stream(ZONE_URL, OUT / "taxi_zone_lookup.csv")


# --- Entry point ---------------------------------------------------------

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    for month in MONTHS:
        download_trips(month)

    # Outside the build window on purpose — see DRIFT_MONTHS above.
    for month in DRIFT_MONTHS:
        download_trips(month)

    download_zone_lookup()

    print(f"\ndone. files in {OUT.resolve()}")


if __name__ == "__main__":
    main()