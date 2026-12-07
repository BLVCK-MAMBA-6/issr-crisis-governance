"""Fixed synthetic scored-input simulations; never real people or model predictions."""

from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.geography import Geography
from src.schema import Post

ROOT = Path(__file__).resolve().parents[1]
AS_OF = datetime(2026, 8, 21, tzinfo=timezone.utc)
SCENARIOS = ("genuine_local_cluster", "rural_small_sample_noise", "statewide_news_shock", "coordinated_template_burst")
CLUSTER = ("01073", "01115", "01117")  # Jefferson, St. Clair and Shelby: real Census adjacency.
RURAL = "01131"  # Wilcox County; counts below are invented, not observations.
ATTACK = "01073"


def synthetic_calibration() -> dict:
    """Seven frozen 100-outcome bins with known artificial overconfidence (T=2)."""
    return {"origin": "SYNTHETIC_HELDOUT_BINARY_GRID_NOT_REAL_VALIDATION",
            "description": "Separate artificial calibration outcomes; never fit on the four evaluation windows.",
            "bins": [{"logit": round(2*math.log(p/(1-p)), 12), "positive": round(p*100), "total": 100}
                     for p in (0.05, 0.15, 0.30, 0.50, 0.70, 0.85, 0.95)]}


def _post(event: str, county: str, timestamp: datetime, high: bool, *, author: str | None = None,
          text: str | None = None) -> Post:
    """Create an invented record with consensus scores and varied dedup content."""
    digest = hashlib.sha256(event.encode()).hexdigest()
    # Unique context tokens prevent the ordinary synthetic stream from being a
    # copy-paste template itself. They are not a language-model accuracy benchmark.
    context = " ".join("context"+digest[i:i+8] for i in range(0, 48, 8))
    default_text = ("Feeling overwhelmed and seeking community support " if high else
                    "Discussing everyday routines and community activities ") + context
    p = 0.90 if high else 0.10
    return Post(event_id=event, author_hash=hashlib.sha256((author or event).encode()).hexdigest(),
                county_fips=county, timestamp=timestamp, text=text or default_text,
                primary_logit=2*math.log(p/(1-p)), lexical_prob=0.88 if high else 0.12,
                negative_sentiment=0.90 if high else 0.10)


def build_scenario(name: str, geography: Geography) -> tuple[list[Post], tuple[str, ...]]:
    """Generate 14 preceding history days plus a closed 72h current window."""
    if name not in SCENARIOS:
        raise ValueError(f"unknown scenario: {name}")
    start = AS_OF-timedelta(hours=72)
    posts: list[Post] = []
    counties = sorted(geography.names)
    targets = CLUSTER if name == "genuine_local_cluster" else ((RURAL,) if name == "rural_small_sample_noise"
              else (tuple(counties[:44]) if name == "statewide_news_shock" else (ATTACK,)))
    for county in counties:
        for day in range(14, 0, -1):
            for author in range(16):
                when = start-timedelta(days=day)+timedelta(minutes=30*author)
                event = f"{name}-{county}-history-{day}-{author}"
                posts.append(_post(event, county, when, author < 2))
        if name == "rural_small_sample_noise" and county == RURAL:
            for index in range(6):
                posts.append(_post(f"{name}-{county}-small-{index}", county,
                                   start+timedelta(hours=12*index, minutes=5), index < 4))
            continue
        elevated = county in targets and name in {"genuine_local_cluster", "statewide_news_shock"}
        for bucket in range(12):
            number = 6 if elevated else 4
            highs = (4 if bucket < 8 else 5) if elevated else (1 if bucket % 2 else 0)
            for author in range(number):
                event = f"{name}-{county}-current-{bucket}-{author}"
                when = start+timedelta(hours=6*bucket, minutes=10+author)
                posts.append(_post(event, county, when, author < highs))
    if name == "coordinated_template_burst":
        templates = ["Synthetic repeated lyric chain " + " ".join(f"verse{v}word{w}" for w in range(12))
                     for v in range(5)]
        for index in range(50):
            event = f"{name}-spam-{index}"
            posts.append(_post(event, ATTACK, AS_OF-timedelta(minutes=55-index), True,
                               author="synthetic-coordinated-author", text=templates[index % 5]))
    return posts, tuple(targets)
