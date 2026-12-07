# ISSR Crisis Governance

Architectural specification | Independent GSoC 2027 preparation | December 1, 2026

## 1. Crisis signal design: scope and architecture

The screening scenario asks whether a 72-hour increase in depression/suicide-related sentiment across three Alabama counties is credible enough for human review. This reference system sits **downstream of post classification**, such as Gokulan M's 2026 AI4MH / CrisisWatch-AI prototype. It makes no diagnosis, identifies no individuals, builds no private-user profiles and initiates no emergency intervention. Its four outputs are county-level research-routing states, not instructions to contact anyone.

![Architecture: upstream scores, quality and uncertainty gates, county statistics and shared context, routing and aggregate audit](architecture.svg)

### Input and evidence boundary

Each ephemeral input has a UTC timestamp, validated Alabama FIPS, a window-scoped pseudonymous author token, text for deduplication, one binary classifier logit or high-distress probability, a lexical-baseline probability and negative-sentiment intensity in [0,1]. Multiclass models must supply their high-distress probability explicitly. The engine never downloads a neural model or calls an external inference service.

All windows are half-open. At a supplied completed UTC 6-hour boundary t, current evidence is [t-72h,t). The fourteen preceding 24-hour bins form history; current observations cannot fit their own baseline or empirical prior. Future and older rows do not enter the statistics. A Census-derived, frozen graph supplies all 67 Alabama counties and in-state neighbors, including water-boundary adjacencies. No geographic edges are invented.

### Confidence and consensus gate

For a binary logit z, p = sigmoid(z/T). A supplied probability first becomes log(p/(1-p)); exact 0/1 endpoints remain valid. T minimizes binary negative log likelihood on a **separate labeled calibration artifact**. The supplied demonstration artifact has 700 synthetic outcomes and known artificial overconfidence; it is not evidence of real-world calibration.

Compute Shannon entropy H = -p ln(p) - (1-p) ln(1-p), in nats, and disagreement D = |p-p_lex|. If H > 0.60, D > 0.25, or 0.30 < p < 0.70, the post enters **ABSTAIN_UNCERTAIN**. Otherwise p >= 0.70 is eligible high distress and p <= 0.30 is low. The lexical comparator need not be independent or unbiased. Two agreeing methods can still be wrong.

Only aggregate uncertainty statistics leave the engine. Raw text, event identifiers and author tokens are not written to decision files or the ledger.

<!-- pagebreak -->

## 2. Crisis signal design: stabilization and composite score

### Define the statistical unit before calculating a rate

Within each county window, use the latest retained row per distinct author; a later uncertain row cannot be bypassed by selecting an earlier confident one. Exclude tokens assigned conflicting counties within that voting period. Let n_i be decisive authors and k_i the high-distress subset. Six-hour bins and the last 24 hours use the same voting rule within their own bounds. Repeated posting therefore cannot turn one author into fifty independent observations.

### Empirical Bayes and uncertainty

Pool historical author-day counts to estimate mu_0 = (K_hist+0.5)/(N_hist+1). Estimate between-county rate variance after subtracting estimated binomial sampling variance. Prior strength m = mu_0(1-mu_0)/v_between - 1 is bounded to [5,100]; zero excess variance uses 100. Set alpha_0 = m*mu_0 and beta_0 = m*(1-mu_0). Without historical evidence, use an explicitly flagged Beta(1,1) fallback and abstain.

```text
theta_i = (k_i + alpha_0) / (n_i + alpha_0 + beta_0)
posterior = Beta(k_i + alpha_0, n_i - k_i + beta_0)
CI95 = posterior quantiles at 0.025 and 0.975
```

Abstain if n_i < 15, the credible-interval width exceeds 0.35, more than 40% of retained posts are uncertain, or fewer than fourteen history days have at least five decisive authors. An abstention means **unknown**, not a low-need county. Intervals are conditional on the selected-post model and estimated prior; they do not measure clinical prevalence or cure selection bias.

### Features and score

Z_i compares theta_i with the mean of historical daily posterior means, divided by their sample SD, floored at 0.05. This is a descriptive index, not a hypothesis-test p-value. Let I_i be mean negative-sentiment intensity among high-distress author votes.

```text
L_i = clip((theta_i - mu_0)/0.20, 0, 1) * (0.5 + 0.5*I_i)
A_i = clip((raw_rate_24h - raw_rate_72h)/0.20, 0, 1)
S_i = equal-weight mean L_j over reliable contiguous neighbors
C_i = clip(0.55*L_i + 0.25*A_i + 0.20*S_i, 0, 1)
```

A_i is zero when the last 24 hours have fewer than five decisive authors. Daily/72-hour comparisons, SD floors, prior limits and weights are declared design choices requiring sensitivity analysis. Volume is a separate escalation guard: n_i must be at least 1.2 times three historical mean daily author counts. Three consecutive completed 6-hour bins must each have at least four authors and a rate >= mu_0+0.15. One elevated reliable adjacent county is also required.

<!-- pagebreak -->

## 3. Governance and distortion controls

### Template and coordinated-burst controls

Normalize NFKC case, whitespace, URLs and word punctuation **for matching only**. Preserve symbol-only content. Exact normalized hashes or token Jaccard > 0.85 join an earliest-representative cluster within 72 hours. Copies do not extend its lifetime, and clustering is not transitive. Cross-county chains count once; this can also remove genuine shared wording and must be audited for regional effects.

Detect more than five raw posts from one token in (t-1h,t] before deduplication. Cap that token at one retained contribution in each affected 6-hour bucket. Account age is not used and new users are not banned. A burst/template flag indicates distortion risk, not proof that an account is a bot. More than 35% quality removals blocks local escalation, while retaining a record of the filtered result.

### Widespread shared-surge control

R_i = Z_i/max(Z_state,1). Require statewide Z > 2.5, at least 40 reliable covered counties, at least 40 elevated counties comprising >=60% of reliable coverage, and three pairwise non-adjacent elevated counties. If detected, use multiplier 0.35 when R_i <= 1.5 and emit **EXOGENOUS_STATEWIDE_SURGE** plus **CAUSE_UNVERIFIED**. Elevated counties are capped at WATCHLIST, including unusually strong local signals during the shared surge.

This is a shared-shock heuristic, not news identification. Real statewide distress can look identical. A reviewer must assess external context and simultaneous needs rather than dismiss the signal. Statewide context requires review even while local escalation is withheld.

### State machine

Priority is data sufficiency, shared-surge restrictions, then local escalation, watchlist or archive.

| State | Rule and meaning |
| --- | --- |
| ABSTAIN_INSUFFICIENT_DATA | Sample, uncertainty, interval or history gate fails; do not interpret absence of evidence as safety. |
| AUTO_ARCHIVE | No qualifying localized elevation after controls; retain the aggregate receipt. |
| WATCHLIST | C >= 0.40 or Z >= 2.0 without all escalation gates, or an elevated shared-surge county; heightened monitoring only. |
| HUMAN_ESCALATION | C >= 0.70, Z >= 2.5, persistence, volume, contiguous support, sufficient statewide coverage and distortion gates all pass; queue aggregate evidence for a person. |

### Rural, language and coverage safeguards

Do not infer population prevalence from platform users. Report author counts, missingness, discarded geolocations and uncertainty alongside rates. Do not change thresholds simply to produce equal alert totals. Before deployment, evaluate calibration, abstention, template removals and false alarms across independently reviewed dialect and geographic strata. Protect small cells and rotate author tokens; hashes alone are not anonymization. The current simulations do not validate fairness or supply demographic coverage corrections.

<!-- pagebreak -->

## 4. Audit, human review and governance reflection

### Aggregate audit contract

Each county record contains its window and routing rationale; raw, deduplicated and effective counts; uncertain fraction and mean entropy/disagreement; calibrated-score summary; n/k, mu_0, prior parameters, theta and 95% interval; Z/A/S, volume and persistence; shared-context ratio/flags; and fingerprints of input, policy, geography and calibration. There are no usernames, author tokens, post excerpts or per-person classifications in exports.

```text
record_hash = SHA256(canonical_JSON({sequence, record}))
chain_hash  = SHA256(ASCII(prev_hash + record_hash))
prev_hash   = previous chain_hash; genesis = 64 zero characters
```

The ledger is **tamper-evident, not immutable**. The verifier checks schema, sequence, hashes and an optional trusted count/head. Store that anchor separately: someone able to replace both ledger and local receipt can rewrite the complete chain. Per-file atomic writes prevent partial files; multiple output files are not one transaction.

### Required human process

A designated research reviewer checks aggregate support, uncertainty, geography and known events. A public-health lead authorizes any further assessment using independent service data. Record reviewer role, rationale, disposition and the decision hash in an access-controlled review system. This reference implementation emits JSON for review; it does not implement that organizational system or send notifications. No state authorizes emergency action or individual outreach.

### Synthetic verification

| Simulation | Intended result |
| --- | --- |
| Jefferson, St. Clair and Shelby local cluster | All three HUMAN_ESCALATION |
| Wilcox: four high-distress votes among six authors | ABSTAIN_INSUFFICIENT_DATA |
| Shared increase in 44 counties | WATCHLIST, with shared-surge flags |
| Fifty coordinated submissions in Jefferson | AUTO_ARCHIVE after 45 duplicate removals and four contribution caps |

These are invented county scenarios with supplied scores, not Alabama observations or real classifier accuracy measurements. The CLI exports all 67 counties per scenario. Tests cover numerical definitions, gate precedence, deduplication boundaries, source-order invariance, privacy of exports and ledger tampering/truncation.

### Reflection and disclosure

**Principal premature-deployment risk:** treating biased, inferred-location social-media language as measured community illness, then misallocating services or stigmatizing a county. **Non-negotiable safeguard:** an enforced aggregate-only human-review boundary with explicit abstention and inspectable evidence before any real-world assessment. Reviewer access, small-cell protection, independent validation and a separately protected audit anchor are deployment prerequisites.

Generative AI assisted this reference design, code, tests and writing. This is independent GSoC preparation, not an official submission or endorsed system. The applicant must understand, independently check, adapt and disclose assistance in any submission. The specification is four pages including its diagram; the official screening task expects original design reasoning and AI disclosure.

Sources: [official screening PDF](https://humanai.foundation/assets/ISSR%20Project%2002%20Test%202026.pdf); [2026 project](https://humanai.foundation/gsoc/2026/proposal_ISSR2.html); [Gokulan's submission](https://github.com/gokulan006/ISSR/tree/main/ISSR_AI4MH_Gokulan_M); [Census adjacency](https://www2.census.gov/geo/docs/reference/county_adjacency.txt).
