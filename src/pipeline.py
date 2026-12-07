"""Offline orchestration and the boundary that strips all post-level identities."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta

import numpy as np

from src import __version__
from src.audit import fingerprint
from src.decision_engine import insufficient_reasons, route
from src.external_events import detect_shared_surge
from src.geography import Geography
from src.quality_filter import filter_posts
from src.schema import DecisionRecord, Policy, Post
from src.spatial_stats import adjacency_boost, area_statistics, fit_prior, history_counts
from src.uncertainty import Calibration, ScoredPost, score_post


def _without_conflicting_locations(rows: list[ScoredPost]) -> tuple[list[ScoredPost], set[str]]:
    """Exclude multi-county author tokens in a voting window without inferring residence."""
    locations: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        locations[row.post.author_hash].add(row.post.county_fips)
    bad = {author for author, counties in locations.items() if len(counties) > 1}
    removed = {r.post.event_id for r in rows if r.post.author_hash in bad}
    return [r for r in rows if r.post.event_id not in removed], removed


def _rounded(values: dict) -> dict:
    """Round public floating-point metrics to a declared eight-decimal precision."""
    return {k: round(v, 8) if type(v) is float else v for k, v in values.items()}


def run_pipeline(posts: list[Post], *, as_of: datetime, geography: Geography, calibration: Calibration,
                 policy: Policy | None = None, scenario: str = "custom", synthetic: bool = True) -> list[DecisionRecord]:
    """Analyze one closed 72h window and 14 strictly earlier history days.

    All event text and author tokens remain local to this function and helpers.
    Returned records contain only county aggregates. No current clock, network,
    model download, user-profile export or intervention side effect is used.
    """
    policy = policy or Policy()
    if as_of.tzinfo is None or as_of.utcoffset() != timedelta(0):
        raise ValueError("as_of must be aware UTC")
    if as_of.hour % 6 or as_of.minute or as_of.second or as_of.microsecond:
        raise ValueError("as_of must be a completed UTC 6-hour boundary")
    if not synthetic and calibration.origin.startswith("SYNTHETIC"):
        raise ValueError("external inputs require a separate, appropriate calibration artifact")
    if any(p.county_fips not in geography.names for p in posts):
        raise ValueError("input contains an unknown Alabama county")
    start = as_of-timedelta(hours=72)
    history_start = start-timedelta(days=14)
    selected = [p for p in posts if history_start <= p.timestamp < as_of]
    quality = filter_posts(selected, policy)
    scored = {p.event_id: score_post(p, calibration, policy) for p in quality.raw}
    retained = [scored[p.event_id] for p in quality.retained]
    analysis: list[ScoredPost] = []
    ambiguous_ids: set[str] = set()
    periods = [(start-timedelta(days=d), start-timedelta(days=d-1)) for d in range(14, 0, -1)]
    periods.append((start, as_of))
    for left, right in periods:
        rows, removed = _without_conflicting_locations([r for r in retained if left <= r.post.timestamp < right])
        analysis.extend(rows)
        ambiguous_ids.update(removed)
    by_county: dict[str, list[ScoredPost]] = {c: [] for c in geography.names}
    for row in analysis:
        by_county[row.post.county_fips].append(row)
    histories = {c: history_counts(rows, start, policy) for c, rows in by_county.items()}
    prior = fit_prior(histories, policy)
    statistics = {c: area_statistics(rows, as_of, histories[c], prior, policy) for c, rows in by_county.items()}
    statewide = area_statistics(analysis, as_of, history_counts(analysis, start, policy), prior, policy)
    current = {c: [r for r in rows if start <= r.post.timestamp < as_of] for c, rows in by_county.items()}
    abstention = {c: sum(r.verdict == "ABSTAIN_UNCERTAIN" for r in rows)/len(rows) if rows else 0.0
                  for c, rows in current.items()}
    reliable = {c for c in geography.names if not insufficient_reasons(statistics[c], abstention[c], policy)}
    surge = detect_shared_surge(statistics, statewide, geography.neighbors, reliable, policy)
    policy_digest = fingerprint(policy.model_dump())
    input_digest = fingerprint([p.model_dump(mode="json") for p in sorted(posts, key=lambda p: (p.timestamp, p.event_id))])
    records: list[DecisionRecord] = []
    for county in geography.names:
        raw = [p for p in quality.raw if p.county_fips == county and start <= p.timestamp < as_of]
        raw_ids = {p.event_id for p in raw}
        duplicates = len(raw_ids & quality.duplicate_ids)
        caps = len(raw_ids & quality.capped_ids)
        ambiguous = len(raw_ids & ambiguous_ids)
        removed = duplicates+caps+ambiguous
        loss = removed/len(raw) if raw else 0.0
        boost, neighbor_count = adjacency_boost(county, statistics, geography.neighbors, policy, reliable)
        decision = route(statistics[county], spatial_boost=boost, elevated_neighbors=neighbor_count,
                         abstention_rate=abstention[county], quality_loss=loss, surge=surge, policy=policy)
        flags = list(decision.flags)
        if duplicates:
            flags.append("TEMPLATE_DUPLICATES_REMOVED")
        if caps:
            flags.append("BURST_CONTRIBUTIONS_CAPPED")
        if ambiguous:
            flags.append("CONFLICTING_COUNTY_TOKENS_EXCLUDED")
        rows = current[county]

        def mean(field: str) -> float | None:
            return float(np.mean([getattr(r, field) for r in rows])) if rows else None

        burst_authors = {author for author, bucket in quality.burst_buckets
                         if start <= bucket < as_of and any(p.author_hash == author for p in raw)}
        record = DecisionRecord(
            scenario=scenario, county_fips=county, county_name=geography.names[county],
            window_start=start.isoformat(), window_end=as_of.isoformat(), synthetic=synthetic,
            state=decision.state, composite_score=round(decision.score, 8), undampened_score=round(decision.raw_score, 8),
            suppression_flags=sorted(flags), rationale=list(decision.reasons),
            quality=_rounded({"raw_posts": len(raw), "raw_distinct_authors": len({p.author_hash for p in raw}),
                              "deduplicated_posts": len(raw)-duplicates, "effective_posts": len(rows),
                              "duplicate_posts_removed": duplicates, "burst_posts_capped": caps,
                              "conflicting_county_posts_excluded": ambiguous, "burst_authors": len(burst_authors),
                              "removed_fraction": loss}),
            uncertainty=_rounded({"raw_uncertain_posts": sum(scored[p.event_id].verdict == "ABSTAIN_UNCERTAIN" for p in raw),
                                  "uncertain_posts": sum(r.verdict == "ABSTAIN_UNCERTAIN" for r in rows),
                                  "abstention_rate": abstention[county], "mean_probability": mean("probability"),
                                  "mean_raw_probability": mean("raw_probability"), "mean_entropy_nats": mean("entropy"),
                                  "mean_disagreement": mean("disagreement"), "temperature": calibration.temperature}),
            spatial=_rounded({**asdict(statistics[county]), "mu0": prior.mu, "alpha0": prior.alpha, "beta0": prior.beta,
                              "empirical_prior": prior.empirical, "adjacency_boost": boost,
                              "elevated_neighbors": neighbor_count, "state_z": statewide.z,
                              "county_state_ratio": decision.ratio, "suppression_multiplier": decision.multiplier,
                              "covered_counties": surge.covered_counties, "elevated_counties": surge.elevated_counties,
                              "noncontiguous_evidence_count": len(surge.independent_counties)}),
            calibration_id=calibration.artifact_id, policy_sha256=policy_digest, input_sha256=input_digest,
            geography_sha256=geography.sha256, engine_version=__version__)
        records.append(record)
    return records
