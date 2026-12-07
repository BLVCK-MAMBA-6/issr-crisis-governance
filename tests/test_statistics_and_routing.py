"""Statistical definitions and independent state-machine invariants."""

from dataclasses import replace

import pytest
from scipy.stats import beta

from src.decision_engine import route
from src.external_events import SharedSurge, county_context, detect_shared_surge
from src.schema import Policy
from src.spatial_stats import AreaStats, Prior, adjacency_boost, area_statistics, counts, fit_prior, history_counts, posterior
from src.uncertainty import score_post
from src.scenarios import AS_OF
from datetime import timedelta


def elevated() -> AreaStats:
    return AreaStats(n=72, k=52, theta=0.6, ci_low=0.5, ci_high=0.7, baseline_mean=0.1,
                     baseline_sd=0.05, baseline_days=14, baseline_valid=True, z=5.0, n24=24, k24=20,
                     acceleration=1.0, lift=1.0, sentiment_intensity=0.9, sustained=3, volume_ratio=1.5)


def decide(stats=None, **changes):
    options = dict(spatial_boost=1.0, elevated_neighbors=2, abstention_rate=0.0, quality_loss=0.0,
                   surge=SharedSurge(False, 67, 3, (), 0.0), policy=Policy())
    options.update(changes)
    return route(stats or elevated(), **options)


def test_hand_calculated_beta_posterior_and_credible_interval():
    prior = Prior(0.1, 2.0, 18.0, True)
    mean, low, high = posterior(4, 6, prior)
    assert mean == pytest.approx(6/26)
    assert low == pytest.approx(beta.ppf(0.025, 6, 20))
    assert high == pytest.approx(beta.ppf(0.975, 6, 20))
    assert 0.1 < mean < 4/6


def test_prior_uses_empirical_moments_and_cold_start_is_explicit():
    p = Policy()
    prior = fit_prior({"a": [(1000, 100)], "b": [(1000, 500)]}, p)
    assert prior.mu == pytest.approx(600.5/2001)
    assert p.prior_strength_min <= prior.alpha+prior.beta <= p.prior_strength_max
    assert not fit_prior({}, p).empirical


@pytest.mark.parametrize("change", [{"n": 14}, {"ci_low": 0.0, "ci_high": 0.8}, {"baseline_valid": False}])
def test_insufficient_data_preempts_a_large_score(change):
    assert decide(replace(elevated(), **change)).state == "ABSTAIN_INSUFFICIENT_DATA"


def test_uncertain_fraction_threshold_is_strict():
    assert decide(abstention_rate=0.4).state == "HUMAN_ESCALATION"
    assert decide(abstention_rate=0.40001).state == "ABSTAIN_INSUFFICIENT_DATA"


@pytest.mark.parametrize("options,change", [({"elevated_neighbors": 0}, {}), ({}, {"sustained": 2}),
                                        ({}, {"volume_ratio": 1.0}), ({"quality_loss": 0.5}, {})])
def test_each_escalation_guard_can_withhold_escalation(options, change):
    assert decide(replace(elevated(), **change), **options).state == "WATCHLIST"


def test_normal_variance_is_archived():
    stats = replace(elevated(), lift=0.0, acceleration=0.0, z=0.1, sustained=0, volume_ratio=1.0)
    assert decide(stats, spatial_boost=0.0, elevated_neighbors=0).state == "AUTO_ARCHIVE"


def test_shared_surge_dampens_and_caps_routing():
    surge = SharedSurge(True, 67, 44, ("01001", "01003", "01005"), 8.0)
    assert county_context(4.0, surge, Policy()) == (0.5, 0.35)
    assert decide(surge=surge).state == "WATCHLIST"
    # An unusually high local ratio during a shared surge is not dismissed as news.
    assert decide(replace(elevated(), z=20.0), surge=surge).state == "WATCHLIST"


def test_shared_surge_requires_wide_noncontiguous_evidence(geography):
    stats = {c: elevated() for c in geography.names}
    state = replace(elevated(), z=4.0)
    all_counties = set(stats)
    surge = detect_shared_surge(stats, state, geography.neighbors, all_counties, Policy())
    assert surge.detected
    assert len(surge.independent_counties) == 3
    assert not detect_shared_surge(stats, replace(state, z=2.5), geography.neighbors, all_counties, Policy()).detected
    assert not detect_shared_surge(stats, state, geography.neighbors, set(list(stats)[:3]), Policy()).detected


def test_latest_author_vote_and_late_uncertainty(post_factory, calibration):
    a = post_factory("first", author="same")
    b = post_factory("last", author="same", high=False, timestamp=a.timestamp+timedelta(minutes=1))
    rows = [score_post(p, calibration, Policy()) for p in [a, b]]
    assert counts(rows) == (1, 0)
    uncertain = b.model_copy(update={"primary_logit": 0.0, "lexical_prob": 0.5})
    assert counts([rows[0], score_post(uncertain, calibration, Policy())]) == (0, 0)


def test_multi_county_author_is_not_assigned_a_home_by_guessing(post_factory, calibration):
    a = post_factory("a", author="same", county="01073")
    b = post_factory("b", author="same", county="01117")
    assert counts([score_post(p, calibration, Policy()) for p in [a, b]]) == (0, 0)


def test_window_boundaries_exclude_future_and_baseline_is_strictly_earlier(post_factory, calibration):
    start = AS_OF-timedelta(hours=72)
    posts = [post_factory("history", timestamp=start-timedelta(seconds=1)),
             post_factory("current", timestamp=start), post_factory("future", timestamp=AS_OF)]
    rows = [score_post(p, calibration, Policy()) for p in posts]
    history = history_counts(rows, start, Policy())
    assert sum(n for n, _ in history) == 1
    result = area_statistics(rows, AS_OF, history, Prior(0.1, 2, 18, True), Policy())
    assert result.n == result.k == 1
    assert not result.baseline_valid


def test_adjacency_is_a_weighted_mean_and_ignores_unreliable_neighbors():
    stats = {"a": elevated(), "b": elevated(), "c": replace(elevated(), lift=0.0)}
    neighbors = {"a": ("b", "c")}
    assert adjacency_boost("a", stats, neighbors, Policy())[0] == 0.5
    assert adjacency_boost("a", stats, neighbors, Policy(), {"c"})[0] == 0.0
