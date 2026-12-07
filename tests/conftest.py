"""Small scored-input factories and cached, network-free scenario integrations."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from src.geography import load_geography
from src.pipeline import run_pipeline
from src.scenarios import AS_OF, SCENARIOS, _post, build_scenario, synthetic_calibration
from src.schema import Policy
from src.uncertainty import fit_temperature


@pytest.fixture(scope="session")
def geography():
    return load_geography()


@pytest.fixture(scope="session")
def calibration():
    return fit_temperature(synthetic_calibration())


@pytest.fixture
def post_factory():
    def create(event="one", county="01073", timestamp=None, high=True, author=None, text=None):
        return _post(event, county, timestamp or datetime(2026, 8, 20, tzinfo=timezone.utc), high,
                     author=author, text=text)
    return create


@pytest.fixture(scope="session")
def simulations(geography, calibration):
    results = {}
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden in simulations")), \
         patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden in simulations")):
        for name in SCENARIOS:
            posts, targets = build_scenario(name, geography)
            records = run_pipeline(posts, as_of=AS_OF, geography=geography, calibration=calibration, scenario=name)
            results[name] = (posts, targets, records)
    return results
