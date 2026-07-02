"""Tests for the reasoning node — uses a mock LLM and mock KG."""

import json
from unittest.mock import MagicMock

import pytest
from parser import SpeakerTurn
from agent.reasoning import reasoning_node


def _make_state(brief: dict, turn: SpeakerTurn | None = None):
    if turn is None:
        turn = SpeakerTurn(speaker="Karan", role="Dev", timestamp="09:01", text="test")
    return {
        "current_turn": turn,
        "planner_brief": brief,
        "reasoning_output": None,
        "interventions": [],
        "escalations": [],
        "meeting_context": [],
    }


def _mock_llm(response_json: dict) -> MagicMock:
    """Mock LLM that returns final JSON (no tool calls)."""
    mock = MagicMock()
    mock.call.return_value = {
        "text": json.dumps(response_json),
        "tool_calls": [],
        "stop_reason": "end_turn",
    }
    return mock


def _mock_kg() -> MagicMock:
    return MagicMock()


def test_webhook_conflict_detected():
    """Proposal using webhook_handler.py should trigger a speak action."""
    brief = {
        "is_actionable": True,
        "speaker": "Karan",
        "proposal": "Use webhook_handler.py",
        "code_modules": ["webhook_handler.py"],
        "technical_approach": "sync",
        "motivation": "Speed",
        "constraints": None,
        "assumptions": None,
    }
    llm_response = {
        "action": "speak",
        "intervention_text": "webhook_handler.py is deprecated — ADR-003.",
        "reasoning_chain": "Queried graph, found DEPRECATED status.",
        "conflict": "Proposal to use deprecated webhook_handler.py violates ADR-003",
        "evidence": ["ADR-003", "INC-47", "webhook_handler.py", "queue_consumer.py"],
        "escalation_note": None,
    }
    state = _make_state(brief)
    result = reasoning_node(state, llm=_mock_llm(llm_response), kg=_mock_kg())

    assert result["reasoning_output"]["action"] == "speak"
    assert "ADR-003" in result["reasoning_output"]["evidence"]
    assert len(result["interventions"]) == 1
    assert "deprecated" in result["interventions"][0]["text"].lower()


def test_retry_conflict_detected():
    """Proposal to skip retries should trigger a speak action."""
    brief = {
        "is_actionable": True,
        "speaker": "Riya",
        "proposal": "Skip retry logic for v1",
        "code_modules": [],
        "technical_approach": "skip retry",
        "motivation": "Reduce scope",
        "constraints": "Tight timeline",
        "assumptions": "Retries are extra work",
    }
    llm_response = {
        "action": "speak",
        "intervention_text": "Retries are already built into queue_consumer.py.",
        "reasoning_chain": "ADR-007 requires retries.",
        "conflict": "Proposal to skip retries violates ADR-007",
        "evidence": ["ADR-007", "queue_consumer.py", "config.py"],
        "escalation_note": None,
    }
    turn = SpeakerTurn(speaker="Riya", role="PM", timestamp="09:05", text="skip retries")
    state = _make_state(brief, turn)
    result = reasoning_node(state, llm=_mock_llm(llm_response), kg=_mock_kg())

    assert result["reasoning_output"]["action"] == "speak"
    assert "ADR-007" in result["reasoning_output"]["evidence"]
    assert len(result["interventions"]) == 1
    assert "retri" in result["interventions"][0]["text"].lower()


def test_no_conflict_silent():
    """Non-actionable brief should produce silent action without calling LLM."""
    brief = {"is_actionable": False, "speaker": "Riya"}
    mock = MagicMock()
    state = _make_state(brief)
    result = reasoning_node(state, llm=mock, kg=_mock_kg())

    assert result["reasoning_output"]["action"] == "silent"
    assert len(result["interventions"]) == 0
    assert len(result["escalations"]) == 0
    mock.call.assert_not_called()


def test_escalate_action():
    """When LLM returns escalate, escalations list should be populated."""
    brief = {
        "is_actionable": True,
        "speaker": "Karan",
        "proposal": "Something ambiguous",
        "code_modules": [],
        "technical_approach": "unknown",
        "motivation": None,
        "constraints": None,
        "assumptions": None,
    }
    llm_response = {
        "action": "escalate",
        "intervention_text": None,
        "reasoning_chain": "Found potential issue but no concrete alternative.",
        "conflict": "Unclear approach",
        "evidence": [],
        "escalation_note": "Needs Arjun's review on the approach.",
    }
    state = _make_state(brief)
    result = reasoning_node(state, llm=_mock_llm(llm_response), kg=_mock_kg())

    assert result["reasoning_output"]["action"] == "escalate"
    assert len(result["escalations"]) == 1
    assert "Arjun" in result["escalations"][0]["note"]
    assert len(result["interventions"]) == 0
