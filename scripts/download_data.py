"""Download the india-cpcb-aqi source files into data/raw/vonter/.

15-minute readings are published per year as GitHub release assets; the hourly AQI
file lives in the repo's data/ folder. Files already present with the expected size
are skipped, so the script is safe to re-run.

Usage: python scripts/download_data.py [--years 2023 2024 2025]
"""

from __future__ import annotations

import argparse
import json
import shutil
import urllib.request
from pathlib import Path

REPO = "Vonter/india-cpcb-aqi"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "vonter"
HOURLY_AQI_URL = f"https://raw.githubusercontent.com/{REPO}/main/data/cpcb-aqi.parquet"


def release_asset(year: int) -> tuple[str, int]:
    """Return (download_url, size) of the parquet asset for one year's release."""
    api = f"https://api.github.com/repos/{REPO}/releases/tags/{year}"
    with urllib.request.urlopen(api, timeout=60) as resp:
        release = json.load(resp)
    for asset in release["assets"]:
        if asset["name"].endswith(".parquet"):
            return asset["browser_download_url"], asset["size"]
    raise RuntimeError(f"No parquet asset in release {year}")


def fetch(url: str, dest: Path, expected_size: int | None = None) -> None:
    if dest.exists() and (expected_size is None or dest.stat().st_size == expected_size):
        print(f"skip  {dest.name} (already downloaded)")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"fetch {dest.name} ...")
    with urllib.request.urlopen(url, timeout=600) as resp, open(tmp, "wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)
    tmp.replace(dest)
    print(f"done  {dest.name} ({dest.stat().st_size / 1e6:.0f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, nargs="+", default=[2023, 2024, 2025])
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for year in args.years:
        url, size = release_asset(year)
        fetch(url, RAW_DIR / f"cpcb-air-quality-{year}.parquet", size)
    fetch(HOURLY_AQI_URL, RAW_DIR / "cpcb-aqi.parquet")


if __name__ == "__main__":
    main()
