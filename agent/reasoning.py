"""
Node 2: Reasoning

Receives the PlannerBrief. Uses a single query_graph(cypher) tool to
interrogate Neo4j — checks for conflicts, retrieves evidence — and
decides: speak (high confidence), escalate (low confidence), or silent.
"""

from __future__ import annotations

import json
from typing import Any

from llm import LLMClient
from knowledge_graph.graph import GRAPH_SCHEMA, KnowledgeGraph
from prompts.reasoning import (
    QUERY_GRAPH_TOOL,
    REASONING_SYSTEM_PROMPT,
    REASONING_USER_TEMPLATE,
)


def reasoning_node(state: dict, *, llm: LLMClient, kg: KnowledgeGraph) -> dict:
    """
    LangGraph node: reason about the planner brief, query the graph,
    and decide whether to intervene.
    """
    brief = state.get("planner_brief")

    if not brief or not brief.get("is_actionable") or not brief.get("proposal"):
        return {
            "reasoning_output": {
                "action": "silent",
                "intervention_text": None,
                "reasoning_chain": "No concrete proposal to evaluate — silent.",
                "conflict": None,
                "evidence": [],
                "escalation_note": None,
            },
            "interventions": [],
            "escalations": [],
        }

    context_str = "\n".join(state.get("meeting_context", [])[-5:]) or "(start of meeting)"
    brief_json = json.dumps(brief, indent=2)

    system = REASONING_SYSTEM_PROMPT.format(graph_schema=GRAPH_SCHEMA)
    user = REASONING_USER_TEMPLATE.format(
        brief_json=brief_json,
        meeting_context=context_str,
    )

    tools = [QUERY_GRAPH_TOOL]
    messages = [{"role": "user", "content": user}]
    response = llm.call(system, user, tools)

    max_tool_rounds = 5
    for _ in range(max_tool_rounds):
        if not response["tool_calls"]:
            break

        assistant_content = []
        if response["text"]:
            assistant_content.append({"type": "text", "text": response["text"]})
        for tc in response["tool_calls"]:
            assistant_content.append({
                "type": "tool_use",
                "id": tc["id"],
                "name": tc["name"],
                "input": tc["input"],
            })

        messages.append({"role": "assistant", "content": assistant_content})

        tool_results = []
        for tc in response["tool_calls"]:
            cypher = tc["input"].get("cypher", "")
            try:
                result = kg.query(cypher)
                result_text = json.dumps(result, indent=2, default=str)
            except Exception as e:
                result_text = f"Error: {e}"

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tc["id"],
                "content": result_text,
            })

        messages.append({"role": "user", "content": tool_results})

        response = llm.continue_with_tool_result(system, messages, tools)

    text = response["text"].strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]

    output = json.loads(text)
    return _build_updates(output, state)


def _build_updates(output: dict, state: dict) -> dict:
    """Build the state update dict from reasoning output."""
    updates: dict[str, Any] = {
        "reasoning_output": output,
        "interventions": [],
        "escalations": [],
    }

    speaker = state["current_turn"].speaker if state.get("current_turn") else "unknown"

    if output.get("action") == "speak":
        updates["interventions"] = [{
            "turn": speaker,
            "text": output.get("intervention_text"),
            "conflict": output.get("conflict"),
            "evidence": output.get("evidence", []),
        }]
    elif output.get("action") == "escalate":
        updates["escalations"] = [{
            "turn": speaker,
            "note": output.get("escalation_note", ""),
            "context": state.get("planner_brief"),
        }]

    return updates
