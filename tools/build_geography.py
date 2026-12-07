"""Build the offline Alabama adjacency snapshot from the Census reference file.

This optional maintainer tool uses the network. The CLI, tests and PDF renderer
do not. Pass --source to rebuild from an already downloaded reference file.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen

SOURCE_URL = "https://www2.census.gov/geo/docs/reference/county_adjacency.txt"
ROOT = Path(__file__).resolve().parents[1]


def build(data: bytes) -> dict:
    """Extract the 67 Alabama counties and Alabama-to-Alabama edges only."""
    counties: dict[str, dict] = {}
    current = ""
    rows = csv.reader(io.StringIO(data.decode("cp1252")), delimiter="\t")
    for row in rows:
        if len(row) < 4:
            continue
        if row[1]:
            current = row[1]
            if current.startswith("01"):
                counties.setdefault(current, {"name": row[0].removesuffix(", AL"), "neighbors": set()})
        neighbor = row[3]
        if current.startswith("01") and neighbor.startswith("01") and current != neighbor:
            counties[current]["neighbors"].add(neighbor)
    if len(counties) != 67:
        raise ValueError("expected exactly 67 Alabama counties")
    for key, value in counties.items():
        for neighbor in value["neighbors"]:
            if neighbor not in counties or key not in counties[neighbor]["neighbors"]:
                raise ValueError("Census adjacency must be reciprocal")
    return {"source_url": SOURCE_URL, "source_sha256": hashlib.sha256(data).hexdigest(),
            "scope": "Alabama-only Census county adjacency; out-of-state neighbors omitted; adjacency may include water boundaries.",
            "counties": {key: {"name": value["name"], "neighbors": sorted(value["neighbors"])}
                         for key, value in sorted(counties.items())}}


def main() -> None:
    """Fetch or read the reference bytes and save a stable snapshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data/alabama_counties.json")
    args = parser.parse_args()
    if args.source:
        data = args.source.read_bytes()
    else:
        with urlopen(SOURCE_URL, timeout=30) as response:
            data = response.read()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build(data), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
