"""Boundary and oracle checks for deduplication and raw-event burst detection."""

from datetime import timedelta
import random

import pytest

from src.quality_filter import filter_posts, jaccard, normalize_text
from src.schema import Policy


def test_normalization_and_symbol_only_posts():
    assert normalize_text("HELLO,  World! https://example.org") == "hello world url"
    assert normalize_text("🙂") != normalize_text("🙁")
    assert normalize_text("café") == normalize_text("cafe\u0301")


def test_exact_and_near_duplicates(post_factory):
    text = " ".join(f"word{i}" for i in range(20))
    a = post_factory("a", text=text)
    b = post_factory("b", text=text.upper(), timestamp=a.timestamp+timedelta(minutes=1))
    c = post_factory("c", text=text+" extra", timestamp=a.timestamp+timedelta(minutes=2))
    result = filter_posts([c, b, a], Policy())
    assert [p.event_id for p in result.retained] == ["a"]
    assert result.duplicate_ids == {"b", "c"}


def test_strict_jaccard_threshold(post_factory):
    common = [f"x{i}" for i in range(17)]
    a = post_factory("a", text=" ".join(common))
    b = post_factory("b", text=" ".join(common+["other1", "other2", "other3"]))
    assert jaccard(frozenset(a.text.split()), frozenset(b.text.split())) == 0.85
    assert len(filter_posts([a, b], Policy()).retained) == 2


def test_cluster_anchor_expires_and_does_not_chain_forever(post_factory):
    a = post_factory("a", text="repeated phrase")
    b = post_factory("b", text=a.text, timestamp=a.timestamp+timedelta(hours=71))
    c = post_factory("c", text=a.text, timestamp=a.timestamp+timedelta(hours=72))
    assert [p.event_id for p in filter_posts([a, b, c], Policy()).retained] == ["a", "c"]


@pytest.mark.parametrize("number,expected", [(5, 5), (6, 1), (50, 1)])
def test_burst_is_strictly_more_than_five_and_caps_distinct_templates(post_factory, number, expected):
    first = post_factory("first")
    rows = [post_factory(str(i), author="same", timestamp=first.timestamp+timedelta(minutes=i % 50))
            for i in range(number)]
    result = filter_posts(rows, Policy())
    assert len(result.retained) == expected
    assert not result.duplicate_ids


def test_one_hour_left_boundary_is_excluded(post_factory):
    a = post_factory("a")
    rows = [post_factory(str(i), author="same", timestamp=a.timestamp) for i in range(5)]
    rows.append(post_factory("six", author="same", timestamp=a.timestamp+timedelta(hours=1)))
    assert len(filter_posts(rows, Policy()).retained) == 6


def test_cap_resets_in_next_six_hour_bucket(post_factory):
    a = post_factory("a")
    rows = [post_factory(f"{bucket}-{i}", author="same", timestamp=a.timestamp+timedelta(hours=bucket, minutes=i))
            for bucket in [0, 6] for i in range(6)]
    result = filter_posts(rows, Policy())
    assert len(result.retained) == 2
    assert len(result.capped_ids) == 10


def test_duplicate_input_event_ids_rejected(post_factory):
    a = post_factory()
    with pytest.raises(ValueError, match="event_id"):
        filter_posts([a, a], Policy())


def test_prefix_index_matches_exhaustive_representative_oracle(post_factory):
    rng = random.Random(471)
    rows = []
    for i in range(120):
        tokens = rng.sample([f"word{k}" for k in range(30)], 12)
        if i % 3 == 0 and rows:
            tokens = rows[-1].text.split()+[f"addition{i}"]
        rows.append(post_factory(str(i), text=" ".join(tokens)))
    expected = []
    for row in sorted(rows, key=lambda p: (p.timestamp, p.event_id)):
        tokens = frozenset(normalize_text(row.text).split())
        if not any(jaccard(tokens, frozenset(normalize_text(other.text).split())) > 0.85 for other in expected):
            expected.append(row)
    actual = filter_posts(list(reversed(rows)), Policy())
    assert [p.event_id for p in actual.retained] == [p.event_id for p in expected]
