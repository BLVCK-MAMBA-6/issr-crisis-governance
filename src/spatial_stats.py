"""Author-level Beta-Binomial stabilization and explicitly defined time features."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from scipy.stats import beta

from src.quality_filter import bucket_start
from src.schema import Policy
from src.uncertainty import ScoredPost


def latest_author_votes(rows: list[ScoredPost]) -> list[ScoredPost]:
    """Keep the latest row per author; a later abstention cannot be bypassed.

    Author tokens associated with multiple counties in the same voting window
    are excluded. The API does not attempt to infer their actual home location.
    """
    latest: dict[str, ScoredPost] = {}
    counties: dict[str, set[str]] = defaultdict(set)
    for row in sorted(rows, key=lambda r: (r.post.timestamp, r.post.event_id)):
        latest[row.post.author_hash] = row
        counties[row.post.author_hash].add(row.post.county_fips)
    return [row for author, row in sorted(latest.items()) if len(counties[author]) == 1]


def counts(rows: list[ScoredPost]) -> tuple[int, int]:
    """Return decisive distinct-author n and high-distress-author k."""
    votes = latest_author_votes(rows)
    decisive = [r for r in votes if r.verdict != "ABSTAIN_UNCERTAIN"]
    return len(decisive), sum(r.verdict == "HIGH" for r in decisive)


@dataclass(frozen=True)
class Prior:
    """Empirical prior from pre-window historical author-day data only."""

    mu: float
    alpha: float
    beta: float
    empirical: bool


@dataclass(frozen=True)
class AreaStats:
    """A county or statewide window; no person-level values are retained here."""

    n: int
    k: int
    theta: float
    ci_low: float
    ci_high: float
    baseline_mean: float | None
    baseline_sd: float | None
    baseline_days: int
    baseline_valid: bool
    z: float | None
    n24: int
    k24: int
    acceleration: float
    lift: float
    sentiment_intensity: float
    sustained: int
    volume_ratio: float | None


def history_counts(rows: list[ScoredPost], start: datetime, policy: Policy) -> list[tuple[int, int]]:
    """Fourteen complete 24h bins immediately preceding the current 72h window."""
    result: list[tuple[int, int]] = []
    for day in range(policy.history_days, 0, -1):
        left, right = start - timedelta(days=day), start - timedelta(days=day-1)
        result.append(counts([r for r in rows if left <= r.post.timestamp < right]))
    return result


def fit_prior(histories: dict[str, list[tuple[int, int]]], policy: Policy) -> Prior:
    """Estimate Beta prior strength by noise-adjusted county-rate moments.

    mu uses a Jeffreys half-count on the pooled historical totals. Across-county
    rate variance is reduced by estimated binomial sampling variance. Strength
    mu*(1-mu)/between_variance-1 is bounded to the declared policy range. With
    zero excess variance it uses the maximum strength. Missing history instead
    yields Beta(1,1), explicitly non-empirical, and cannot support escalation.
    """
    totals = [(sum(n for n, _ in h), sum(k for _, k in h)) for h in histories.values()]
    totals = [(n, k) for n, k in totals if n > 0]
    if not totals:
        return Prior(0.5, 1.0, 1.0, False)
    n_total, k_total = sum(n for n, _ in totals), sum(k for _, k in totals)
    mu = (k_total + 0.5) / (n_total + 1.0)
    rates = np.array([k/n for n, k in totals])
    sampling = float(np.mean([mu*(1-mu)/n for n, _ in totals]))
    between = max(0.0, float(np.var(rates, ddof=1)) - sampling) if len(rates) > 1 else 0.0
    strength = mu*(1-mu)/between - 1 if between > 0 else policy.prior_strength_max
    strength = float(np.clip(strength, policy.prior_strength_min, policy.prior_strength_max))
    return Prior(mu, mu*strength, (1-mu)*strength, True)


def posterior(k: int, n: int, prior: Prior) -> tuple[float, float, float]:
    """Beta posterior mean and equal-tailed 95% credible interval."""
    if not 0 <= k <= n:
        raise ValueError("posterior requires 0 <= k <= n")
    a, b = k + prior.alpha, n-k + prior.beta
    low, high = beta.ppf([0.025, 0.975], a, b)
    return a/(a+b), float(low), float(high)


def area_statistics(rows: list[ScoredPost], end: datetime, history: list[tuple[int, int]],
                    prior: Prior, policy: Policy) -> AreaStats:
    """Compute bounded score components, a baseline Z, and 6h persistence.

    A = clip((raw_rate_24h - raw_rate_72h)/0.20,0,1); using the same strong prior
    on unequal denominators would itself manufacture apparent deceleration.
    Z compares the shrunk 72h mean to historical daily posterior means with a
    stated SD floor. It is a descriptive heuristic, not a calibrated p-value.
    """
    start = end - timedelta(hours=72)
    current = [r for r in rows if start <= r.post.timestamp < end]
    n, k = counts(current)
    n24, k24 = counts([r for r in current if r.post.timestamp >= end-timedelta(hours=24)])
    theta, low, high = posterior(k, n, prior)
    valid_days = [(hn, hk) for hn, hk in history if hn >= policy.baseline_day_n_min]
    valid = len(valid_days) == policy.history_days and prior.empirical
    historical = [posterior(hk, hn, prior)[0] for hn, hk in valid_days]
    mean = float(np.mean(historical)) if historical else None
    sd = max(float(np.std(historical, ddof=1)), policy.baseline_sd_floor) if len(historical) > 1 else None
    z = (theta-mean)/sd if valid and mean is not None and sd is not None else None
    acceleration = float(np.clip(((k24/n24)-(k/n))/policy.acceleration_scale, 0, 1)) if n and n24 >= policy.baseline_day_n_min else 0.0
    high_votes = [r for r in latest_author_votes(current) if r.verdict == "HIGH"]
    intensity = float(np.mean([r.post.negative_sentiment for r in high_votes])) if high_votes else 0.0
    lift = float(np.clip((theta-prior.mu)/policy.lift_scale, 0, 1)) * (0.5+0.5*intensity)
    # Consecutive most recent completed 6h buckets, not repeated overlapping 72h votes.
    sustained = 0
    for back in range(1, 13):
        left, right = end-timedelta(hours=6*back), end-timedelta(hours=6*(back-1))
        bn, bk = counts([r for r in current if left <= r.post.timestamp < right])
        if bn >= policy.sustained_bucket_n_min and bk/bn >= prior.mu+policy.sustained_rate_excess:
            sustained += 1
        else:
            break
    expected = float(np.mean([hn for hn, _ in valid_days]))*3 if valid_days else 0.0
    volume = n/expected if expected else None
    return AreaStats(n, k, theta, low, high, mean, sd, len(valid_days), valid, z, n24, k24,
                     acceleration, lift, intensity, sustained, volume)


def adjacency_boost(county: str, statistics: dict[str, AreaStats], neighbors: dict[str, tuple[str, ...]],
                    policy: Policy, reliable_counties: set[str] | None = None) -> tuple[float, int]:
    """Equal-weight mean of reliable contiguous neighbor lift; no invented edges."""
    reliable = [statistics[n] for n in neighbors[county]
                if statistics[n].baseline_valid and statistics[n].n >= policy.n_min and
                (reliable_counties is None or n in reliable_counties)]
    boost = float(np.mean([r.lift for r in reliable])) if reliable else 0.0
    elevated = sum(r.z is not None and r.z >= policy.neighbor_z_min for r in reliable)
    return boost, elevated
