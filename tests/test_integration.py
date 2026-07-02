"""
Integration test — runs the full LangGraph with mocked LLM.

Validates end-to-end: transcript -> chunker -> planner -> reasoning -> persist.
"""

import json
from unittest.mock import MagicMock

import pytest

from agent.meeting_agent import build_meeting_graph
from tests.conftest import (
    MOCK_PLANNER_RESPONSES,
    MOCK_REASONING_RESPONSES,
    MOCK_PERSIST_RESPONSE,
)


TRANSCRIPT = """\
[09:00] Riya (PM): Morning everyone. Sprint goal this week — ship the new vendor payment integration. Vendors need to be able to receive payments through our system by Friday.

[09:01] Karan (Dev): I looked at the codebase yesterday. Fastest path is webhook_handler.py — I can add a vendor payment endpoint there, straightforward sync call to the gateway. Done by Wednesday easily.

[09:02] Riya (PM): Wednesday works. Arjun's out this week but his agent is on the call — any concerns from the payment service side?

[09:04] Karan (Dev): Oh I didn't realize queue_consumer.py was handling the same gateway. That makes sense, I'll go that route.

[09:05] Riya (PM): Good catch. What about retries — do we need to build that in or can we skip it for v1? Tight on time, maybe ship without and add later.

[09:07] Riya (PM): Perfect, so no extra scope then. Decisions confirmed: vendor payment via queue_consumer.py, retry logic inherited automatically, Karan owns implementation target Wednesday, Arjun to confirm approach by EOD today.
"""


class MockLLMClient:
    """
    Fake LLM that returns pre-built responses based on call sequence.
    Planner calls are dispatched by turn index, reasoning by brief content.
    """

    def __init__(self):
        self._planner_call_count = 0

    def call(self, system_prompt: str, user_prompt: str, tools=None) -> dict:
        lower = system_prompt.lower()
        if "you are the planner for" in lower:
            return self._planner_response(user_prompt)
        if "you are arjun's meeting agent" in lower:
            return self._reasoning_response(user_prompt)
        if "finalizing" in lower:
            return {"text": json.dumps(MOCK_PERSIST_RESPONSE), "tool_calls": [], "stop_reason": "end_turn"}
        return {"text": "{}", "tool_calls": [], "stop_reason": "end_turn"}

    def continue_with_tool_result(self, system_prompt, messages, tools):
        return {"text": "{}", "tool_calls": [], "stop_reason": "end_turn"}

    def _planner_response(self, user_prompt: str) -> dict:
        idx = self._planner_call_count
        self._planner_call_count += 1
        response = MOCK_PLANNER_RESPONSES.get(
            idx, {"is_actionable": False, "speaker": "unknown"}
        )
        return {"text": json.dumps(response), "tool_calls": [], "stop_reason": "end_turn"}

    def _reasoning_response(self, user_prompt: str) -> dict:
        if "webhook_handler.py" in user_prompt:
            key = "webhook_handler.py"
        elif "skip retry" in user_prompt.lower():
            key = "skip retry"
        else:
            key = "__default__"
        response = MOCK_REASONING_RESPONSES[key]
        return {"text": json.dumps(response), "tool_calls": [], "stop_reason": "end_turn"}


def _mock_kg():
    """KnowledgeGraph mock that returns empty results."""
    kg = MagicMock()
    kg.get_known_modules.return_value = [
        "webhook_handler.py", "queue_consumer.py", "config.py"
    ]
    kg.query.return_value = []
    return kg


def test_full_meeting():
    """Run the full graph with mocked LLM and validate the outcomes."""
    llm = MockLLMClient()
    kg = _mock_kg()
    compiled_graph, chunker = build_meeting_graph(TRANSCRIPT, kg=kg, llm=llm)

    initial_state = {
        "current_turn": None,
        "planner_brief": None,
        "reasoning_output": None,
        "interventions": [],
        "escalations": [],
        "meeting_context": [],
    }

    all_interventions = []
    all_escalations = []
    persist_result = None

    for event in compiled_graph.stream(initial_state):
        for node_name, node_output in event.items():
            if node_name == "reasoning":
                all_interventions.extend(node_output.get("interventions", []))
                all_escalations.extend(node_output.get("escalations", []))
            elif node_name == "persist":
                ro = node_output.get("reasoning_output", {})
                persist_result = ro.get("persist_result")

    assert len(all_interventions) == 2, f"Expected 2 interventions, got {len(all_interventions)}"

    first = all_interventions[0]
    assert "deprecated" in first["text"].lower() or "ADR-003" in first["text"]

    second = all_interventions[1]
    assert "retri" in second["text"].lower()

    assert len(all_escalations) == 0

    assert persist_result is not None
    assert len(persist_result.get("action_items", [])) >= 2

    approved = [ai for ai in persist_result["action_items"] if ai["status"] == "APPROVED"]
    pending = [ai for ai in persist_result["action_items"] if ai["status"] == "PENDING_APPROVAL"]
    assert len(approved) >= 2
    assert len(pending) >= 1
    assert any(p.get("owner") == "Arjun" for p in pending)


def test_chunker_creates_correct_turns():
    """Verify the chunker produces the expected number of turns."""
    llm = MockLLMClient()
    kg = _mock_kg()
    compiled_graph, chunker = build_meeting_graph(TRANSCRIPT, kg=kg, llm=llm)

    initial_state = {
        "current_turn": None,
        "planner_brief": None,
        "reasoning_output": None,
        "interventions": [],
        "escalations": [],
        "meeting_context": [],
    }

    turn_count = 0
    for event in compiled_graph.stream(initial_state):
        for node_name, node_output in event.items():
            if node_name == "build_turn" and node_output.get("current_turn") is not None:
                turn_count += 1

    # Riya(09:05) and Riya(09:07) merge into one turn (same speaker, no
    # intervention between them), so we get 5 turns not 6.
    assert turn_count == 5, f"Expected 5 speaker turns, got {turn_count}"
