"""
LangGraph wiring — the meeting intelligence agent.

Graph structure (using Command for routing):
  build_turn →  planner → reasoning → build_turn (loop)
  build_turn → persist → END  (when transcript is exhausted)
"""

from __future__ import annotations

import json
import operator
from datetime import datetime, timezone
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.types import Command

from llm import LLMClient
from parser import SpeakerTurn, TranscriptChunker
from agent.planner import planner_node
from agent.reasoning import reasoning_node
from knowledge_graph.graph import GRAPH_SCHEMA, KnowledgeGraph
from prompts.persist import PERSIST_SYSTEM_PROMPT, PERSIST_USER_TEMPLATE


# ---------------------------------------------------------------------------
# State — lives here, next to the graph that uses it
# ---------------------------------------------------------------------------

class MeetingState(TypedDict):
    current_turn: SpeakerTurn | None
    planner_brief: dict | None
    reasoning_output: dict | None
    interventions: Annotated[list[dict], operator.add]
    escalations: Annotated[list[dict], operator.add]
    meeting_context: list[str]


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_meeting_graph(
    transcript: str,
    kg: KnowledgeGraph,
    llm: LLMClient,
) -> tuple[StateGraph, TranscriptChunker]:
    """
    Build and compile the LangGraph meeting agent.

    Returns (compiled_graph, chunker).
    """
    chunker = TranscriptChunker(transcript)

    known_modules: list[str] = []
    try:
        known_modules = kg.get_known_modules()
    except Exception:
        pass

    # -- build_turn: lazy chunker, routes via Command --

    def build_turn_node(state: MeetingState) -> Command[Literal["planner", "persist"]]:
        agent_spoke = False
        ro = state.get("reasoning_output")
        if ro and ro.get("action") == "speak":
            agent_spoke = True

        turn = chunker.next_turn(agent_spoke=agent_spoke)

        ctx_update: list[str] = []
        if turn:
            ctx_update = [f"[{turn.timestamp}] {turn.speaker}: {turn.text}"]

        update = {
            "current_turn": turn,
            "planner_brief": None,
            "reasoning_output": None,
            "meeting_context": ctx_update,
        }

        if turn is None:
            return Command(update=update, goto="persist")
        return Command(update=update, goto="planner")

    # -- planner wrapper: calls node, routes to reasoning --

    def planner_wrapper(state: MeetingState) -> Command[Literal["reasoning"]]:
        result = planner_node(state, llm=llm, known_modules=known_modules)
        return Command(update=result, goto="reasoning")

    # -- reasoning wrapper: calls node, routes back to build_turn --

    def reasoning_wrapper(state: MeetingState) -> Command[Literal["build_turn"]]:
        result = reasoning_node(state, llm=llm, kg=kg)
        return Command(update=result, goto="build_turn")

    # -- persist: runs once at the end --

    def persist_node(state: MeetingState) -> dict:
        interventions = state.get("interventions", [])
        escalations = state.get("escalations", [])

        persist_result = _llm_persist(interventions, escalations, state.get("meeting_context", []), llm)
        _write_to_graph(kg, persist_result)

        return {"reasoning_output": {"persist_result": persist_result}}

    # -- wire the graph --

    graph = StateGraph(MeetingState)

    graph.add_node("build_turn", build_turn_node)
    graph.add_node("planner", planner_wrapper)
    graph.add_node("reasoning", reasoning_wrapper)
    graph.add_node("persist", persist_node)

    graph.set_entry_point("build_turn")
    graph.add_edge("persist", END)

    return graph.compile(), chunker


# ---------------------------------------------------------------------------
# Persist helpers
# ---------------------------------------------------------------------------

def _llm_persist(
    interventions: list[dict],
    escalations: list[dict],
    context: list[str],
    llm: LLMClient,
) -> dict:
    """Ask the LLM to structure meeting outcomes for persistence."""
    system = PERSIST_SYSTEM_PROMPT.format(graph_schema=GRAPH_SCHEMA)
    user = PERSIST_USER_TEMPLATE.format(
        date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        interventions=json.dumps(interventions, indent=2),
        escalations=json.dumps(escalations, indent=2),
        context="\n".join(context[-10:]),
    )

    response = llm.call(system, user)
    text = response["text"].strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]

    return json.loads(text)


def _write_to_graph(kg: KnowledgeGraph, persist_result: dict) -> None:
    """Persist structured outcomes to Neo4j via Cypher."""
    now = datetime.now(timezone.utc).isoformat()

    for item in persist_result.get("action_items", []):
        cypher = """
        MERGE (a:ACTION_ITEM {id: $id})
        SET a.description = $description,
            a.owner = $owner,
            a.status = $status,
            a.created_at = $created_at,
            a.ttl = $ttl
        WITH a
        OPTIONAL MATCH (p:PERSON {name: $owner})
        FOREACH (_ IN CASE WHEN p IS NOT NULL THEN [1] ELSE [] END |
          MERGE (a)-[:ASSIGNED_TO]->(p)
        )
        """
        kg.query(cypher, {
            "id": item["id"],
            "description": item["description"],
            "owner": item["owner"],
            "status": item["status"],
            "created_at": now,
            "ttl": item.get("ttl"),
        })

    for decision in persist_result.get("decisions", []):
        cypher = """
        MERGE (d:DECISION {id: $id})
        SET d.description = $description,
            d.status = $status,
            d.approved_by = $approved_by,
            d.created_at = $created_at
        """
        kg.query(cypher, {
            "id": decision["id"],
            "description": decision["description"],
            "status": decision["status"],
            "approved_by": decision.get("approved_by"),
            "created_at": now,
        })
