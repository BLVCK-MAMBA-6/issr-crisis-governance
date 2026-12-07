"""Binary temperature fitting and an explicit entropy/disagreement abstention gate."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import entr, expit, logit

from src.schema import Policy, Post


@dataclass(frozen=True)
class Calibration:
    """A frozen calibration artifact fitted separately from scoring windows."""

    temperature: float
    artifact_id: str
    origin: str
    n: int
    nll_before: float
    nll_after: float
    brier_before: float
    brier_after: float


@dataclass(frozen=True)
class ScoredPost:
    """Ephemeral post-level decision; only aggregated summaries are exported."""

    post: Post
    probability: float
    raw_probability: float
    entropy: float
    disagreement: float
    verdict: Literal["HIGH", "LOW", "ABSTAIN_UNCERTAIN"]


def binary_entropy(probability: float) -> float:
    """Shannon entropy in natural-log units; H(0)=H(1)=0."""
    if not 0 <= probability <= 1:
        raise ValueError("probability outside [0,1]")
    return float(entr(probability) + entr(1 - probability))


def calibrated_probability(*, temperature: float, z: float | None = None,
                           probability: float | None = None) -> float:
    """Scale a binary logit; supplied probabilities are converted with logit(p)."""
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be finite and positive")
    if (z is None) == (probability is None):
        raise ValueError("provide one logit or probability")
    if z is not None and not np.isfinite(z):
        raise ValueError("logit must be finite")
    if probability is not None and not 0 <= probability <= 1:
        raise ValueError("probability outside [0,1]")
    value = z if z is not None else float(logit(probability))
    return float(expit(value / temperature))


def fit_temperature(artifact: dict) -> Calibration:
    """Fit weighted binary NLL to labeled calibration bins, not evaluated posts.

    Example bins specify a logit, a positive count and a total count. Report
    calibration-set NLL/Brier changes without claiming external calibration.
    """
    rows = artifact["bins"]
    if not rows:
        raise ValueError("empty calibration set")
    for row in rows:
        if (type(row["logit"]) not in {int, float} or not np.isfinite(row["logit"]) or
                type(row["total"]) is not int or row["total"] <= 0):
            raise ValueError("invalid calibration bin")
        if type(row["positive"]) is not int or not 0 <= row["positive"] <= row["total"]:
            raise ValueError("invalid positive count")
    logits = np.array([r["logit"] for r in rows], dtype=float)
    totals = np.array([r["total"] for r in rows], dtype=float)
    positives = np.array([r["positive"] for r in rows], dtype=float)
    if positives.sum() == 0 or positives.sum() == totals.sum():
        raise ValueError("calibration requires both outcome classes")

    def nll(log_temperature: float) -> float:
        z = logits / np.exp(log_temperature)
        # log(1+exp(z)) - y*z is stable for very large logits.
        return float(np.sum(totals * np.logaddexp(0, z) - positives * z) / totals.sum())

    result = minimize_scalar(nll, bounds=(-3.0, 3.0), method="bounded", options={"xatol": 1e-10})
    if not result.success:
        raise ValueError("temperature fit failed")
    temperature = round(float(np.exp(result.x)), 10)

    def brier(t: float) -> float:
        p = expit(logits / t)
        return float(np.sum(positives * (1-p)**2 + (totals-positives) * p**2) / totals.sum())

    digest = hashlib.sha256(json.dumps(artifact, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return Calibration(temperature, digest, artifact["origin"], int(totals.sum()), nll(0.0),
                       nll(float(np.log(temperature))), brier(1.0), brier(temperature))


def score_post(post: Post, calibration: Calibration, policy: Policy) -> ScoredPost:
    """Abstain on entropy, disagreement or the uncommitted probability band."""
    p = calibrated_probability(temperature=calibration.temperature, z=post.primary_logit,
                               probability=post.primary_prob)
    raw = calibrated_probability(temperature=1.0, z=post.primary_logit, probability=post.primary_prob)
    entropy = binary_entropy(p)
    disagreement = abs(p - post.lexical_prob)
    verdict: Literal["HIGH", "LOW", "ABSTAIN_UNCERTAIN"] = "ABSTAIN_UNCERTAIN"
    if entropy <= policy.entropy_max_nats and disagreement <= policy.disagreement_max:
        if p >= policy.high_probability:
            verdict = "HIGH"
        elif p <= policy.low_probability:
            verdict = "LOW"
    return ScoredPost(post, p, raw, entropy, disagreement, verdict)
