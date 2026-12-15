"""LangGraph SharedState TypedDict with append-only reducers and WaveUpdateEvent."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel

from idea_board.domain.models import (
    CriticReview,
    FinalDecision,
    FinancialModelOutput,
    IdeaBrief,
    JudgeRubricOutput,
    NodeExecutionEvent,
    SearchResult,
    SpecialistReport,
)


class SharedState(TypedDict, total=False):
    """Typed LangGraph state shared across Board evaluation waves."""

    brief: IdeaBrief
    search_ledger: Annotated[list[SearchResult], operator.add]
    degraded_tools: Annotated[list[str], operator.add]
    node_events: Annotated[list[NodeExecutionEvent], operator.add]

    cto_report: SpecialistReport | None
    cmo_report: SpecialistReport | None
    cfo_report: SpecialistReport | None
    financial_model: FinancialModelOutput | None
    critic_review: CriticReview | None

    debate_round: int
    debate_not_completed: bool
    debate_targets: list[str]
    wave1_cto_figures: dict[str, float | None]
    wave1_cmo_figures: dict[str, float | None]

    judge_scores: JudgeRubricOutput | None
    final_decision: FinalDecision | None

    run_status: Literal["RUNNING", "COMPLETED", "INCOMPLETE"]
    failed_stage: str | None


class WaveUpdateEvent(BaseModel):
    """Streaming progress event yielded as each Board node completes."""

    wave: Literal[
        "wave_1",
        "wave_2",
        "wave_3",
        "wave_4_debate",
        "wave_5_decision",
        "incomplete",
    ]
    node_name: str
    status: Literal["OK", "RETRIED", "DEGRADED", "SKIPPED_BUDGET", "FAILED"]
    elapsed_seconds: float
    llm_calls_used: int
    search_calls_used: int
    state_snapshot: dict[str, Any]
    error_detail: str | None = None
