"""Unit tests for the reconciliation core (the thesis novelty)."""

from ml.common.schemas import ClaimedFields, ObservedMetrics, Grade
from ml.reconciliation.report import build_report, pack_for_chain, to_markdown, SCALE
from ml.reconciliation.align import geodesic_polygon_area_ha


def _clean_case():
    claimed = ClaimedFields(
        registry_ref="VCS-CLEAN",
        project_type="REDD+",
        area_ha=1000,
        crediting_period_start=2019,
        total_claimed_credits=23000,
        claimed_baseline_deforestation_rate=0.011,
    )
    observed = ObservedMetrics(
        observed_forest_ha=980,
        geometric_area_ha=1000,
        forest_at_baseline_ha=1000,
        deforestation_ha_since_baseline=5,
        regional_reference_def_rate=0.01,
        biomass_tco2_low=400_000,
        biomass_tco2_high=490_000,
        years_elapsed=5,
        cloud_fraction=0.05,
    )
    return claimed, observed


def _overcredited_case():
    claimed = ClaimedFields(
        registry_ref="VCS-BAD",
        project_type="REDD+",
        area_ha=5000,
        crediting_period_start=2019,
        total_claimed_credits=1_000_000,
        claimed_baseline_deforestation_rate=0.04,
    )
    observed = ObservedMetrics(
        observed_forest_ha=2300,
        geometric_area_ha=5000,
        forest_at_baseline_ha=2500,
        deforestation_ha_since_baseline=300,
        regional_reference_def_rate=0.01,
        biomass_tco2_low=900_000,
        biomass_tco2_high=1_150_000,
        years_elapsed=5,
        cloud_fraction=0.1,
    )
    return claimed, observed


def _moderate_overcredit_case():
    """Over-credited but not saturated: observed avoided deforestation is positive, so credit
    inflation is a finite ratio and the propagated interval is informative (not pinned to the cap)."""
    claimed = ClaimedFields(
        registry_ref="VCS-MODERATE",
        project_type="REDD+",
        area_ha=1000,
        crediting_period_start=2019,
        total_claimed_credits=150_000,
        claimed_baseline_deforestation_rate=0.03,
    )
    observed = ObservedMetrics(
        observed_forest_ha=900,
        geometric_area_ha=1000,
        forest_at_baseline_ha=950,
        deforestation_ha_since_baseline=10,
        regional_reference_def_rate=0.02,
        biomass_tco2_low=900 * 242.0,
        biomass_tco2_high=900 * 565.0,
        years_elapsed=5,
        cloud_fraction=0.10,
        counterfactual_rate_sigma=0.005,
    )
    return claimed, observed


def test_clean_project_grades_a():
    claimed, observed = _clean_case()
    report = build_report(claimed, observed)
    assert report.grade == Grade.A, report.summary
    assert abs(report.credit_inflation_x - 1.0) < 0.2
    assert report.threat_overstatement_x < 1.25


def test_overcredited_project_is_flagged():
    claimed, observed = _overcredited_case()
    report = build_report(claimed, observed)
    assert report.grade in (Grade.C, Grade.D, Grade.Rejected), report.summary
    assert report.credit_inflation_x > 2.0
    assert report.threat_overstatement_x > 2.0  # 0.04 / 0.01 = 4x
    # The report is interpretable: there is a credit_inflation line.
    assert any(f.field == "credit_inflation" for f in report.fields)


def test_pack_for_chain_scales_integers():
    claimed, observed = _overcredited_case()
    report = build_report(claimed, observed)
    packed = pack_for_chain(report, "ipfs://report")
    assert packed["grade"] == int(report.grade)
    assert packed["creditInflationX"] == int(round(report.credit_inflation_x * SCALE))
    assert packed["reportHash"].startswith("0x") and len(packed["reportHash"]) == 66


def test_markdown_renders():
    claimed, observed = _overcredited_case()
    md = to_markdown(build_report(claimed, observed))
    assert "Grade" in md and "credit_inflation" in md
    assert "95% range" in md  # interval column is rendered


def test_uncertainty_intervals_bracket_the_point():
    """The 95% interval must contain the point estimate, and be non-degenerate when there is
    real input uncertainty (biomass band + cloud). Additive: the grade is unchanged."""
    claimed, observed = _moderate_overcredit_case()
    point = build_report(claimed, observed, uncertainty=False)
    report = build_report(claimed, observed, draws=4000, seed=0)

    assert report.grade == point.grade  # intervals do not move the grade
    lo, hi = report.credit_inflation_lo, report.credit_inflation_hi
    assert lo is not None and hi is not None
    assert lo <= report.credit_inflation_x <= hi
    assert hi > lo  # non-degenerate: the biomass band alone gives spread

    # The credit_inflation field mirrors the report-level interval.
    ci = next(f for f in report.fields if f.field == "credit_inflation")
    assert ci.delta_lo == lo and ci.delta_hi == hi


def test_sigma_ablation_attributes_width():
    """The emission-factor band should be a real contributor to the interval width; zeroing a
    source cannot widen the interval."""
    from ml.reconciliation.uncertainty import sigma_ablation

    claimed, observed = _moderate_overcredit_case()
    ab = sigma_ablation(claimed, observed, draws=4000, seed=0)
    assert ab["width_full"] >= ab["width_no_biomass_band"] - 1e-9
    assert ab["contrib_biomass_band"] is not None and ab["contrib_biomass_band"] > 0.0


def test_uncertainty_is_deterministic():
    """Seeded propagation must be reproducible so independent verifiers agree bit-for-bit."""
    claimed, observed = _moderate_overcredit_case()
    a = build_report(claimed, observed, draws=2000, seed=0)
    b = build_report(claimed, observed, draws=2000, seed=0)
    assert a.credit_inflation_lo == b.credit_inflation_lo
    assert a.credit_inflation_hi == b.credit_inflation_hi


def test_geodesic_area_roughly_correct():
    # ~1 km x 1 km box near the equator should be ~100 ha.
    ring = [(0.0, 0.0), (0.0090, 0.0), (0.0090, 0.0090), (0.0, 0.0090), (0.0, 0.0)]
    area = geodesic_polygon_area_ha(ring)
    assert 90 < area < 110, area
