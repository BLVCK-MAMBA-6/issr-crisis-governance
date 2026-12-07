"""Validate an offline Alabama-only adjacency graph and its provenance."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_GEOGRAPHY = Path(__file__).resolve().parents[1] / "data/alabama_counties.json"


@dataclass(frozen=True)
class Geography:
    """County names and contiguous neighbors, with an exact-byte fingerprint."""

    names: dict[str, str]
    neighbors: dict[str, tuple[str, ...]]
    sha256: str


def load_geography(path: Path = DEFAULT_GEOGRAPHY) -> Geography:
    """Reject incomplete, asymmetric or self-referential county graphs."""
    raw = path.read_bytes()
    data = json.loads(raw)
    counties = data["counties"]
    if len(counties) != 67 or any(not k.startswith("01") or len(k) != 5 for k in counties):
        raise ValueError("geography must contain 67 Alabama FIPS codes")
    for key, value in counties.items():
        neighbors = value["neighbors"]
        if len(neighbors) != len(set(neighbors)) or key in neighbors:
            raise ValueError("duplicate or self adjacency")
        for neighbor in neighbors:
            if neighbor not in counties or key not in counties[neighbor]["neighbors"]:
                raise ValueError("unknown or asymmetric adjacency")
    return Geography({k: v["name"] for k, v in sorted(counties.items())},
                     {k: tuple(sorted(v["neighbors"])) for k, v in sorted(counties.items())},
                     hashlib.sha256(raw).hexdigest())
