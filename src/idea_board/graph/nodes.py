"""LangGraph node implementations for Waves 1-5, Debate Round, and failure handling."""

from __future__ import annotations

import inspect
import time
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from idea_board.config import (
    CRITIC_REASONING_KWARGS,
    FAST_EXTRACT_KWARGS,
    MAX_CMO_SEARCHES,
    MAX_CTO_SEARCHES,
    STANDARD_REASONING_KWARGS,
    URL_CHECK_DISCLOSURE,
)
from idea_board.domain.cfo_engine import compute_financial_model
from idea_board.domain.gatekeeper import validate_claims, validate_financial_inputs
from idea_board.domain.models import (
    CFO_INPUT_KEYS,
    CriticReview,
    FinalDecision,
    FinancialInput,
    InputProvenance,
    JudgeRubricOutput,
    NodeExecutionEvent,
    SearchResult,
    SpecialistReport,
)
from idea_board.domain.scoring import resolve_verdict
from idea_board.graph.state import SharedState
from idea_board.llm.budget import BudgetExceededError, NodeTimeoutError, RunBudgetGuard
from idea_board.llm.prompts import (
    build_ceo_messages,
    build_cfo_extraction_messages,
    build_cfo_interpretation_messages,
    build_critic_messages,
    build_critic_reeval_messages,
    build_neutral_judge_messages,
    build_query_gen_messages,
    build_rebuttal_messages,
    build_specialist_messages,
)
from idea_board.tools.search import SearchClient


class _QueryPlan(BaseModel):
    queries: list[str] = Field(default_factory=list)


class _CFOInputExtraction(BaseModel):
    inputs: list[FinancialInput] = Field(default_factory=list)

    @field_validator("inputs", mode="before")
    @classmethod
    def _filter_null_or_unknown_inputs(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        filtered: list[Any] = []
        for item in value:
            if isinstance(item, dict):
                if item.get("value") is None:
                    continue
                raw_name = item.get("name")
                if isinstance(raw_name, str) and raw_name.strip().lower() not in CFO_INPUT_KEYS:
                    continue
            filtered.append(item)
        return filtered


class _CEOSynthesis(BaseModel):
    executive_summary: str
    unblock_or_kill_criteria: list[str] = Field(default_factory=list)


def compute_numeric_inputs_changed(
    prior_figures: dict[str, float | None],
    new_figures: dict[str, float | None],
) -> bool:
    """Compute numeric_inputs_changed strictly in Python across the 5 CFO keys."""
    for key in CFO_INPUT_KEYS:
        old_val = prior_figures.get(key)
        new_val = new_figures.get(key)
        if (old_val is None) != (new_val is None):
            return True
        if old_val is not None and new_val is not None:
            if abs(float(new_val) - float(old_val)) > 1e-6:
                return True
    return False


def _mark_open_vetoes_standing(critic_review: CriticReview | None) -> CriticReview | None:
    if critic_review is None:
        return None
    updated_vetoes = [
        v.model_copy(
            update={
                "status": "STANDING",
                "resolution_note": v.resolution_note
                or "Debate Round did not complete; open Veto remains STANDING.",
            }
        )
        if v.status == "OPEN"
        else v
        for v in critic_review.vetoes
    ]
    return critic_review.model_copy(update={"vetoes": updated_vetoes})


def _force_claims_low_assumption(report: SpecialistReport) -> SpecialistReport:
    downgraded = [
        c.model_copy(
            update={
                "evidence_type": "ASSUMPTION",
                "confidence": "LOW",
                "source_url": None,
                "formula_name": None,
            }
        )
        for c in report.claims
    ]
    return report.model_copy(update={"claims": downgraded})


def _normalize_critic_reeval(
    prior_review: CriticReview,
    updated: CriticReview,
) -> CriticReview:
    """Promote any OPEN or omitted prior_review Vetoes to STANDING deterministically."""
    normalized_vetoes = []
    seen_ids: set[str] = set()
    for veto in updated.vetoes:
        seen_ids.add(veto.veto_id)
        if veto.status == "OPEN":
            normalized_vetoes.append(
                veto.model_copy(
                    update={
                        "status": "STANDING",
                        "resolution_note": veto.resolution_note
                        or "Veto remained unresolved after Debate Round; marked STANDING.",
                    }
                )
            )
        else:
            normalized_vetoes.append(veto)

    for prior_veto in prior_review.vetoes:
        if prior_veto.veto_id in seen_ids:
            continue
        if prior_veto.status in ("OPEN", "STANDING"):
            normalized_vetoes.append(
                prior_veto.model_copy(
                    update={
                        "status": "STANDING",
                        "resolution_note": prior_veto.resolution_note
                        or "Veto omitted from Critic re-evaluation; preserved as STANDING.",
                    }
                )
            )
        else:
            normalized_vetoes.append(prior_veto)

    return updated.model_copy(update={"vetoes": normalized_vetoes})


class BoardNodes:
    """Container binding LLM client, SearchClient, and RunBudgetGuard to LangGraph nodes."""

    def __init__(
        self,
        *,
        llm_client: Any,
        search_client: SearchClient,
        budget: RunBudgetGuard,
        degrade_search: bool = False,
    ) -> None:
        self.llm = llm_client
        self.search = search_client
        self.budget = budget
        self.degrade_search = degrade_search

    def _call_structured(
        self,
        schema: Any,
        *,
        messages: list[dict[str, str]],
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        reserved: bool,
        node_name: str,
        node_start: float,
        start_on_fallback: bool = False,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "messages": messages,
            "budget": self.budget,
            "temperature": temperature,
            "chat_template_kwargs": chat_template_kwargs,
            "reserved": reserved,
            "node_name": node_name,
        }
        try:
            sig = inspect.signature(self.llm.invoke_structured)
            params = sig.parameters
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            if has_var_kw or "node_start" in params:
                kwargs["node_start"] = node_start
            if has_var_kw or "start_on_fallback" in params:
                kwargs["start_on_fallback"] = start_on_fallback
        except (TypeError, ValueError):
            pass
        return self.llm.invoke_structured(schema, **kwargs)

    def _invoke_core_step(
        self,
        schema: Any,
        *,
        messages: list[dict[str, str]],
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        reserved: bool,
        node_name: str,
        stage_start: float,
        already_retried: bool,
    ) -> tuple[Any, bool]:
        """Run one core LLM step and retry once on fallback path on NodeTimeoutError."""
        try:
            res = self._call_structured(
                schema,
                messages=messages,
                temperature=temperature,
                chat_template_kwargs=chat_template_kwargs,
                reserved=reserved,
                node_name=node_name,
                node_start=stage_start,
                start_on_fallback=False,
            )
            return res, already_retried
        except NodeTimeoutError as primary_exc:
            if not already_retried and self.budget.can_spend_unreserved(calls=1):
                retry_start = self.budget.start_node()
                try:
                    res = self._call_structured(
                        schema,
                        messages=messages,
                        temperature=temperature,
                        chat_template_kwargs=chat_template_kwargs,
                        reserved=False,
                        node_name=node_name,
                        node_start=retry_start,
                        start_on_fallback=True,
                    )
                except NodeTimeoutError as retry_exc:
                    raise NodeTimeoutError(
                        f"{primary_exc} || Retry fallback failed: {retry_exc}"
                    ) from retry_exc
                return res, True
            raise

    def _run_wave1_specialist(
        self,
        state: SharedState,
        role: Literal["cto", "cmo"],
    ) -> dict[str, Any]:
        brief = state["brief"]
        node_name = f"{role}_node"
        max_q = MAX_CTO_SEARCHES if role == "cto" else MAX_CMO_SEARCHES
        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        search_before = self.budget.primary_search_calls
        retry_before = self.budget.search_retry_calls
        fallback_before = self.budget.fallback_search_calls

        status: Literal["OK", "RETRIED", "DEGRADED", "SKIPPED_BUDGET", "FAILED"] = "OK"
        retried = False
        try:
            q_plan, retried = self._invoke_core_step(
                _QueryPlan,
                messages=build_query_gen_messages(role, brief, max_q),
                temperature=0.1,
                chat_template_kwargs=FAST_EXTRACT_KWARGS,
                reserved=False,
                node_name=f"{role}_query_node",
                stage_start=stage_start,
                already_retried=retried,
            )
            results, degraded = self.search.search_queries(
                role,
                q_plan.queries[:max_q],
                budget=self.budget,
                degrade_search=self.degrade_search,
            )
            self.budget.check_node_timeout(stage_start, node_name)

            synth_start = self.budget.start_node()
            report, retried = self._invoke_core_step(
                SpecialistReport,
                messages=build_specialist_messages(role, brief, results),
                temperature=0.2,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=False,
                node_name=node_name,
                stage_start=synth_start,
                already_retried=retried,
            )
            report = report.model_copy(
                update={"role": role, "numeric_inputs_changed": False}
            )

            validated_claims, caught = validate_claims(
                report.claims, results, allow_computed=False
            )
            report = report.model_copy(update={"claims": validated_claims})

            if degraded:
                if not results:
                    report = _force_claims_low_assumption(report)
                status = "DEGRADED"
            elif retried:
                status = "RETRIED"

            event = NodeExecutionEvent(
                node_name=node_name,
                wave="wave_1",
                llm_calls=self.budget.llm_calls_used - calls_before,
                search_calls=self.budget.primary_search_calls - search_before,
                search_retry_calls=self.budget.search_retry_calls - retry_before,
                fallback_search_calls=self.budget.fallback_search_calls - fallback_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                hallucinated_citations_caught=caught,
                status=status,
            )
            return {
                f"{role}_report": report,
                f"wave1_{role}_figures": dict(report.numeric_figures),
                "search_ledger": results,
                "degraded_tools": degraded,
                "node_events": [event],
            }
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            error_detail = str(exc)
        else:
            error_detail = None

        event = NodeExecutionEvent(
            node_name=node_name,
            wave="wave_1",
            llm_calls=max(0, self.budget.llm_calls_used - calls_before),
            search_calls=max(0, self.budget.primary_search_calls - search_before),
            search_retry_calls=max(0, self.budget.search_retry_calls - retry_before),
            fallback_search_calls=max(
                0, self.budget.fallback_search_calls - fallback_before
            ),
            latency_seconds=round(time.monotonic() - t0, 4),
            hallucinated_citations_caught=0,
            status="FAILED",
            error_detail=error_detail,
        )
        return {"node_events": [event]}

    def cto_node(self, state: SharedState) -> dict[str, Any]:
        return self._run_wave1_specialist(state, "cto")

    def cmo_node(self, state: SharedState) -> dict[str, Any]:
        return self._run_wave1_specialist(state, "cmo")

    def wave1_join(self, state: SharedState) -> dict[str, Any]:
        for ev in state.get("node_events", []):
            if ev.wave == "wave_1" and ev.status == "FAILED":
                return {"run_status": "INCOMPLETE", "failed_stage": ev.node_name}
        return {}

    def cfo_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        cto_report = state["cto_report"]
        cmo_report = state["cmo_report"]
        ledger = state.get("search_ledger", [])
        assert cto_report is not None and cmo_report is not None

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        retried = False
        try:
            extracted, retried = self._invoke_core_step(
                _CFOInputExtraction,
                messages=build_cfo_extraction_messages(brief, cto_report, cmo_report, ledger),
                temperature=0.0,
                chat_template_kwargs=FAST_EXTRACT_KWARGS,
                reserved=False,
                node_name="cfo_extract_node",
                stage_start=stage_start,
                already_retried=retried,
            )
            validated_inputs, caught_inputs = validate_financial_inputs(extracted.inputs, ledger)
            financial_model = compute_financial_model(brief, validated_inputs)

            interp_start = self.budget.start_node()
            cfo_report, retried = self._invoke_core_step(
                SpecialistReport,
                messages=build_cfo_interpretation_messages(brief, financial_model),
                temperature=0.2,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=False,
                node_name="cfo_node",
                stage_start=interp_start,
                already_retried=retried,
            )
            validated_claims, caught_claims = validate_claims(
                cfo_report.claims, ledger, allow_computed=False
            )
            cfo_report = cfo_report.model_copy(
                update={
                    "role": "cfo",
                    "claims": validated_claims + list(financial_model.computed_claims),
                    "numeric_figures": {inp.name: inp.value for inp in financial_model.inputs},
                }
            )
            event = NodeExecutionEvent(
                node_name="cfo_node",
                wave="wave_2",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                hallucinated_citations_caught=caught_inputs + caught_claims,
                status="RETRIED" if retried else "OK",
            )
            return {
                "cfo_report": cfo_report,
                "financial_model": financial_model,
                "node_events": [event],
            }
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            error_detail = str(exc)
        else:
            error_detail = None

        event = NodeExecutionEvent(
            node_name="cfo_node",
            wave="wave_2",
            llm_calls=max(0, self.budget.llm_calls_used - calls_before),
            latency_seconds=round(time.monotonic() - t0, 4),
            status="FAILED",
            error_detail=error_detail,
        )
        return {
            "run_status": "INCOMPLETE",
            "failed_stage": "cfo_node",
            "node_events": [event],
        }

    def critic_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        cto_report = state["cto_report"]
        cmo_report = state["cmo_report"]
        cfo_report = state["cfo_report"]
        financial_model = state["financial_model"]
        assert cto_report and cmo_report and cfo_report and financial_model

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            review, retried = self._invoke_core_step(
                CriticReview,
                messages=build_critic_messages(
                    brief, cto_report, cmo_report, cfo_report, financial_model
                ),
                temperature=0.2,
                chat_template_kwargs=CRITIC_REASONING_KWARGS,
                reserved=False,
                node_name="critic_node",
                stage_start=stage_start,
                already_retried=False,
            )
            event = NodeExecutionEvent(
                node_name="critic_node",
                wave="wave_3",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                status="RETRIED" if retried else "OK",
            )
            return {"critic_review": review, "node_events": [event]}
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            error_detail = str(exc)
        else:
            error_detail = None

        event = NodeExecutionEvent(
            node_name="critic_node",
            wave="wave_3",
            llm_calls=max(0, self.budget.llm_calls_used - calls_before),
            latency_seconds=round(time.monotonic() - t0, 4),
            status="FAILED",
            error_detail=error_detail,
        )
        return {
            "run_status": "INCOMPLETE",
            "failed_stage": "critic_node",
            "node_events": [event],
        }

    def debate_admit_node(self, state: SharedState) -> dict[str, Any]:
        review = state["critic_review"]
        assert review is not None
        targets: list[str] = []
        for veto in review.vetoes:
            if veto.status == "OPEN" and veto.blocker.target_role not in targets:
                targets.append(veto.blocker.target_role)
        for ch in review.challenges:
            if ch.severity == "HIGH" and ch.target_role not in targets:
                targets.append(ch.target_role)

        needed_calls = (
            (1 if "cto" in targets else 0)
            + (1 if "cmo" in targets else 0)
            + (1 if ("cfo" in targets or "cto" in targets or "cmo" in targets) else 0)
            + 1  # critic_reeval_node
        )
        if not self.budget.can_admit_debate(needed_calls):
            updated_review = _mark_open_vetoes_standing(review)
            event = NodeExecutionEvent(
                node_name="debate_admit_node",
                wave="wave_4_debate",
                llm_calls=0,
                latency_seconds=0.0,
                status="SKIPPED_BUDGET",
            )
            return {
                "critic_review": updated_review,
                "debate_round": 0,
                "debate_not_completed": True,
                "debate_targets": [],
                "node_events": [event],
            }
        return {"debate_targets": targets, "debate_round": 1}

    def _run_rebuttal(
        self, state: SharedState, role: Literal["cto", "cmo"]
    ) -> dict[str, Any]:
        brief = state["brief"]
        prior_report = state[f"{role}_report"]  # type: ignore[literal-required]
        prior_figures = state[f"wave1_{role}_figures"]  # type: ignore[literal-required]
        review = state["critic_review"]
        ledger = state.get("search_ledger", [])
        assert prior_report is not None and review is not None

        node_name = f"{role}_rebuttal_node"
        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            rebuttal = self._call_structured(
                SpecialistReport,
                messages=build_rebuttal_messages(role, brief, prior_report, review, ledger),
                temperature=0.2,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=False,
                node_name=node_name,
                node_start=stage_start,
            )
            validated_claims, caught = validate_claims(
                rebuttal.claims, ledger, allow_computed=False
            )
            changed = compute_numeric_inputs_changed(prior_figures, rebuttal.numeric_figures)
            rebuttal = rebuttal.model_copy(
                update={
                    "role": role,
                    "claims": validated_claims,
                    "numeric_inputs_changed": changed,
                }
            )
            event = NodeExecutionEvent(
                node_name=node_name,
                wave="wave_4_debate",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                hallucinated_citations_caught=caught,
                status="OK",
            )
            return {f"{role}_report": rebuttal, "node_events": [event]}
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            event = NodeExecutionEvent(
                node_name=node_name,
                wave="wave_4_debate",
                llm_calls=max(0, self.budget.llm_calls_used - calls_before),
                latency_seconds=round(time.monotonic() - t0, 4),
                status="FAILED",
                error_detail=str(exc),
            )
            return {"node_events": [event]}

    def cto_rebuttal_node(self, state: SharedState) -> dict[str, Any]:
        return self._run_rebuttal(state, "cto")

    def cmo_rebuttal_node(self, state: SharedState) -> dict[str, Any]:
        return self._run_rebuttal(state, "cmo")

    def wave4_join(self, state: SharedState) -> dict[str, Any]:
        for ev in state.get("node_events", []):
            if ev.wave == "wave_4_debate" and ev.status == "FAILED":
                return {
                    "critic_review": _mark_open_vetoes_standing(state.get("critic_review")),
                    "debate_not_completed": True,
                }
        return {}

    def cfo_debate_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        prior_fm = state["financial_model"]
        prior_cfo = state["cfo_report"]
        review = state["critic_review"]
        ledger = state.get("search_ledger", [])
        assert prior_fm is not None and prior_cfo is not None and review is not None

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            merged: dict[str, FinancialInput] = {inp.name: inp for inp in prior_fm.inputs}
            for role_key, w1_key in (
                ("cto_report", "wave1_cto_figures"),
                ("cmo_report", "wave1_cmo_figures"),
            ):
                rep = state.get(role_key)  # type: ignore[arg-type]
                w1_figs = state.get(w1_key, {})  # type: ignore[arg-type]
                if rep is None:
                    continue
                for key in CFO_INPUT_KEYS:
                    if key not in rep.numeric_figures:
                        continue
                    new_val = rep.numeric_figures.get(key)
                    old_val = w1_figs.get(key)
                    if old_val is not None and new_val is None:
                        merged.pop(key, None)
                    elif new_val is not None and (
                        old_val is None or abs(float(new_val) - float(old_val)) > 1e-6
                    ):
                        prior_inp = merged.get(key)
                        merged[key] = FinancialInput(
                            name=key,  # type: ignore[arg-type]
                            value=float(new_val),
                            provenance=InputProvenance.ASSUMPTION,
                            source_url=None,
                            rationale=rep.rebuttal_note
                            or (prior_inp.rationale if prior_inp else None),
                        )

            validated_inputs, caught_inputs = validate_financial_inputs(
                list(merged.values()), ledger
            )
            updated_fm = compute_financial_model(brief, validated_inputs)

            rebuttal = self._call_structured(
                SpecialistReport,
                messages=build_rebuttal_messages(
                    "cfo",
                    brief,
                    prior_cfo,
                    review,
                    ledger,
                    financial_model=updated_fm,
                ),
                temperature=0.2,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=False,
                node_name="cfo_debate_node",
                node_start=stage_start,
            )
            validated_claims, caught_claims = validate_claims(
                rebuttal.claims, ledger, allow_computed=False
            )
            rebuttal = rebuttal.model_copy(
                update={
                    "role": "cfo",
                    "claims": validated_claims + list(updated_fm.computed_claims),
                    "numeric_figures": {inp.name: inp.value for inp in updated_fm.inputs},
                }
            )
            event = NodeExecutionEvent(
                node_name="cfo_debate_node",
                wave="wave_4_debate",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                hallucinated_citations_caught=caught_inputs + caught_claims,
                status="OK",
            )
            return {
                "cfo_report": rebuttal,
                "financial_model": updated_fm,
                "node_events": [event],
            }
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            event = NodeExecutionEvent(
                node_name="cfo_debate_node",
                wave="wave_4_debate",
                llm_calls=max(0, self.budget.llm_calls_used - calls_before),
                latency_seconds=round(time.monotonic() - t0, 4),
                status="FAILED",
                error_detail=str(exc),
            )
            return {
                "critic_review": _mark_open_vetoes_standing(state.get("critic_review")),
                "debate_not_completed": True,
                "node_events": [event],
            }

    def critic_reeval_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        prior_review = state["critic_review"]
        cto_report = state["cto_report"]
        cmo_report = state["cmo_report"]
        cfo_report = state["cfo_report"]
        financial_model = state["financial_model"]
        assert prior_review and cto_report and cmo_report and cfo_report and financial_model

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            updated = self._call_structured(
                CriticReview,
                messages=build_critic_reeval_messages(
                    brief, prior_review, cto_report, cmo_report, cfo_report, financial_model
                ),
                temperature=0.2,
                chat_template_kwargs=CRITIC_REASONING_KWARGS,
                reserved=False,
                node_name="critic_reeval_node",
                node_start=stage_start,
            )
            updated = _normalize_critic_reeval(prior_review, updated)
            event = NodeExecutionEvent(
                node_name="critic_reeval_node",
                wave="wave_4_debate",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                status="OK",
            )
            return {"critic_review": updated, "node_events": [event]}
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            event = NodeExecutionEvent(
                node_name="critic_reeval_node",
                wave="wave_4_debate",
                llm_calls=max(0, self.budget.llm_calls_used - calls_before),
                latency_seconds=round(time.monotonic() - t0, 4),
                status="FAILED",
                error_detail=str(exc),
            )
            return {
                "critic_review": _mark_open_vetoes_standing(prior_review),
                "debate_not_completed": True,
                "node_events": [event],
            }

    def neutral_judge_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        cto_report = state["cto_report"]
        cmo_report = state["cmo_report"]
        cfo_report = state["cfo_report"]
        financial_model = state["financial_model"]
        critic_review = state["critic_review"]
        assert cto_report and cmo_report and cfo_report and financial_model and critic_review

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            judge_scores, retried = self._invoke_core_step(
                JudgeRubricOutput,
                messages=build_neutral_judge_messages(
                    brief, cto_report, cmo_report, cfo_report, financial_model, critic_review
                ),
                temperature=0.0,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=True,
                node_name="neutral_judge_node",
                stage_start=stage_start,
                already_retried=False,
            )
            event = NodeExecutionEvent(
                node_name="neutral_judge_node",
                wave="wave_5_decision",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                status="RETRIED" if retried else "OK",
            )
            return {"judge_scores": judge_scores, "node_events": [event]}
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            event = NodeExecutionEvent(
                node_name="neutral_judge_node",
                wave="wave_5_decision",
                llm_calls=max(0, self.budget.llm_calls_used - calls_before),
                latency_seconds=round(time.monotonic() - t0, 4),
                status="FAILED",
                error_detail=str(exc),
            )
            return {
                "run_status": "INCOMPLETE",
                "failed_stage": "neutral_judge_node",
                "node_events": [event],
            }

    def score_veto_resolver_node(self, state: SharedState) -> dict[str, Any]:
        judge_scores = state["judge_scores"]
        financial_model = state["financial_model"]
        critic_review = state["critic_review"]
        assert judge_scores and financial_model and critic_review

        resolution = resolve_verdict(judge_scores, financial_model, critic_review.vetoes)
        decision = FinalDecision(
            status="COMPLETED",
            score=resolution.score,
            base_verdict=resolution.base_verdict,
            final_verdict=resolution.final_verdict,
            veto_capped=resolution.veto_capped,
            veto_cap_reasons=resolution.veto_cap_reasons,
            defaulted_inputs_to_validate=resolution.defaulted_inputs_to_validate,
            url_check_disclosure=URL_CHECK_DISCLOSURE,
        )
        event = NodeExecutionEvent(
            node_name="score_veto_resolver_node",
            wave="wave_5_decision",
            llm_calls=0,
            latency_seconds=0.0,
            status="OK",
        )
        return {"final_decision": decision, "node_events": [event]}

    def ceo_node(self, state: SharedState) -> dict[str, Any]:
        brief = state["brief"]
        decision = state["final_decision"]
        financial_model = state["financial_model"]
        critic_review = state["critic_review"]
        assert decision and decision.score is not None and decision.final_verdict is not None
        assert financial_model and critic_review

        t0 = time.monotonic()
        stage_start = self.budget.start_node()
        calls_before = self.budget.llm_calls_used
        try:
            ceo, retried = self._invoke_core_step(
                _CEOSynthesis,
                messages=build_ceo_messages(
                    brief,
                    locked_score=decision.score,
                    base_verdict=decision.base_verdict or decision.final_verdict,
                    final_verdict=decision.final_verdict,
                    veto_cap_reasons=decision.veto_cap_reasons,
                    defaulted_inputs=decision.defaulted_inputs_to_validate,
                    financial_model=financial_model,
                    critic_review=critic_review,
                ),
                temperature=0.2,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=True,
                node_name="ceo_node",
                stage_start=stage_start,
                already_retried=False,
            )
            locked_decision = decision.model_copy(
                update={
                    "executive_summary": ceo.executive_summary,
                    "unblock_or_kill_criteria": ceo.unblock_or_kill_criteria,
                    "url_check_disclosure": URL_CHECK_DISCLOSURE,
                }
            )
            event = NodeExecutionEvent(
                node_name="ceo_node",
                wave="wave_5_decision",
                llm_calls=self.budget.llm_calls_used - calls_before,
                latency_seconds=round(time.monotonic() - t0, 4),
                status="RETRIED" if retried else "OK",
            )
            return {
                "final_decision": locked_decision,
                "run_status": "COMPLETED",
                "node_events": [event],
            }
        except (NodeTimeoutError, BudgetExceededError, ValueError, RuntimeError) as exc:
            event = NodeExecutionEvent(
                node_name="ceo_node",
                wave="wave_5_decision",
                llm_calls=max(0, self.budget.llm_calls_used - calls_before),
                latency_seconds=round(time.monotonic() - t0, 4),
                status="FAILED",
                error_detail=str(exc),
            )
            return {
                "run_status": "INCOMPLETE",
                "failed_stage": "ceo_node",
                "node_events": [event],
            }

    def incomplete_node(self, state: SharedState) -> dict[str, Any]:
        failed_stage = state.get("failed_stage") or "unknown"
        decision = FinalDecision(
            status="INCOMPLETE",
            score=None,
            base_verdict=None,
            final_verdict=None,
            executive_summary=f"Evaluation halted at '{failed_stage}' due to stage failure or budget limit.",
            url_check_disclosure=URL_CHECK_DISCLOSURE,
        )
        return {
            "run_status": "INCOMPLETE",
            "failed_stage": failed_stage,
            "final_decision": decision,
        }
