# Validation record

Validated December 1, 2026 in a clean Python 3.12 Linux virtual environment installed with only the five direct dependencies. Actual versions are recorded in `requirements-tested.txt`. Windows PowerShell commands are documented; a Windows execution was not performed here.

## Automated tests

```text
python -m pytest -q
77 passed in 14.11s
```

Coverage includes strict score/time/policy inputs, endpoint probability arithmetic, recovery of a known synthetic calibration temperature, entropy and disagreement gates, strict Jaccard boundaries, comparison with an exhaustive cluster oracle, 72h expiration, raw-burst/hour/bucket boundaries, author-vote semantics, hand-calculated posterior means and intervals, temporal bounds, empirical-prior cold start, adjacency reliability, sufficiency/state precedence and all four scenario integrations.

Audit tests exercise edited records, extra fields, reordering, internal deletion, tail truncation with a trusted anchor, and full rewrite detection against a separately retained original head. A complete self-consistent rewrite passes an unanchored structural check by design; no immutability claim is made. Privacy checks ensure exported ledgers contain no input author tokens, event IDs or post text.

Integration fixtures forbid network connections. The CLI is also run outside the project directory twice and all five exported files are compared byte for byte. The current-window input order is reversed in another regression check. These establish deterministic replay within the tested numerical environment, not bitwise identity across every future library version.

## Full CLI replay

```text
python main.py --scenario all --out_dir examples/reference_run
genuine_local_cluster: {"HUMAN_ESCALATION": 3}
rural_small_sample_noise: {"ABSTAIN_INSUFFICIENT_DATA": 1}
statewide_news_shock: {"WATCHLIST": 44}
coordinated_template_burst: {"AUTO_ARCHIVE": 1}
```

The output contains 268 aggregate county records, not merely the target counties.

| Representative county/window | n | k | Posterior mean | 95% credible interval | Composite score | State |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| Jefferson, local cluster | 72 | 52 | 0.37501453 | [0.30434910, 0.44843354] | 0.72472222 | HUMAN_ESCALATION |
| Wilcox, sparse sample | 6 | 4 | 0.15568395 | [0.09346756, 0.23018116] | 0.08009654 | ABSTAIN_INSUFFICIENT_DATA |
| Autauga, shared shock | 72 | 52 | 0.37501453 | [0.30434910, 0.44843354] | 0.28468611 | WATCHLIST |
| Jefferson, template burst | 49 | 7 | 0.13088925 | [0.08182404, 0.18932070] | 0.05733720 | AUTO_ARCHIVE |

The 50 coordinated submissions use five templates. Forty-five duplicates are removed and four surviving burst contributions are capped, leaving one attack contribution among 48 ordinary author votes.

The recorded audit receipt is verified by:

```text
python main.py --verify_ledger examples/reference_run/audit_ledger.jsonl --receipt examples/reference_run/ledger_receipt.json
```

The head/count in the delivered receipt support reproducibility. They are not externally authenticated merely because this repository includes them.

## Document checks and interpretation

The delivered PDF was generated from `docs/ISSR_Crisis_Governance_Spec.md` using ReportLab, reopened with PDF readers, and rendered with Poppler for visual inspection. It has four pages including a vector architecture diagram, clear tables, page numbers and clickable primary-source references. The renderer is included for regeneration.

All source signals, scores, authors and calibration outcomes are synthetic. Census geography is the only real geographic reference data. No observed crisis labels, natural-language classifier validation, county prevalence estimate, fairness certification or clinical deployment claim is supported by these tests. Neither real Reddit collection nor external inference calls were executed.
