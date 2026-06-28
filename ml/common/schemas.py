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

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["grade"] = int(self.grade)
        return d
