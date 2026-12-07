"""Run deterministic synthetic county scenarios or verify an aggregate audit ledger."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from src.audit import atomic_write, verify_ledger, write_ledger
from src.geography import load_geography
from src.pipeline import run_pipeline
from src.scenarios import AS_OF, SCENARIOS, build_scenario
from src.schema import Policy
from src.uncertainty import fit_temperature

ROOT = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    """Export county decisions, calibration diagnostics and a tamper-evident ledger."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--scenario", choices=("all", *SCENARIOS), default=None)
    modes.add_argument("--verify_ledger", type=Path)
    parser.add_argument("--out_dir", type=Path, default=Path("out"))
    parser.add_argument("--policy", type=Path, default=ROOT / "examples/policy.json")
    parser.add_argument("--receipt", type=Path, help="Previously trusted count/head, not an automatically trusted local file")
    args = parser.parse_args(argv)
    try:
        if args.verify_ledger:
            receipt = json.loads(args.receipt.read_text(encoding="utf-8")) if args.receipt else {}
            if not isinstance(receipt, dict) or (args.receipt and not {"head_hash", "record_count"} <= set(receipt)):
                raise ValueError("receipt must contain a head_hash and record_count")
            result = verify_ledger(args.verify_ledger, expected_head=receipt.get("head_hash"),
                                   expected_count=receipt.get("record_count"))
            print(json.dumps(result, indent=2))
            if not result["anchor_supplied"]:
                print("Structural verification only: no trusted external head/count supplied.")
            return 0
        if args.receipt:
            parser.error("--receipt requires --verify_ledger")
        policy = Policy.model_validate_json(args.policy.read_text(encoding="utf-8"))
        geography = load_geography()
        calibration_data = json.loads((ROOT / "examples/calibration.json").read_text(encoding="utf-8"))
        calibration = fit_temperature(calibration_data)
        names = SCENARIOS if args.scenario in {None, "all"} else (args.scenario,)
        all_records, summaries = [], []
        for name in names:
            posts, targets = build_scenario(name, geography)
            records = run_pipeline(posts, as_of=AS_OF, geography=geography, calibration=calibration,
                                   policy=policy, scenario=name, synthetic=True)
            all_records.extend(records)
            target_rows = [r for r in records if r.county_fips in targets]
            target_counts = dict(sorted(Counter(r.state for r in target_rows).items()))
            summaries.append({"scenario": name, "target_counties": list(targets), "target_states": target_counts,
                              "all_county_states": dict(sorted(Counter(r.state for r in records).items()))})
            print(f"{name}: {json.dumps(target_counts, sort_keys=True)}")
        receipt = write_ledger(args.out_dir / "audit_ledger.jsonl", all_records)
        outputs = {"county_windows.json": [r.model_dump(mode="json") for r in all_records],
                   "summary.json": {"synthetic": True, "policy": policy.model_dump(), "scenarios": summaries},
                   "calibration_report.json": asdict(calibration), "ledger_receipt.json": receipt}
        for name, data in outputs.items():
            atomic_write(args.out_dir / name, json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")
        verify_ledger(args.out_dir / "audit_ledger.jsonl", expected_head=receipt["head_hash"],
                      expected_count=receipt["record_count"])
        print(f"Wrote {len(all_records)} aggregate county records to {args.out_dir}")
        print("SYNTHETIC RESEARCH DEMO: no individuals identified or emergency interventions triggered.")
        return 0
    except (ValueError, OSError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
