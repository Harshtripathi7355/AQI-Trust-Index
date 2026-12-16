"""Fetch the JVM jars AirTrust's Spark jobs need into .tools/jars/ (gitignored).

Why not `spark.jars.packages`? On Windows, Spark copies --packages jars with a Hadoop chmod that
needs winutils.exe. There is no official Windows build of winutils, so instead of running an
unofficial native binary we:

* download the jars from Maven Central (SHA-1 checked against Maven's published checksum)
  and hand them to Spark as plain local jars (`spark.jars`), and
* use `BareLocalFileSystem` (com.globalmentor:hadoop-bare-naked-local-fs), a pure-Java local
  file system that skips the winutils permission calls.

On Linux/macOS none of this is needed, but it is harmless.

Usage: python scripts/setup_spark.py
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JARS = ROOT / ".tools" / "jars"
MAVEN = "https://repo1.maven.org/maven2"

# (group, artifact, version). Delta 3.3.2 matches delta-spark==3.3.2 / Spark 3.5 / Scala 2.12.
ARTIFACTS = [
    ("io.delta", "delta-spark_2.12", "3.3.2"),
    ("io.delta", "delta-storage", "3.3.2"),
    ("org.antlr", "antlr4-runtime", "4.9.3"),
    ("com.globalmentor", "hadoop-bare-naked-local-fs", "0.1.0"),
]


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "airtrust-setup/0.1"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def main() -> None:
    JARS.mkdir(parents=True, exist_ok=True)
    for group, artifact, version in ARTIFACTS:
        name = f"{artifact}-{version}.jar"
        dest = JARS / name
        base = f"{MAVEN}/{group.replace('.', '/')}/{artifact}/{version}/{name}"
        expected = get(base + ".sha1").decode().split()[0].strip()
        if dest.exists() and hashlib.sha1(dest.read_bytes()).hexdigest() == expected:
            print(f"ok    {name}")
            continue
        data = get(base)
        actual = hashlib.sha1(data).hexdigest()
        if actual != expected:
            raise SystemExit(f"checksum mismatch for {name}: {actual} != {expected}")
        dest.write_bytes(data)
        print(f"fetch {name} ({len(data) / 1e6:.1f} MB, sha1 ok)")


if __name__ == "__main__":
    main()
