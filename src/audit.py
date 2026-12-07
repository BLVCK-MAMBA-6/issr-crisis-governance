"""Canonical aggregate JSON and SHA-256 chaining with explicit trust boundaries."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from src.schema import DecisionRecord

GENESIS = "0" * 64


def canonical(value: Any) -> str:
    """Stable UTF-8 JSON; nonfinite numbers are never valid ledger material."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def fingerprint(value: Any) -> str:
    """Digest canonical data rather than implementation-dependent repr strings."""
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def atomic_write(path: Path, content: str) -> None:
    """Replace one complete file atomically on its own filesystem."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent,
                                         prefix=".governance-", delete=False) as handle:
            temporary = handle.name
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def write_ledger(path: Path, records: list[DecisionRecord]) -> dict:
    """Write a new deterministic run ledger and return its externally anchorable head.

    record_hash=H(canonical({sequence,record}));
    chain_hash=H(ASCII(prev_hash || record_hash)). prev_hash is the prior chain
    hash. An ordinary hash chain is NOT immutable or authenticated: an attacker
    can rewrite it unless its count/head are anchored in a separately trusted place.
    """
    previous = GENESIS
    lines: list[str] = []
    for sequence, model in enumerate(records):
        payload = {"sequence": sequence, "record": model.model_dump(mode="json")}
        record_hash = fingerprint(payload)
        chain_hash = hashlib.sha256((previous+record_hash).encode("ascii")).hexdigest()
        entry = {**payload, "prev_hash": previous, "record_hash": record_hash, "chain_hash": chain_hash}
        lines.append(canonical(entry))
        previous = chain_hash
    atomic_write(path, "\n".join(lines) + ("\n" if lines else ""))
    return {"record_count": len(records), "head_hash": previous, "hash_algorithm": "SHA-256",
            "note": "Store this count/head outside the writable output folder for meaningful tamper detection."}


def verify_ledger(path: Path, *, expected_head: str | None = None, expected_count: int | None = None) -> dict:
    """Reject modified, reordered or truncated anchored ledgers without network I/O."""
    if expected_head is not None and (not isinstance(expected_head, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_head)):
        raise ValueError("invalid trusted head hash")
    if expected_count is not None and (type(expected_count) is not int or expected_count < 0):
        raise ValueError("invalid trusted record count")
    previous = GENESIS
    count = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            if not isinstance(entry, dict) or set(entry) != {"sequence", "record", "prev_hash", "record_hash", "chain_hash"}:
                raise ValueError("unexpected ledger fields")
            if any(not isinstance(entry[key], str) or not re.fullmatch(r"[0-9a-f]{64}", entry[key])
                   for key in ["prev_hash", "record_hash", "chain_hash"]):
                raise ValueError("invalid hash encoding")
            if type(entry["sequence"]) is not int or entry["sequence"] != count:
                raise ValueError("ledger sequence mismatch")
            if entry["prev_hash"] != previous:
                raise ValueError("ledger previous hash mismatch")
            # Revalidate the aggregate schema before trusting a self-consistent hash.
            DecisionRecord.model_validate(entry["record"])
            wanted = fingerprint({"sequence": count, "record": entry["record"]})
            if not hmac.compare_digest(wanted, entry["record_hash"]):
                raise ValueError("record hash mismatch")
            chain = hashlib.sha256((previous+wanted).encode("ascii")).hexdigest()
            if not hmac.compare_digest(chain, entry["chain_hash"]):
                raise ValueError("chain hash mismatch")
            previous = chain
            count += 1
    if expected_count is not None and count != expected_count:
        raise ValueError("ledger count differs from trusted anchor")
    if expected_head is not None and not hmac.compare_digest(previous, expected_head):
        raise ValueError("ledger head differs from trusted anchor")
    return {"record_count": count, "head_hash": previous,
            "anchor_supplied": expected_head is not None and expected_count is not None}
