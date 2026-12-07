"""Strict input/configuration contracts and aggregate-only public output."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
State = Literal["ABSTAIN_INSUFFICIENT_DATA", "AUTO_ARCHIVE", "WATCHLIST", "HUMAN_ESCALATION"]


class StrictModel(BaseModel):
    """Reject extra fields, coercion surprises and nonfinite numbers."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Post(StrictModel):
    """Ephemeral upstream input; never exported as a decision or user profile.

    Scores are binary high-distress-versus-other scores. Convert a multiclass
    model's high-distress probability upstream before supplying primary_prob.
    negative_sentiment is an upstream intensity in [0,1], not computed here.
    """

    event_id: str = Field(min_length=1)
    author_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    county_fips: str = Field(pattern=r"^01\d{3}$")
    timestamp: datetime
    text: str = Field(min_length=1)
    primary_logit: float | None = None
    primary_prob: Probability | None = None
    lexical_prob: Probability
    negative_sentiment: Probability

    @field_validator("timestamp")
    @classmethod
    def utc_only(cls, value: datetime) -> datetime:
        """Require an explicit UTC timestamp, independent of the host timezone."""
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError("timestamp must be timezone-aware UTC")
        return value

    @model_validator(mode="after")
    def one_primary(self) -> Post:
        """A binary logit or a probability is required, never both."""
        if (self.primary_logit is None) == (self.primary_prob is None):
            raise ValueError("provide exactly one of primary_logit or primary_prob")
        if not self.text.strip():
            raise ValueError("text must not be blank")
        return self


class Policy(StrictModel):
    """Illustrative research thresholds, not empirically certified cutoffs."""

    window_hours: Literal[72] = 72
    bucket_hours: Literal[6] = 6
    history_days: Literal[14] = 14
    jaccard_threshold: float = Field(default=0.85, gt=0, lt=1)
    burst_limit_per_hour: int = Field(default=5, ge=1)
    burst_author_cap_per_bucket: int = Field(default=1, ge=1)
    entropy_max_nats: float = Field(default=0.60, ge=0, le=0.6931471805599453)
    disagreement_max: Probability = 0.25
    high_probability: Probability = 0.70
    low_probability: Probability = 0.30
    n_min: int = Field(default=15, ge=1)
    credible_width_max: Probability = 0.35
    abstention_max: Probability = 0.40
    baseline_day_n_min: int = Field(default=5, ge=1)
    baseline_sd_floor: float = Field(default=0.05, gt=0)
    prior_strength_min: float = Field(default=5.0, gt=0)
    prior_strength_max: float = Field(default=100.0, gt=0)
    lift_scale: float = Field(default=0.20, gt=0)
    acceleration_scale: float = Field(default=0.20, gt=0)
    watch_score: Probability = 0.40
    escalate_score: Probability = 0.70
    escalate_z: float = Field(default=2.5, gt=0)
    neighbor_z_min: float = Field(default=2.0, gt=0)
    minimum_elevated_neighbors: int = Field(default=1, ge=1)
    sustained_buckets: int = Field(default=3, ge=1, le=12)
    sustained_bucket_n_min: int = Field(default=4, ge=1)
    sustained_rate_excess: Probability = 0.15
    escalation_volume_ratio: float = Field(default=1.2, gt=0)
    escalation_quality_loss_max: Probability = 0.35
    statewide_z_min: float = Field(default=2.5, gt=0)
    statewide_county_z_min: float = Field(default=2.0, gt=0)
    statewide_elevated_min: int = Field(default=40, ge=3, le=67)
    statewide_elevated_fraction_min: Probability = 0.60
    statewide_nonadjacent_min: int = Field(default=3, ge=2, le=4)
    statewide_coverage_min: int = Field(default=40, ge=3, le=67)
    county_state_ratio_max: float = Field(default=1.5, gt=0)
    statewide_multiplier: Probability = 0.35

    @model_validator(mode="after")
    def ordered_thresholds(self) -> Policy:
        """Prevent contradictory gates and improper empirical priors."""
        if self.low_probability >= self.high_probability:
            raise ValueError("low_probability must be below high_probability")
        if self.watch_score >= self.escalate_score:
            raise ValueError("watch_score must be below escalate_score")
        if self.prior_strength_min > self.prior_strength_max:
            raise ValueError("prior strength limits are reversed")
        return self


class DecisionRecord(StrictModel):
    """Only county-level statistics and configuration references leave the engine."""

    scenario: str
    county_fips: str
    county_name: str
    window_start: str
    window_end: str
    synthetic: bool
    state: State
    composite_score: Probability
    undampened_score: Probability
    suppression_flags: list[str]
    rationale: list[str]
    quality: dict[str, int | float]
    uncertainty: dict[str, int | float | None]
    spatial: dict[str, int | float | bool | None]
    calibration_id: str
    policy_sha256: str
    input_sha256: str
    geography_sha256: str
    engine_version: str
