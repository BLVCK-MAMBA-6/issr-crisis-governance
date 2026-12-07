"""Check binary calibration arithmetic, entropy and independent rejection gates."""

import math

import pytest

from src.schema import Policy
from src.scenarios import synthetic_calibration
from src.uncertainty import binary_entropy, calibrated_probability, fit_temperature, score_post


def test_temperature_fit_recovers_known_artificial_overconfidence(calibration):
    assert calibration.temperature == pytest.approx(2.0, abs=1e-5)
    assert calibration.n == 700
    assert calibration.nll_after < calibration.nll_before
    assert calibration.brier_after < calibration.brier_before
    assert fit_temperature(synthetic_calibration()) == calibration


@pytest.mark.parametrize("p", [0.0, 0.1, 0.5, 0.9, 1.0])
def test_probability_conversion_and_endpoints(p):
    assert calibrated_probability(temperature=1.0, probability=p) == pytest.approx(p)


def test_logit_temperature_formula():
    assert calibrated_probability(temperature=2.0, z=2*math.log(9)) == pytest.approx(0.9)
    assert binary_entropy(0.5) == pytest.approx(math.log(2))
    assert binary_entropy(0.0) == binary_entropy(1.0) == 0


def test_entropy_and_disagreement_are_separate_rejection_reasons(post_factory, calibration):
    base = post_factory()
    ambiguous = base.model_copy(update={"primary_logit": 0.0, "lexical_prob": 0.5})
    disagreement = base.model_copy(update={"lexical_prob": 0.05})
    assert score_post(ambiguous, calibration, Policy()).verdict == "ABSTAIN_UNCERTAIN"
    assert score_post(disagreement, calibration, Policy()).verdict == "ABSTAIN_UNCERTAIN"
    assert score_post(base, calibration, Policy()).verdict == "HIGH"
    assert score_post(post_factory(high=False), calibration, Policy()).verdict == "LOW"


@pytest.mark.parametrize("temperature", [0, -1, float("nan"), float("inf")])
def test_invalid_temperature(temperature):
    with pytest.raises(ValueError):
        calibrated_probability(temperature=temperature, z=1.0)


def test_invalid_calibration_counts():
    data = synthetic_calibration()
    data["bins"][0]["positive"] = 101
    with pytest.raises(ValueError):
        fit_temperature(data)
