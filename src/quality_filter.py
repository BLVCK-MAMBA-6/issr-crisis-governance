"""Deterministic 72h template clustering and contribution caps, in memory only."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.schema import Policy, Post


def normalize_text(text: str) -> str:
    """Normalize for deduplication only; never alter classifier inputs or dialect."""
    value = unicodedata.normalize("NFKC", text).casefold()
    value = re.sub(r"https?://\S+", " url ", value)
    tokens = re.findall(r"\w+", value, flags=re.UNICODE)
    # Preserve symbol-only posts rather than mapping all emoji to an empty key.
    return " ".join(tokens) if tokens else " ".join(value.split())


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    """Return exact token-set Jaccard similarity with an empty-set convention."""
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def bucket_start(time: datetime, hours: int = 6) -> datetime:
    """Align an aware UTC timestamp to a fixed UTC bucket."""
    return time.replace(hour=(time.hour // hours) * hours, minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class QualityResult:
    """Internal retained rows and removal identities, never a public user ledger."""

    raw: tuple[Post, ...]
    retained: tuple[Post, ...]
    duplicate_ids: frozenset[str]
    capped_ids: frozenset[str]
    burst_buckets: frozenset[tuple[str, datetime]]


def filter_posts(posts: list[Post], policy: Policy) -> QualityResult:
    """Cluster against the earliest retained representative, then cap bursts.

    A cluster's anchor expires after 72h; copies do not extend it indefinitely.
    This is representative-based clustering, not transitive connected components.
    A global token ordering plus the Jaccard prefix filter finds candidates;
    every candidate is checked with exact Jaccard (> threshold, not >=).
    Burst detection uses raw events before deduplication and (t-1h,t] windows.
    The cap applies to completed 6h author buckets that contain a detected burst.
    """
    ordered = sorted(posts, key=lambda p: (p.timestamp, p.event_id))
    if len({p.event_id for p in ordered}) != len(ordered):
        raise ValueError("event_id must be unique; do not replay an event twice")
    normalized = [normalize_text(p.text) for p in ordered]
    token_sets = [frozenset(s.split()) for s in normalized]
    frequencies = Counter(t for tokens in token_sets for t in tokens)

    def prefix(tokens: frozenset[str]) -> tuple[str, ...]:
        size = len(tokens) - math.ceil(policy.jaccard_threshold * len(tokens)) + 1
        return tuple(sorted(tokens, key=lambda t: (frequencies[t], t))[:size])

    active: dict[int, tuple[Post, frozenset[str], str, tuple[str, ...]]] = {}
    expiry: deque[int] = deque()
    exact: dict[str, int] = {}
    index: dict[str, set[int]] = defaultdict(set)
    duplicate_ids: set[str] = set()
    kept: list[Post] = []
    for i, post in enumerate(ordered):
        while expiry and post.timestamp - active[expiry[0]][0].timestamp >= timedelta(hours=72):
            old = expiry.popleft()
            _, _, digest, keys = active.pop(old)
            exact.pop(digest, None)
            for key in keys:
                index[key].discard(old)
                if not index[key]:
                    del index[key]
        digest = hashlib.sha256(normalized[i].encode("utf-8")).hexdigest()
        keys = prefix(token_sets[i])
        candidates = set().union(*(index.get(key, set()) for key in keys)) if keys else set()
        duplicate = digest in exact
        if not duplicate:
            for other in sorted(candidates):
                other_tokens = active[other][1]
                ratio = min(len(token_sets[i]), len(other_tokens)) / max(len(token_sets[i]), len(other_tokens), 1)
                if ratio > policy.jaccard_threshold and jaccard(token_sets[i], other_tokens) > policy.jaccard_threshold:
                    duplicate = True
                    break
        if duplicate:
            duplicate_ids.add(post.event_id)
            continue
        active[i] = (post, token_sets[i], digest, keys)
        expiry.append(i)
        exact[digest] = i
        for key in keys:
            index[key].add(i)
        kept.append(post)

    recent: dict[str, deque[datetime]] = defaultdict(deque)
    bursts: set[tuple[str, datetime]] = set()
    for post in ordered:
        queue = recent[post.author_hash]
        while queue and queue[0] <= post.timestamp - timedelta(hours=1):
            queue.popleft()
        queue.append(post.timestamp)
        if len(queue) > policy.burst_limit_per_hour:
            bursts.add((post.author_hash, bucket_start(post.timestamp)))
    counts: Counter[tuple[str, datetime]] = Counter()
    capped: set[str] = set()
    retained: list[Post] = []
    for post in kept:
        key = (post.author_hash, bucket_start(post.timestamp))
        counts[key] += 1
        if key in bursts and counts[key] > policy.burst_author_cap_per_bucket:
            capped.add(post.event_id)
        else:
            retained.append(post)
    return QualityResult(tuple(ordered), tuple(retained), frozenset(duplicate_ids), frozenset(capped), frozenset(bursts))
