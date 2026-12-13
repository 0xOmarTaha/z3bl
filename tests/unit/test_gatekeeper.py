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
