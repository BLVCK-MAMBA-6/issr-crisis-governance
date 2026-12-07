"""Integration assertions for the four fixed synthetic Alabama research cases."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import pytest

from src.pipeline import run_pipeline
from src.scenarios import AS_OF, CLUSTER
from src.schema import Policy


@pytest.mark.parametrize("name,expected", [
    ("genuine_local_cluster", "HUMAN_ESCALATION"),
    ("rural_small_sample_noise", "ABSTAIN_INSUFFICIENT_DATA"),
    ("statewide_news_shock", "WATCHLIST"),
    ("coordinated_template_burst", "AUTO_ARCHIVE"),
])
def test_scenario_targets(simulations, name, expected):
    _, targets, records = simulations[name]
    target_rows = [r for r in records if r.county_fips in targets]
    assert len(records) == 67
    assert len(target_rows) == len(targets)
    assert {r.state for r in target_rows} == {expected}


def test_actual_census_edges_support_cluster(geography):
    for county in CLUSTER:
        assert set(CLUSTER)-{county} <= set(geography.neighbors[county])


def test_rural_posterior_is_shrunk_but_not_called_a_negative(simulations):
    _, targets, rows = simulations["rural_small_sample_noise"]
    r = next(r for r in rows if r.county_fips == targets[0])
    assert r.spatial["n"] == 6 and r.spatial["k"] == 4
    assert r.spatial["mu0"] < r.spatial["theta"] < 4/6
    assert r.state != "AUTO_ARCHIVE"


def test_template_controls_collapse_fifty_submissions(simulations):
    _, targets, rows = simulations["coordinated_template_burst"]
    r = next(r for r in rows if r.county_fips == targets[0])
    assert r.quality["raw_posts"] == 98
    assert r.quality["duplicate_posts_removed"] == 45
    assert r.quality["burst_posts_capped"] == 4
    assert r.quality["effective_posts"] == 49
    assert r.quality["burst_authors"] == 1


def test_statewide_pattern_is_flagged_without_claiming_a_known_cause(simulations):
    _, targets, rows = simulations["statewide_news_shock"]
    assert len(targets) == 44
    selected = [r for r in rows if r.county_fips in targets]
    assert all("EXOGENOUS_STATEWIDE_SURGE" in r.suppression_flags for r in selected)
    assert all("CAUSE_UNVERIFIED" in r.suppression_flags for r in selected)
    assert all(r.spatial["state_z"] > 2.5 for r in selected)
    assert not any(r.state == "HUMAN_ESCALATION" for r in rows)


def test_input_order_does_not_change_results(simulations, geography, calibration):
    posts, _, expected = simulations["rural_small_sample_noise"]
    actual = run_pipeline(list(reversed(posts)), as_of=AS_OF, geography=geography,
                          calibration=calibration, scenario="rural_small_sample_noise")
    assert actual == expected


def test_unknown_county_and_unaligned_time_rejected(post_factory, geography, calibration):
    p = post_factory().model_copy(update={"county_fips": "01999"})
    with pytest.raises(ValueError, match="unknown"):
        run_pipeline([p], as_of=AS_OF, geography=geography, calibration=calibration)
    with pytest.raises(ValueError, match="boundary"):
        run_pipeline([], as_of=AS_OF+timedelta(minutes=1), geography=geography, calibration=calibration)


def test_cold_start_abstains_instead_of_inventing_zero_baselines(geography, calibration):
    rows = run_pipeline([], as_of=AS_OF, geography=geography, calibration=calibration)
    assert {r.state for r in rows} == {"ABSTAIN_INSUFFICIENT_DATA"}
    assert all(r.spatial["z"] is None for r in rows)
    assert all(r.spatial["empirical_prior"] is False for r in rows)


def test_synthetic_calibration_is_not_silently_reused_for_external_data(geography, calibration):
    with pytest.raises(ValueError, match="calibration"):
        run_pipeline([], as_of=AS_OF, geography=geography, calibration=calibration, synthetic=False)


def test_losing_adjacency_withholds_human_escalation(simulations, geography, calibration):
    posts, targets, _ = simulations["genuine_local_cluster"]
    graph = replace(geography, neighbors={c: () for c in geography.names})
    records = run_pipeline(posts, as_of=AS_OF, geography=graph, calibration=calibration)
    assert all(r.state != "HUMAN_ESCALATION" for r in records if r.county_fips in targets)


def test_uncertainty_really_prevents_counting_signals(simulations, geography, calibration):
    posts, targets, _ = simulations["genuine_local_cluster"]
    changed = [p.model_copy(update={"primary_logit": 0.0, "lexical_prob": 0.5})
               if p.county_fips in targets and p.timestamp >= AS_OF-timedelta(hours=72) else p for p in posts]
    records = run_pipeline(changed, as_of=AS_OF, geography=geography, calibration=calibration)
    for row in records:
        if row.county_fips in targets:
            assert row.state == "ABSTAIN_INSUFFICIENT_DATA"
            assert row.spatial["k"] == row.spatial["n"] == 0
            assert row.uncertainty["abstention_rate"] == 1.0
