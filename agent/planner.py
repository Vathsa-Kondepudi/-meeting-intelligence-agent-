"""
Node 1: Planner

Reads a speaker turn. Distills a structured brief — proposal, motivation,
constraints, assumptions — or marks it as not actionable.
"""

from __future__ import annotations

import json

from llm import LLMClient
from prompts.planner import PLANNER_SYSTEM_PROMPT, PLANNER_USER_TEMPLATE


def planner_node(state: dict, *, llm: LLMClient, known_modules: list[str] | None = None) -> dict:
    """
    LangGraph node: extract a structured brief from the current speaker turn.
    """
    turn = state["current_turn"]
    if turn is None:
        return {"planner_brief": None}

    context_str = "\n".join(state.get("meeting_context", [])[-5:]) or "(start of meeting)"
    modules_str = ", ".join(known_modules or [])

    system = PLANNER_SYSTEM_PROMPT.format(known_modules=modules_str)
    user = PLANNER_USER_TEMPLATE.format(
        meeting_context=context_str,
        timestamp=turn.timestamp,
        speaker=turn.speaker,
        role=turn.role,
        text=turn.text,
    )

    response = llm.call(system, user)
    text = response["text"].strip()

    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]

    brief = json.loads(text)
    return {"planner_brief": brief}
