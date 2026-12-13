"""Deterministic URL-provenance citation gatekeeper for Claims and FinancialInputs."""

from __future__ import annotations

from idea_board.domain.models import Claim, FinancialInput, InputProvenance, SearchResult


def _ledger_url_set(search_ledger: list[SearchResult]) -> set[str]:
    """Build exact case-sensitive raw URL allowlist from search_ledger."""
    return {item.url for item in search_ledger if item.url}


def validate_claims(
    claims: list[Claim],
    search_ledger: list[SearchResult],
    *,
    allow_computed: bool = False,
) -> tuple[list[Claim], int]:
    """Validate Claim provenance against search_ledger and return (claims, caught_count)."""
    allowed_urls = _ledger_url_set(search_ledger)
    validated: list[Claim] = []
    hallucinated_caught = 0

    for claim in claims:
        if claim.evidence_type == "COMPUTED":
            if allow_computed and claim.formula_name:
                validated.append(claim)
            else:
                validated.append(
                    claim.model_copy(
                        update={
                            "evidence_type": "ASSUMPTION",
                            "confidence": "LOW",
                            "formula_name": None,
                            "source_url": None,
                        }
                    )
                )
            continue

        if claim.evidence_type == "SOURCED":
            stripped_url = claim.source_url.strip() if claim.source_url else ""
            if stripped_url and stripped_url in allowed_urls:
                validated.append(claim.model_copy(update={"source_url": stripped_url}))
            else:
                hallucinated_caught += 1
                validated.append(
                    claim.model_copy(
                        update={
                            "evidence_type": "ASSUMPTION",
                            "source_url": None,
                            "confidence": "LOW",
                            "downgraded_from_sourced": True,
                        }
                    )
                )
            continue

        validated.append(claim.model_copy(update={"source_url": None, "formula_name": None}))

    return validated, hallucinated_caught


def validate_financial_inputs(
    inputs: list[FinancialInput],
    search_ledger: list[SearchResult],
) -> tuple[list[FinancialInput], int]:
    """Validate SOURCED FinancialInput URLs against search_ledger before CFO modeling."""
    allowed_urls = _ledger_url_set(search_ledger)
    validated: list[FinancialInput] = []
    hallucinated_caught = 0

    for inp in inputs:
        if inp.provenance == InputProvenance.SOURCED:
            stripped_url = inp.source_url.strip() if inp.source_url else ""
            if stripped_url and stripped_url in allowed_urls:
                validated.append(inp.model_copy(update={"source_url": stripped_url}))
            else:
                hallucinated_caught += 1
                validated.append(
                    inp.model_copy(
                        update={
                            "provenance": InputProvenance.ASSUMPTION,
                            "source_url": None,
                        }
                    )
                )
        else:
            validated.append(inp)

    return validated, hallucinated_caught
