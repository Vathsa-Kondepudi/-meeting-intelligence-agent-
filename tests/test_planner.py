"""Tests for the planner node — uses a mock LLM client."""

import json
from unittest.mock import MagicMock

import pytest
from parser import SpeakerTurn
from agent.planner import planner_node


def _make_state(turn: SpeakerTurn, context: list[str] | None = None):
    return {
        "current_turn": turn,
        "planner_brief": None,
        "reasoning_output": None,
        "interventions": [],
        "escalations": [],
        "meeting_context": context or [],
    }


def _mock_llm(response_json: dict) -> MagicMock:
    """Create a mock LLMClient that returns the given JSON."""
    mock = MagicMock()
    mock.call.return_value = {
        "text": json.dumps(response_json),
        "tool_calls": [],
        "stop_reason": "end_turn",
    }
    return mock


def test_actionable_turn_webhook():
    """Karan's webhook_handler.py proposal should be flagged as actionable."""
    turn = SpeakerTurn(
        speaker="Karan", role="Dev", timestamp="09:01",
        text="I looked at the codebase yesterday. Fastest path is webhook_handler.py.",
    )
    brief_response = {
        "is_actionable": True,
        "speaker": "Karan",
        "proposal": "Use webhook_handler.py with sync gateway call",
        "code_modules": ["webhook_handler.py"],
        "technical_approach": "sync",
        "motivation": "Speed",
        "constraints": "Wednesday deadline",
        "assumptions": "Low effort",
    }
    state = _make_state(turn)
    result = planner_node(state, llm=_mock_llm(brief_response))
    brief = result["planner_brief"]

    assert brief["is_actionable"] is True
    assert brief["speaker"] == "Karan"
    assert "webhook_handler.py" in brief["code_modules"]
    assert brief["technical_approach"] == "sync"


def test_non_actionable_turn():
    """Riya asking for concerns — no technical proposal."""
    turn = SpeakerTurn(
        speaker="Riya", role="PM", timestamp="09:02",
        text="Wednesday works. Any concerns?",
    )
    brief_response = {"is_actionable": False, "speaker": "Riya"}
    state = _make_state(turn)
    result = planner_node(state, llm=_mock_llm(brief_response))
    brief = result["planner_brief"]

    assert brief["is_actionable"] is False


def test_actionable_turn_retries():
    """Riya proposing to skip retries should be actionable."""
    turn = SpeakerTurn(
        speaker="Riya", role="PM", timestamp="09:05",
        text="What about retries — skip it for v1? Tight on time.",
    )
    brief_response = {
        "is_actionable": True,
        "speaker": "Riya",
        "proposal": "Skip retry logic for v1",
        "code_modules": [],
        "technical_approach": "skip retry",
        "motivation": "Reduce scope",
        "constraints": "Tight on time",
        "assumptions": "Retries are extra work",
    }
    state = _make_state(turn)
    result = planner_node(state, llm=_mock_llm(brief_response))
    brief = result["planner_brief"]

    assert brief["is_actionable"] is True
    assert brief["speaker"] == "Riya"
    assert "skip" in brief["technical_approach"].lower()


def test_none_turn():
    """None turn should produce None brief."""
    state = _make_state(None)
    mock = MagicMock()
    result = planner_node(state, llm=mock)
    assert result["planner_brief"] is None
    mock.call.assert_not_called()
