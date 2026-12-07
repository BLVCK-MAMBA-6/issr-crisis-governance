"""Flag widespread shared surges without claiming to know their real-world cause."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from src.schema import Policy
from src.spatial_stats import AreaStats


@dataclass(frozen=True)
class SharedSurge:
    """Shared geographic context; 'exogenous' is an unverified suppression label."""

    detected: bool
    covered_counties: int
    elevated_counties: int
    independent_counties: tuple[str, ...]
    state_z: float | None


def detect_shared_surge(statistics: dict[str, AreaStats], statewide: AreaStats,
                        neighbors: dict[str, tuple[str, ...]], reliable: set[str],
                        policy: Policy) -> SharedSurge:
    """Require statewide Z, broad coverage and pairwise non-contiguous evidence."""
    elevated = sorted(c for c in reliable if statistics[c].z is not None and
                      statistics[c].z >= policy.statewide_county_z_min)
    independent: tuple[str, ...] = ()
    for group in combinations(elevated, policy.statewide_nonadjacent_min):
        if all(b not in neighbors[a] for a, b in combinations(group, 2)):
            independent = group
            break
    fraction = len(elevated)/len(reliable) if reliable else 0.0
    detected = (statewide.baseline_valid and statewide.z is not None and
                statewide.z > policy.statewide_z_min and
                len(reliable) >= policy.statewide_coverage_min and
                len(elevated) >= policy.statewide_elevated_min and
                fraction >= policy.statewide_elevated_fraction_min and bool(independent))
    return SharedSurge(detected, len(reliable), len(elevated), independent, statewide.z)


def county_context(z: float | None, surge: SharedSurge, policy: Policy) -> tuple[float | None, float]:
    """Return R=Z_county/max(Z_state,1) and the declared dampening multiplier."""
    ratio = z/max(surge.state_z if surge.state_z is not None else 0.0, 1.0) if z is not None else None
    shared_like = surge.detected and ratio is not None and ratio <= policy.county_state_ratio_max
    return ratio, policy.statewide_multiplier if shared_like else 1.0
