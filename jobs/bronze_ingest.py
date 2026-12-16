"""Bronze: land the raw india-cpcb-aqi files unchanged, one partition per ingest date.

    data/lake/bronze/cpcb/source=vonter/ingest_date=YYYY-MM-DD/<file>.parquet
                                                              /_manifest.json

Files are never modified. Hardlinks are used when the lake is on the same volume as
data/raw (no second copy of 2+ GB); otherwise the file is copied. A file whose SHA-256 is
already in an earlier partition is skipped, so re-running the job is a no-op until the source
publishes new bytes. The manifest records name, size, SHA-256 and row count of every file.

Usage: python -m jobs.bronze_ingest [--ingest-date YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

from engine.paths import ROOT, bronze
from engine.scope import load_scope

RAW = ROOT / "data" / "raw" / "vonter"
SOURCE_URL = "https://github.com/Vonter/india-cpcb-aqi"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def known_checksums(root: Path) -> dict[str, str]:
    """sha256 -> partition, over every manifest already in Bronze."""
    seen: dict[str, str] = {}
    for manifest in root.glob("ingest_date=*/_manifest.json"):
        for f in json.loads(manifest.read_text(encoding="utf-8"))["files"]:
            seen[f["sha256"]] = manifest.parent.name
    return seen


def place(src: Path, dest: Path) -> str:
    try:
        os.link(src, dest)
        return "hardlink"
    except OSError:
        shutil.copy2(src, dest)
        return "copy"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ingest-date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    scope = load_scope()
    sources = [RAW / f"cpcb-air-quality-{y}.parquet" for y in scope.years]
    sources.append(RAW / "cpcb-aqi.parquet")
    missing = [s.name for s in sources if not s.exists()]
    if missing:
        raise SystemExit(f"missing raw files {missing}: run scripts/download_data.py")

    root = bronze()
    root.mkdir(parents=True, exist_ok=True)
    seen = known_checksums(root)
    part = root / f"ingest_date={args.ingest_date.isoformat()}"
    landed = []
    for src in sources:
        digest = sha256(src)
        if digest in seen:
            print(f"skip  {src.name} (unchanged, already in {seen[digest]})")
            continue
        part.mkdir(parents=True, exist_ok=True)
        dest = part / src.name
        if dest.exists():
            dest.unlink()
        how = place(src, dest)
        landed.append({
            "file": src.name,
            "bytes": src.stat().st_size,
            "sha256": digest,
            "rows": pq.ParquetFile(dest).metadata.num_rows,
            "placed_by": how,
        })
        print(f"land  {src.name} ({how}, {landed[-1]['rows']:,} rows)")

    if not landed:
        print("nothing new to land")
        return
    manifest_path = part / "_manifest.json"
    previous = (json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
                if manifest_path.exists() else [])
    names = {f["file"] for f in landed}
    manifest = {
        "source": "vonter/india-cpcb-aqi",
        "source_url": SOURCE_URL,
        "licence": "ODbL-1.0",
        "ingest_date": args.ingest_date.isoformat(),
        "written_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": [f for f in previous if f["file"] not in names] + landed,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {manifest_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
