"""Check tamper detection, privacy of exports and byte-repeatable CLI results."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from src.audit import verify_ledger, write_ledger

ROOT = Path(__file__).resolve().parents[1]


def test_ledger_round_trip_and_no_person_level_export(tmp_path, simulations):
    posts, _, records = simulations["genuine_local_cluster"]
    path = tmp_path / "ledger.jsonl"
    receipt = write_ledger(path, records)
    verified = verify_ledger(path, expected_head=receipt["head_hash"], expected_count=receipt["record_count"])
    assert verified["record_count"] == 67
    text = path.read_text()
    assert posts[0].author_hash not in text and posts[0].text not in text and posts[0].event_id not in text
    assert '"author_hash"' not in text and '"username"' not in text
    assert not verify_ledger(path)["anchor_supplied"]


@pytest.mark.parametrize("change", ["edit", "reorder", "delete_middle", "truncate_tail", "extra_field"])
def test_anchored_ledger_detects_corruption(tmp_path, simulations, change):
    _, _, records = simulations["genuine_local_cluster"]
    path = tmp_path / "ledger.jsonl"
    receipt = write_ledger(path, records[:3])
    lines = path.read_text().splitlines()
    if change in {"edit", "extra_field"}:
        row = json.loads(lines[0])
        if change == "edit":
            row["record"]["composite_score"] = 0.99
        else:
            row["unbound_metadata"] = "forbidden"
        lines[0] = json.dumps(row)
    elif change == "reorder":
        lines.reverse()
    elif change == "delete_middle":
        del lines[1]
    else:
        lines.pop()
    path.write_text("\n".join(lines)+"\n")
    with pytest.raises(ValueError):
        verify_ledger(path, expected_head=receipt["head_hash"], expected_count=receipt["record_count"])


def test_complete_rewrite_requires_a_trusted_external_anchor(tmp_path, simulations):
    _, _, records = simulations["genuine_local_cluster"]
    path = tmp_path / "ledger.jsonl"
    original = write_ledger(path, records)
    write_ledger(path, list(reversed(records)))
    assert verify_ledger(path)["record_count"] == 67  # Structure alone is insufficient.
    with pytest.raises(ValueError, match="head"):
        verify_ledger(path, expected_head=original["head_hash"], expected_count=67)


def test_cli_is_repeatable_and_works_outside_repository(tmp_path):
    folders = [tmp_path / "first", tmp_path / "second"]
    for folder in folders:
        result = subprocess.run([sys.executable, str(ROOT / "main.py"), "--scenario", "rural_small_sample_noise",
                                 "--out_dir", str(folder)], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    for name in ["county_windows.json", "summary.json", "calibration_report.json", "audit_ledger.jsonl", "ledger_receipt.json"]:
        assert (folders[0]/name).read_bytes() == (folders[1]/name).read_bytes()
    verified = subprocess.run([sys.executable, str(ROOT / "main.py"), "--verify_ledger",
                               str(folders[0]/"audit_ledger.jsonl"), "--receipt", str(folders[0]/"ledger_receipt.json")],
                              cwd=tmp_path, capture_output=True, text=True)
    assert verified.returncode == 0, verified.stderr


def test_invalid_cli_input_does_not_create_exports(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "main.py"), "--scenario", "not-a-scenario",
                             "--out_dir", str(tmp_path / "bad")], capture_output=True)
    assert result.returncode != 0 and not (tmp_path/"bad").exists()
