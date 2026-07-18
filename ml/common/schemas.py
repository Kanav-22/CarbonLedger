"""Shared data schemas for the Carbon Ledger ML pipeline.

Dataclasses (zero external dependency) so the reconciliation core is runnable and testable
without installing the heavy ML stack. The FastAPI service layer can wrap these with pydantic
at its boundary if desired.

Grade mirrors contracts/libraries/DiscrepancyTypes.sol::Grade.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import IntEnum
from typing import Optional, List, Tuple, Dict, Any


class Grade(IntEnum):
    Pending = 0
    A = 1
    B = 2
    C = 3
    D = 4
    Rejected = 5


@dataclass
class ClaimedFields:
    """Modality B output — what the Project Design Document *claims*."""

    registry_ref: str
    project_type: str  # "REDD+" | "ARR" | "IFM"
    area_ha: float
    crediting_period_start: int  # baseline year
    total_claimed_credits: float  # total tCO2e claimed over the period
    estimated_annual_er_tco2: Optional[float] = None
    claimed_baseline_deforestation_rate: Optional[float] = None  # fraction/yr, e.g. 0.04
    location_centroid: Optional[Tuple[float, float]] = None  # (lat, lon)
    # per-field extraction confidence (0..1)
    confidence: Dict[str, float] = field(default_factory=dict)


@dataclass
class ObservedMetrics:
    """Modality A output — what the satellite *shows* for the same polygon/time window."""

    observed_forest_ha: float
    geometric_area_ha: float
    forest_at_baseline_ha: float
    deforestation_ha_since_baseline: float
    regional_reference_def_rate: float  # matched-counterfactual fraction/yr (ASSUMPTION)
    biomass_tco2_low: float
    biomass_tco2_high: float
    years_elapsed: int
    cloud_fraction: float = 0.0  # 0..1
    # --- Uncertainty sources for interval propagation (all optional, default => no spread) ---
    # 1-sigma fractional error on the observed forest area. If None it is derived from
    # cloud_fraction (a cloud-free Hansen composite => 0 => the area axis contributes no spread).
    forest_obs_sigma_frac: Optional[float] = None
    # 1-sigma absolute error (fraction/yr) on the counterfactual deforestation rate, e.g. the
    # synthetic control's pre-treatment RMSE expressed as a rate. 0 => a point counterfactual.
    counterfactual_rate_sigma: float = 0.0


@dataclass
class FieldDiscrepancy:
    """One interpretable line of the report: claimed vs observed for a single field."""

    field: str
    claimed: Optional[float]
    observed: Optional[float]
    delta: float  # signed normalized delta or ratio (see `metric`)
    metric: str  # "ratio" (1.0 = match) or "fraction" (0.0 = match)
    direction: str  # "over" | "under" | "match"
    confidence: float
    explanation: str
    assumption: bool = False  # True => depends on a contested assumption (e.g. additionality)
    # Optional 95% interval on `delta` from end-to-end uncertainty propagation (None => point only).
    delta_lo: Optional[float] = None
    delta_hi: Optional[float] = None


@dataclass
class DiscrepancyReport:
    """The full interpretable report (machine + ready for human rendering)."""

    registry_ref: str
    grade: Grade
    fields: List[FieldDiscrepancy]
    summary: str
    # headline scalars surfaced on-chain (raw, unscaled)
    area_delta: float
    threat_overstatement_x: float
    credit_inflation_x: float
    avoided_delta: float
    baseline_forest_fraction: float
    confidence: float
    # Optional 95% intervals on the headline scalars (end-to-end uncertainty propagation).
    # The grade is still computed on the point (mean) values; these are reported alongside so a
    # single threshold is not the whole story, and are anchored on-chain via the report hash.
    area_delta_lo: Optional[float] = None
    area_delta_hi: Optional[float] = None
    credit_inflation_lo: Optional[float] = None
    credit_inflation_hi: Optional[float] = None
    avoided_delta_lo: Optional[float] = None
    avoided_delta_hi: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["grade"] = int(self.grade)
        return d
