# ISSR Crisis Governance

A deterministic, offline Python reference for **county-level crisis-signal governance and spatio-temporal research triage**. It takes upstream classifier scores, filters distortion, estimates uncertainty and returns an aggregate review state with a tamper-evident receipt.

This is independent preparation for HumanAI / ISSR Project 02. It sits downstream of classification systems such as Gokulan M's 2026 AI4MH / CrisisWatch-AI work. **Every included signal, author token and calibration outcome is synthetic. County names and adjacency are real.** No model is downloaded, no GPU is used, and the engine makes no network requests.

Outputs support aggregate public-health research and human review. They identify no people, export no private-user profiles and trigger no emergency intervention. `HUMAN_ESCALATION` is a JSON research-routing label, not an action API or diagnosis.

[Four-page specification (PDF)](docs/ISSR_Crisis_Governance_Spec.pdf) · [Markdown source](docs/ISSR_Crisis_Governance_Spec.md) · [Policy thresholds](examples/policy.json) · [Validation](VALIDATION.md)

## Run on Windows PowerShell

Use Python 3.12 or newer. Extract the project and open the directory containing `main.py`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --scenario all --out_dir ./out
.\.venv\Scripts\python.exe -m pytest -q
```

On Linux/macOS, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. The generic CLI is:

```text
python main.py --scenario all --out_dir ./out
```

Expected target-county outcomes:

| Simulation | Target | Outcome |
| --- | --- | --- |
| `genuine_local_cluster` | Jefferson, St. Clair, Shelby | 3 `HUMAN_ESCALATION` |
| `rural_small_sample_noise` | Wilcox; 4 high votes / 6 authors | 1 `ABSTAIN_INSUFFICIENT_DATA` |
| `statewide_news_shock` | 44 counties | 44 `WATCHLIST` |
| `coordinated_template_burst` | Jefferson; 50 coordinated submissions | 1 `AUTO_ARCHIVE` |

These assertions concern the target counties. Every simulation also exports its normal or insufficient-evidence counties, giving **67 records per scenario, 268 for `all`**. The scenario name is not used by any decision rule.

Run just one scenario:

```powershell
.\.venv\Scripts\python.exe main.py --scenario coordinated_template_burst --out_dir ./out-burst
```

## Outputs

| File | Contents |
| --- | --- |
| `county_windows.json` | County decisions, counts, posterior intervals, Z/A/S, quality and uncertainty diagnostics, reasons and fingerprints. |
| `audit_ledger.jsonl` | Canonical aggregate records linked by SHA-256 hashes. |
| `ledger_receipt.json` | Record count and final head hash for separate trusted storage. |
| `summary.json` | Actual target/all-county state counts and the complete policy. |
| `calibration_report.json` | Fitted temperature, artifact identity and synthetic calibration-set NLL/Brier before/after. |

Each CLI run creates a fresh, deterministic ledger and replaces its output files individually. It does not append to prior runs or implement a multi-file transaction. Keep separate output directories when retaining runs.

### Verify the ledger

```powershell
.\.venv\Scripts\python.exe main.py --verify_ledger out/audit_ledger.jsonl --receipt out/ledger_receipt.json
```

The receipt is useful as an integrity reference **only if its original count/head is protected separately**. Verification without `--receipt` is explicitly structural. An attacker who can rewrite both the ledger and the same-folder receipt can regenerate a valid chain. The ledger is tamper-evident, not immutable, signed or independently timestamped.

## How decisions are made

1. **Quality:** normalized exact hashes and token Jaccard >0.85 cluster templates within 72h. A cluster is anchored to its earliest representative and expires at 72h. Raw bursts above five posts/hour trigger a one-contribution cap per affected author/6h bucket. Raw IDs/tokens are retained only in memory.
2. **Uncertainty:** fit binary temperature scaling on a separate labeled artifact, then compute entropy and lexical-baseline disagreement. H>0.60 nats, D>0.25 or the uncommitted probability band produces `ABSTAIN_UNCERTAIN` internally. These rows are not counted as high-distress evidence.
3. **Statistics:** the latest retained vote per author defines n and k. Conflicting county assignments are excluded. A pre-window empirical Beta prior shrinks rates toward historical statewide mu; the engine computes equal-tailed 95% credible intervals, a descriptive Z score, 24h-versus-72h acceleration, volume and six-hour persistence.
4. **Shared context:** statewide Z>2.5, broad coverage and non-contiguous elevation trigger a shared-surge flag and possible 0.35 multiplier. A coincident pattern does not establish its cause. Elevated shared-surge counties remain on the watchlist for contextual review.
5. **Routing:** sufficiency precedes elevation. Escalation additionally requires C>=0.70, Z>=2.5, reliable contiguous support, three elevated completed buckets, volume growth and acceptable quality loss. Only aggregate outputs cross this boundary.

The full formulas, denominator conventions, guard precedence and limitations are in the specification. All thresholds are illustrative policy choices, not validated clinical or population thresholds. `ABSTAIN_INSUFFICIENT_DATA` means unknown, not low need.

Machine-readable contracts are included as `docs/post.schema.json`, `docs/policy.schema.json` and `docs/audit_record.schema.json`. Pydantic additionally enforces model-level time and coherence checks. Regenerate them with `python tools/export_schemas.py`.

## Modules

| File | Responsibility |
| --- | --- |
| `main.py` | Argparse runner, stable exports and ledger verification. |
| `src/schema.py` | Strict Pydantic v2 inputs, policy and aggregate output contract. |
| `src/quality_filter.py` | Exact/near-template deduplication, raw-burst detection and contribution caps. |
| `src/uncertainty.py` | Binary temperature fitting, entropy, disagreement and post abstention. |
| `src/spatial_stats.py` | Author votes, strictly earlier history, empirical prior, posterior intervals and temporal/spatial features. |
| `src/external_events.py` | Geographic breadth, non-contiguity and county/state ratios. |
| `src/decision_engine.py` | Composite score and ordered routing guards. |
| `src/audit.py` | Canonical serialization, per-file atomic writes and chain verification. |
| `src/pipeline.py` | Orchestration, privacy boundary and aggregate diagnostics. |
| `src/geography.py` | Offline Census-graph validation and fingerprinting. |
| `src/scenarios.py` | Fixed synthetic inputs with no random runtime sampling. |
| `tools/render_spec.py` | ReportLab renderer and vector architecture asset. |

## Input contract and extension API

This repository is a scored-input reference, not a social-media collector. `Post` requires an event ID, a 64-character lowercase hexadecimal pseudonymous author token, Alabama FIPS, aware UTC timestamp, deduplication text, exactly one binary logit/probability, lexical probability and negative-sentiment intensity. For a VADER-like compound value c, upstream software can define intensity as max(0,-c); this conversion is not performed implicitly here.

The public function is `src.pipeline.run_pipeline(posts, as_of=..., geography=..., calibration=..., policy=..., scenario=..., synthetic=...)`. `as_of` must be a completed UTC six-hour boundary. The function returns `DecisionRecord` objects, performs no file writes and makes no network calls. Samples must be selected independently of their eventual routing state. The CLI deliberately exposes only the four synthetic scenarios.

A `Calibration` comes from `fit_temperature()` using labeled bins (`logit`, `positive`, `total`) and an `origin`. Real-input integrations must supply appropriate independent calibration data: the engine rejects `synthetic=False` with the supplied synthetic artifact. Relabeling an artifact does not establish calibration; representative external validation remains necessary.

Do not use stable account identifiers or rotate tokens within a voting window. Obtain scores and location validity through an appropriately governed upstream process. Pseudonymization, clipping contributions and aggregate output alone do not provide differential privacy or fix coverage bias. Real deployment would also need access controls, suppression of public small cells, validated location uncertainty and an implemented human-review system.

## Dependencies and reproducibility

Direct dependencies: `numpy`, `scipy`, `pydantic>=2.0`, `pytest`, `reportlab`. Their normal pip transitive dependencies are permitted. There is no PyTorch, Transformers, model provider, API key or GPU requirement.

`requirements.txt` records supported ranges. `requirements-tested.txt` records the direct versions used for validation; it is not a complete transitive lock. For the recorded environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
```

For the same inputs, code, policy, geography, calibration and numerical environment, outputs are byte-repeatable. Floating-point/library changes can affect final digits; fingerprints and declared eight-decimal public metrics support review. No wall-clock timestamp or measured runtime is embedded in decision outputs. The Census file is frozen in `data/`; only the optional maintainer rebuild tool uses a network connection.

### Rebuild the PDF

```powershell
.\.venv\Scripts\python.exe tools/render_spec.py
```

The renderer reads the delivered Markdown and regenerates its SVG diagram and PDF. Document page breaks are explicit. Linux/Windows font availability can affect layout slightly; check that a locally regenerated PDF remains within four pages. The supplied PDF was visually inspected at four pages.

## Limits and disclosure

Simulations check mechanics, not sensitivity/specificity on observed crises. Near-duplicate filtering may suppress genuine shared wording; geolocation and dialect errors can remain; correlated post selection violates simple independent-trial assumptions. A statewide shared surge may be real distress, and watchlisting may delay local escalation. The z-score and composite are heuristic; the credible interval is conditional, not a clinical prevalence estimate.

Generative AI assisted design, implementation, tests and documentation. This is independent screening preparation, not an official HumanAI submission or a reproduction of all Gokulan's functionality. His system already contains classification, sentiment, geographic/behavioral analysis and partial confidence calculations. This project focuses on aggregate decision governance rather than claiming those features did not exist.

Sources: [official Project 02 test](https://humanai.foundation/assets/ISSR%20Project%2002%20Test%202026.pdf), [proposal](https://humanai.foundation/gsoc/2026/proposal_ISSR2.html), [Gokulan's submission](https://github.com/gokulan006/ISSR/tree/main/ISSR_AI4MH_Gokulan_M), [Census adjacency](https://www2.census.gov/geo/docs/reference/county_adjacency.txt). The test requires original reasoning and disclosure of AI assistance.
