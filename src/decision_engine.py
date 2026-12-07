"""An explicit research-routing state machine with no intervention integration."""

from __future__ import annotations

from dataclasses import dataclass

from src.external_events import SharedSurge, county_context
from src.schema import Policy, State
from src.spatial_stats import AreaStats


@dataclass(frozen=True)
class Routing:
    """Public aggregate decision ingredients and human-readable reasons."""

    state: State
    score: float
    raw_score: float
    ratio: float | None
    multiplier: float
    flags: tuple[str, ...]
    reasons: tuple[str, ...]


def insufficient_reasons(stats: AreaStats, abstention_rate: float, policy: Policy) -> list[str]:
    """Apply data sufficiency before considering any elevation score."""
    reasons: list[str] = []
    if stats.n < policy.n_min:
        reasons.append(f"Only {stats.n} decisive distinct authors; minimum is {policy.n_min}.")
    if stats.ci_high-stats.ci_low > policy.credible_width_max:
        reasons.append("The 95% posterior credible interval is wider than the allowed limit.")
    if abstention_rate > policy.abstention_max:
        reasons.append("More than the allowed fraction of retained posts is uncertain.")
    if not stats.baseline_valid:
        reasons.append("Fourteen complete pre-window baseline days with sufficient support are unavailable.")
    return reasons


def route(stats: AreaStats, *, spatial_boost: float, elevated_neighbors: int,
          abstention_rate: float, quality_loss: float, surge: SharedSurge, policy: Policy) -> Routing:
    """Calculate C and route in priority order: insufficiency, shared shock, local.

    A shared surge caps elevated counties at WATCHLIST even when their ratio is
    unusually high; humans must assess simultaneous genuine local distress.
    Shared timing alone cannot identify celebrity news or an external cause.
    """
    raw = min(1.0, max(0.0, 0.55*stats.lift + 0.25*stats.acceleration + 0.20*spatial_boost))
    ratio, multiplier = county_context(stats.z, surge, policy)
    score = raw*multiplier
    flags: list[str] = []
    if surge.detected:
        flags.extend(["EXOGENOUS_STATEWIDE_SURGE", "CAUSE_UNVERIFIED"])
    if multiplier < 1:
        flags.append("SHARED_SURGE_DAMPENED")
    reasons = insufficient_reasons(stats, abstention_rate, policy)
    if reasons:
        return Routing("ABSTAIN_INSUFFICIENT_DATA", score, raw, ratio, multiplier, tuple(flags), tuple(reasons))
    if surge.detected and stats.z is not None and stats.z >= policy.statewide_county_z_min:
        return Routing("WATCHLIST", score, raw, ratio, multiplier, tuple(flags),
                       ("Broad non-contiguous shared elevation; local escalation withheld pending human context review.",
                        "The shared pattern does not establish a news cause or rule out genuine statewide need."))
    failures: list[str] = []
    if score < policy.escalate_score:
        failures.append("composite score below escalation threshold")
    if stats.z is None or stats.z < policy.escalate_z:
        failures.append("county elevation below Z threshold")
    if elevated_neighbors < policy.minimum_elevated_neighbors:
        failures.append("insufficient reliable contiguous-neighbor support")
    if stats.sustained < policy.sustained_buckets:
        failures.append("elevation not sustained across the required completed 6h buckets")
    if stats.volume_ratio is None or stats.volume_ratio < policy.escalation_volume_ratio:
        failures.append("distinct-author volume did not exceed its historical baseline")
    if quality_loss > policy.escalation_quality_loss_max:
        failures.append("too much raw input was removed by distortion controls")
    if surge.covered_counties < policy.statewide_coverage_min:
        failures.append("insufficient statewide geographic coverage")
    if not failures:
        return Routing("HUMAN_ESCALATION", score, raw, ratio, multiplier, tuple(flags),
                       ("Sufficient calibrated evidence, sustained elevation, increased volume and reliable contiguous-neighbor support.",
                        "Queue aggregate evidence for an authorized human reviewer; no emergency action is triggered."))
    if score >= policy.watch_score or (stats.z is not None and stats.z >= policy.neighbor_z_min):
        return Routing("WATCHLIST", score, raw, ratio, multiplier, tuple(flags),
                       ("Heightened aggregate monitoring; escalation gates not satisfied: " + "; ".join(failures) + ".",))
    return Routing("AUTO_ARCHIVE", score, raw, ratio, multiplier, tuple(flags),
                   ("No qualifying localized elevation after quality and uncertainty controls; retain aggregate research receipt.",))
