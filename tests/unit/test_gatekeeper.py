"""Offline unit tests for URL-existence citation gatekeeper."""

from __future__ import annotations

from idea_board.domain.gatekeeper import validate_claims, validate_financial_inputs
from idea_board.domain.models import Claim, FinancialInput, InputProvenance, SearchResult


def _ledger(*urls: str) -> list[SearchResult]:
    return [
        SearchResult(
            query="saas pricing",
            url=u,
            title="Source",
            snippet="Snippet",
            provider="tavily",
            role="cmo",
        )
        for u in urls
    ]


def test_exact_url_match_after_outer_strip_preserves_sourced_claim() -> None:
    ledger = _ledger("https://Example.com/Pricing?ref=1")
    claim = Claim(
        statement="Competitor charges $49/month.",
        evidence_type="SOURCED",
        source_url="  https://Example.com/Pricing?ref=1  ",
        confidence="HIGH",
    )
    validated, caught = validate_claims([claim], ledger)
    assert caught == 0
    assert validated[0].evidence_type == "SOURCED"
    assert validated[0].downgraded_from_sourced is False
    assert validated[0].source_url == "https://Example.com/Pricing?ref=1"


def test_trailing_slash_mismatch_downgrades_sourced_claim() -> None:
    ledger = _ledger("https://example.com/pricing")
    claim = Claim(
        statement="Competitor charges $49/month.",
        evidence_type="SOURCED",
        source_url="https://example.com/pricing/",
        confidence="HIGH",
    )
    validated, caught = validate_claims([claim], ledger)
    assert caught == 1
    assert validated[0].evidence_type == "ASSUMPTION"
    assert validated[0].confidence == "LOW"
    assert validated[0].source_url is None
    assert validated[0].downgraded_from_sourced is True


def test_query_parameter_mismatch_downgrades_sourced_claim() -> None:
    ledger = _ledger("https://example.com/pricing?plan=pro")
    claim = Claim(
        statement="Competitor charges $49/month.",
        evidence_type="SOURCED",
        source_url="https://example.com/pricing",
        confidence="HIGH",
    )
    validated, caught = validate_claims([claim], ledger)
    assert caught == 1
    assert validated[0].evidence_type == "ASSUMPTION"
    assert validated[0].confidence == "LOW"
    assert validated[0].downgraded_from_sourced is True


def test_case_mismatch_downgrades_sourced_claim() -> None:
    ledger = _ledger("https://example.com/Pricing")
    claim = Claim(
        statement="Competitor charges $49/month.",
        evidence_type="SOURCED",
        source_url="https://example.com/pricing",
        confidence="MEDIUM",
    )
    validated, caught = validate_claims([claim], ledger)
    assert caught == 1
    assert validated[0].evidence_type == "ASSUMPTION"
    assert validated[0].confidence == "LOW"


def test_sourced_claim_without_url_downgrades_and_counts() -> None:
    claim = Claim(
        statement="Market grows 20% YoY.",
        evidence_type="SOURCED",
        source_url=None,
        confidence="HIGH",
    )
    validated, caught = validate_claims([claim], _ledger("https://example.com"))
    assert caught == 1
    assert validated[0].evidence_type == "ASSUMPTION"
    assert validated[0].confidence == "LOW"
    assert validated[0].downgraded_from_sourced is True


def test_llm_self_assigned_computed_claim_downgrades_to_low_assumption() -> None:
    claim = Claim(
        statement="LTV is $1200.",
        evidence_type="COMPUTED",
        formula_name="ltv_usd",
        confidence="HIGH",
    )
    validated, caught = validate_claims([claim], [], allow_computed=False)
    assert caught == 0
    assert validated[0].evidence_type == "ASSUMPTION"
    assert validated[0].confidence == "LOW"
    assert validated[0].formula_name is None
    assert validated[0].downgraded_from_sourced is False


def test_validate_financial_inputs_downgrades_unlisted_sourced_input() -> None:
    ledger = _ledger("https://example.com/real")
    inputs = [
        FinancialInput(
            name="price_monthly_usd",
            value=49.0,
            provenance=InputProvenance.SOURCED,
            source_url="https://example.com/hallucinated",
        ),
        FinancialInput(
            name="cac_usd",
            value=150.0,
            provenance=InputProvenance.SOURCED,
            source_url="https://example.com/real",
        ),
    ]
    validated, caught = validate_financial_inputs(inputs, ledger)
    assert caught == 1
    assert validated[0].provenance == InputProvenance.ASSUMPTION
    assert validated[0].source_url is None
    assert validated[1].provenance == InputProvenance.SOURCED
    assert validated[1].source_url == "https://example.com/real"


def test_domain_models_normalize_llm_enum_and_literal_casing() -> None:
    from idea_board.domain.models import (
        Blocker,
        BlockerCategory,
        Challenge,
        DimensionScore,
        SpecialistReport,
        Veto,
    )

    claim = Claim(
        statement="Verified pricing.",
        evidence_type="sourced",  # type: ignore[arg-type]
        confidence="low",  # type: ignore[arg-type]
        source_url="https://example.com/p",
    )
    assert claim.evidence_type == "SOURCED"
    assert claim.confidence == "LOW"

    report = SpecialistReport(role="CMO", summary="ok")  # type: ignore[arg-type]
    assert report.role == "cmo"

    blocker = Blocker(
        category="NEGATIVE_UNIT_ECONOMICS",  # type: ignore[arg-type]
        target_role="CFO",  # type: ignore[arg-type]
        description="LTV < CAC",
    )
    assert blocker.category == BlockerCategory.NEGATIVE_UNIT_ECONOMICS
    assert blocker.target_role == "cfo"

    veto = Veto(veto_id="v1", blocker=blocker, status="open")  # type: ignore[arg-type]
    assert veto.status == "OPEN"

    ch = Challenge(target_role="CMO", severity="high", question="Explain CAC?")  # type: ignore[arg-type]
    assert ch.target_role == "cmo"
    assert ch.severity == "HIGH"

    dim = DimensionScore(score=40, band="Weak", rationale="Weak economics")  # type: ignore[arg-type]
    assert dim.band == "Weak (26-50)"


def test_financial_input_and_cfo_extraction_normalize_and_filter_nulls() -> None:
    from idea_board.graph.nodes import _CFOInputExtraction

    extracted = _CFOInputExtraction.model_validate(
        {
            "inputs": [
                {"name": " price_monthly_usd ", "value": 49.0, "provenance": "Sourced", "source_url": "https://a.com"},
                {"name": "cac_usd", "value": 120.0, "provenance": "Assumption", "rationale": "proxy"},
                {"name": "monthly_churn_rate", "value": 0.04, "provenance": "estimated", "rationale": "bench"},
                {"name": "monthly_infra_usd", "value": 50.0, "provenance": "Defaulted"},
                {"name": "build_cost_usd", "value": None, "provenance": "ASSUMPTION"},
                {"name": "unknown_metric", "value": 999.0, "provenance": "ASSUMPTION"},
            ]
        }
    )
    assert [i.name for i in extracted.inputs] == [
        "price_monthly_usd",
        "cac_usd",
        "monthly_churn_rate",
        "monthly_infra_usd",
    ]
    assert [i.provenance for i in extracted.inputs] == [
        InputProvenance.SOURCED,
        InputProvenance.ASSUMPTION,
        InputProvenance.ASSUMPTION,
        InputProvenance.DEFAULTED_ASSUMPTION,
    ]
