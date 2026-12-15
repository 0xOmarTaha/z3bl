"""LangGraph StateGraph wiring and streaming run_board_evaluation() entrypoint."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from langgraph.graph import END, START, StateGraph

from idea_board.domain.models import IdeaBrief
from idea_board.graph.nodes import BoardNodes
from idea_board.graph.state import SharedState, WaveUpdateEvent
from idea_board.llm.budget import RunBudgetGuard
from idea_board.llm.client import BoardLLMClient
from idea_board.tools.search import SearchClient

_NODE_WAVE_MAP: dict[str, str] = {
    "cto_node": "wave_1",
    "cmo_node": "wave_1",
    "wave1_join": "wave_1",
    "cfo_node": "wave_2",
    "critic_node": "wave_3",
    "debate_admit_node": "wave_4_debate",
    "cto_rebuttal_node": "wave_4_debate",
    "cmo_rebuttal_node": "wave_4_debate",
    "wave4_join": "wave_4_debate",
    "cfo_debate_node": "wave_4_debate",
    "critic_reeval_node": "wave_4_debate",
    "neutral_judge_node": "wave_5_decision",
    "score_veto_resolver_node": "wave_5_decision",
    "ceo_node": "wave_5_decision",
    "incomplete_node": "incomplete",
}


def build_board_graph(nodes: BoardNodes) -> Any:
    """Construct and compile the deterministic wave-based Board StateGraph."""
    graph = StateGraph(SharedState)

    graph.add_node("cto_node", nodes.cto_node)
    graph.add_node("cmo_node", nodes.cmo_node)
    graph.add_node("wave1_join", nodes.wave1_join)
    graph.add_node("cfo_node", nodes.cfo_node)
    graph.add_node("critic_node", nodes.critic_node)
    graph.add_node("debate_admit_node", nodes.debate_admit_node)
    graph.add_node("cto_rebuttal_node", nodes.cto_rebuttal_node)
    graph.add_node("cmo_rebuttal_node", nodes.cmo_rebuttal_node)
    graph.add_node("wave4_join", nodes.wave4_join)
    graph.add_node("cfo_debate_node", nodes.cfo_debate_node)
    graph.add_node("critic_reeval_node", nodes.critic_reeval_node)
    graph.add_node("neutral_judge_node", nodes.neutral_judge_node)
    graph.add_node("score_veto_resolver_node", nodes.score_veto_resolver_node)
    graph.add_node("ceo_node", nodes.ceo_node)
    graph.add_node("incomplete_node", nodes.incomplete_node)

    # Wave 1: CTO and CMO run concurrently
    graph.add_edge(START, "cto_node")
    graph.add_edge(START, "cmo_node")
    graph.add_edge(["cto_node", "cmo_node"], "wave1_join")

    def route_after_wave1(state: SharedState) -> str:
        if state.get("run_status") == "INCOMPLETE":
            return "incomplete_node"
        return "cfo_node"

    graph.add_conditional_edges(
        "wave1_join",
        route_after_wave1,
        {"incomplete_node": "incomplete_node", "cfo_node": "cfo_node"},
    )

    def route_after_cfo(state: SharedState) -> str:
        if state.get("run_status") == "INCOMPLETE":
            return "incomplete_node"
        return "critic_node"

    graph.add_conditional_edges(
        "cfo_node",
        route_after_cfo,
        {"incomplete_node": "incomplete_node", "critic_node": "critic_node"},
    )

    def route_after_critic(state: SharedState) -> str:
        if state.get("run_status") == "INCOMPLETE":
            return "incomplete_node"
        review = state.get("critic_review")
        if review is None:
            return "incomplete_node"
        has_open_veto = any(v.status == "OPEN" for v in review.vetoes)
        has_high_challenge = any(c.severity == "HIGH" for c in review.challenges)
        if not has_open_veto and not has_high_challenge:
            return "neutral_judge_node"
        return "debate_admit_node"

    graph.add_conditional_edges(
        "critic_node",
        route_after_critic,
        {
            "incomplete_node": "incomplete_node",
            "neutral_judge_node": "neutral_judge_node",
            "debate_admit_node": "debate_admit_node",
        },
    )

    def route_after_debate_admit(state: SharedState) -> list[str] | str:
        if state.get("debate_not_completed"):
            return "neutral_judge_node"
        targets = state.get("debate_targets", [])
        branches = [f"{r}_rebuttal_node" for r in ("cto", "cmo") if r in targets]
        if branches:
            return branches
        if "cfo" in targets:
            return "cfo_debate_node"
        return "critic_reeval_node"

    graph.add_conditional_edges(
        "debate_admit_node",
        route_after_debate_admit,
        [
            "cto_rebuttal_node",
            "cmo_rebuttal_node",
            "cfo_debate_node",
            "critic_reeval_node",
            "neutral_judge_node",
        ],
    )

    graph.add_edge("cto_rebuttal_node", "wave4_join")
    graph.add_edge("cmo_rebuttal_node", "wave4_join")

    def route_after_wave4_join(state: SharedState) -> str:
        if state.get("debate_not_completed"):
            return "neutral_judge_node"
        targets = state.get("debate_targets", [])
        cto_changed = bool(
            state.get("cto_report") and state["cto_report"].numeric_inputs_changed  # type: ignore[union-attr]
        )
        cmo_changed = bool(
            state.get("cmo_report") and state["cmo_report"].numeric_inputs_changed  # type: ignore[union-attr]
        )
        if "cfo" in targets or cto_changed or cmo_changed:
            return "cfo_debate_node"
        return "critic_reeval_node"

    graph.add_conditional_edges(
        "wave4_join",
        route_after_wave4_join,
        {
            "neutral_judge_node": "neutral_judge_node",
            "cfo_debate_node": "cfo_debate_node",
            "critic_reeval_node": "critic_reeval_node",
        },
    )

    def route_after_cfo_debate(state: SharedState) -> str:
        if state.get("debate_not_completed"):
            return "neutral_judge_node"
        return "critic_reeval_node"

    graph.add_conditional_edges(
        "cfo_debate_node",
        route_after_cfo_debate,
        {
            "neutral_judge_node": "neutral_judge_node",
            "critic_reeval_node": "critic_reeval_node",
        },
    )

    graph.add_edge("critic_reeval_node", "neutral_judge_node")

    def route_after_judge(state: SharedState) -> str:
        if state.get("run_status") == "INCOMPLETE":
            return "incomplete_node"
        return "score_veto_resolver_node"

    graph.add_conditional_edges(
        "neutral_judge_node",
        route_after_judge,
        {
            "incomplete_node": "incomplete_node",
            "score_veto_resolver_node": "score_veto_resolver_node",
        },
    )

    graph.add_edge("score_veto_resolver_node", "ceo_node")

    def route_after_ceo(state: SharedState) -> str:
        if state.get("run_status") == "INCOMPLETE":
            return "incomplete_node"
        return END

    graph.add_conditional_edges(
        "ceo_node",
        route_after_ceo,
        {"incomplete_node": "incomplete_node", END: END},
    )
    graph.add_edge("incomplete_node", END)

    return graph.compile()


def _merge_snapshot(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    for key, val in patch.items():
        if key in ("search_ledger", "degraded_tools", "node_events"):
            existing = list(current.get(key, []))
            existing.extend(val or [])
            current[key] = existing
        else:
            current[key] = val
    return current


def run_board_evaluation(
    brief: IdeaBrief,
    *,
    degrade_search: bool = False,
    llm_client: Any = None,
    search_client: SearchClient | None = None,
    budget: RunBudgetGuard | None = None,
) -> Iterator[WaveUpdateEvent]:
    """Execute Board evaluation and stream WaveUpdateEvent per completed node."""
    guard = budget or RunBudgetGuard()
    client = llm_client or BoardLLMClient()
    search = search_client or SearchClient()
    nodes = BoardNodes(
        llm_client=client,
        search_client=search,
        budget=guard,
        degrade_search=degrade_search,
    )
    compiled = build_board_graph(nodes)

    initial_state: SharedState = {
        "brief": brief,
        "search_ledger": [],
        "degraded_tools": [],
        "node_events": [],
        "cto_report": None,
        "cmo_report": None,
        "cfo_report": None,
        "financial_model": None,
        "critic_review": None,
        "debate_round": 0,
        "debate_not_completed": False,
        "debate_targets": [],
        "wave1_cto_figures": {},
        "wave1_cmo_figures": {},
        "judge_scores": None,
        "final_decision": None,
        "run_status": "RUNNING",
        "failed_stage": None,
    }
    snapshot: dict[str, Any] = dict(initial_state)

    for update in compiled.stream(initial_state, stream_mode="updates"):
        for node_name, patch in update.items():
            if isinstance(patch, dict):
                _merge_snapshot(snapshot, patch)
                events = patch.get("node_events") or []
                status = events[-1].status if events else "OK"
            else:
                status = "OK"

            wave = _NODE_WAVE_MAP.get(node_name, "wave_5_decision")
            yield WaveUpdateEvent(
                wave=wave,  # type: ignore[arg-type]
                node_name=node_name,
                status=status,
                elapsed_seconds=round(guard.elapsed_seconds, 3),
                llm_calls_used=guard.llm_calls_used,
                search_calls_used=guard.primary_search_calls,
                state_snapshot=dict(snapshot),
                error_detail=events[-1].error_detail if events else None,
            )
