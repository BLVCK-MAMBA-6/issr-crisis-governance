"""Strict scores, geography membership, time and policy constraints."""

from datetime import datetime
import json

import pytest
from pydantic import ValidationError

from src.schema import Policy, Post


@pytest.mark.parametrize("changes", [
    {"primary_logit": None}, {"primary_prob": 0.9}, {"lexical_prob": 1.1},
    {"primary_logit": float("nan")}, {"author_hash": "raw_username"},
    {"timestamp": datetime(2026, 1, 1)}, {"text": "   "}, {"county_fips": "12001"},
])
def test_invalid_posts_rejected(post_factory, changes):
    data = post_factory().model_dump()
    data.update(changes)
    with pytest.raises(ValidationError):
        Post.model_validate(data)


def test_json_scores_accept_probability_and_reject_unknown_fields(post_factory):
    data = post_factory().model_dump(mode="json")
    data["primary_logit"] = None
    data["primary_prob"] = 0.9
    assert Post.model_validate_json(json.dumps(data)).primary_prob == 0.9
    data["username"] = "must-not-be-accepted"
    with pytest.raises(ValidationError):
        Post.model_validate_json(json.dumps(data))


@pytest.mark.parametrize("changes", [{"low_probability": 0.8}, {"watch_score": 0.9},
                                     {"prior_strength_min": 200.0}, {"statewide_nonadjacent_min": 15}])
def test_contradictory_policy_rejected(changes):
    with pytest.raises(ValidationError):
        Policy(**changes)
