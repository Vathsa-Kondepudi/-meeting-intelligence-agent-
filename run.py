"""
Demo entry point — Meeting Intelligence Agent.

Usage:
  python run.py          # Live mode (requires ANTHROPIC_API_KEY + Neo4j)
  python run.py --mock   # Mock mode (no API keys needed)

Seed the graph first (live mode only): python knowledge_graph/seed.py
"""

from __future__ import annotations

import json
import sys
from unittest.mock import MagicMock

from dotenv import load_dotenv

load_dotenv()

from agent.meeting_agent import build_meeting_graph
from tests.conftest import (
    MOCK_PLANNER_RESPONSES,
    MOCK_REASONING_RESPONSES,
    MOCK_PERSIST_RESPONSE,
)


class MockLLMClient:
    """
    Fake LLM that returns pre-built responses matching the real API schema.
    No API key needed — demonstrates the full pipeline with deterministic output.
    """

    def __init__(self):
        self._planner_call_count = 0

    def call(self, system_prompt: str, user_prompt: str, tools=None) -> dict:
        lower = system_prompt.lower()
        if "you are the planner for" in lower:
            return self._planner_response()
        if "you are arjun's meeting agent" in lower:
            return self._reasoning_response(user_prompt)
        if "finalizing" in lower:
            return {"text": json.dumps(MOCK_PERSIST_RESPONSE), "tool_calls": [], "stop_reason": "end_turn"}
        return {"text": "{}", "tool_calls": [], "stop_reason": "end_turn"}

    def continue_with_tool_result(self, system_prompt, messages, tools):
        return {"text": "{}", "tool_calls": [], "stop_reason": "end_turn"}

    def _planner_response(self) -> dict:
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


def load_transcript(path: str = "meeting/transcript.txt") -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def main():
    mock_mode = "--mock" in sys.argv

    print("\n" + "=" * 60)
    print("  MEETING INTELLIGENCE AGENT")
    print("  Representing: Arjun (Backend Engineer, Payment Service)")
    if mock_mode:
        print("  Mode: MOCK (no API keys required)")
    print("=" * 60)

    if mock_mode:
        kg = MagicMock()
        kg.get_known_modules.return_value = [
            "webhook_handler.py", "queue_consumer.py", "config.py"
        ]
        kg.query.return_value = []
        kg.is_empty.return_value = False
        llm = MockLLMClient()
        print("\n  [OK] Mock KG ready")
        print("  [OK] Mock LLM ready")
    else:
        from llm import LLMClient
        from knowledge_graph.graph import KnowledgeGraph

        try:
            kg = KnowledgeGraph()
            if kg.is_empty():
                print("\n  [!] Knowledge graph is empty. Run: python knowledge_graph/seed.py")
                sys.exit(1)
            print("\n  [OK] Connected to Neo4j")
        except Exception as e:
            print(f"\n  [ERROR] Neo4j connection failed: {e}")
            sys.exit(1)

        try:
            llm = LLMClient()
            print("  [OK] LLM client ready")
        except RuntimeError as e:
            print(f"\n  [ERROR] {e}")
            sys.exit(1)

    transcript = load_transcript()
    compiled_graph, chunker = build_meeting_graph(transcript, kg=kg, llm=llm)

    print("\n" + "-" * 60)
    print("  Processing transcript...\n")

    initial_state = {
        "current_turn": None,
        "planner_brief": None,
        "reasoning_output": None,
        "interventions": [],
        "escalations": [],
        "meeting_context": [],
    }

    turn_num = 0
    intervention_num = 0
    all_interventions = []
    all_escalations = []
    persist_result = None

    for event in compiled_graph.stream(initial_state):
        for node_name, node_output in event.items():

            if node_name == "build_turn":
                turn = node_output.get("current_turn")
                if turn:
                    turn_num += 1
                    print(f"[Turn {turn_num}] [{turn.timestamp}] {turn.speaker} ({turn.role}):")
                    print(f"  {turn.text[:200]}{'...' if len(turn.text) > 200 else ''}")
                    print()

            elif node_name == "planner":
                brief = node_output.get("planner_brief")
                if brief:
                    if not brief.get("is_actionable"):
                        print("  Planner: not actionable -- skipping reasoning\n")
                    else:
                        print("  Planner Brief:")
                        if brief.get("proposal"):
                            print(f"    Proposal:    {brief['proposal']}")
                        if brief.get("technical_approach"):
                            print(f"    Approach:    {brief['technical_approach']}")
                        if brief.get("motivation"):
                            print(f"    Motivation:  {brief['motivation']}")
                        if brief.get("constraints"):
                            print(f"    Constraints: {brief['constraints']}")
                        if brief.get("assumptions"):
                            print(f"    Assumptions: {brief['assumptions']}")
                        if brief.get("code_modules"):
                            print(f"    Modules:     {', '.join(brief['code_modules'])}")
                        print()

            elif node_name == "reasoning":
                output = node_output.get("reasoning_output")
                if output:
                    action = output.get("action", "silent")
                    if action == "silent":
                        print("  Reasoning: silent -- no conflict\n")
                    else:
                        print(f"  Reasoning: {action.upper()}")
                        if output.get("conflict"):
                            print(f"    Conflict: {output['conflict']}")
                        if output.get("reasoning_chain"):
                            print(f"    Chain:    {output['reasoning_chain']}")
                        if output.get("evidence"):
                            print(f"    Evidence: {', '.join(output['evidence'])}")
                        print()

                for intv in node_output.get("interventions", []):
                    intervention_num += 1
                    print("  " + "-" * 50)
                    print(f"  AGENT INTERVENTION #{intervention_num}")
                    print("  " + "-" * 50)
                    print(f"  AGENT (Arjun):")
                    for line in intv["text"].strip().split("\n"):
                        print(f"    {line}")
                    print("  " + "-" * 50 + "\n")
                    all_interventions.append(intv)

                all_escalations.extend(node_output.get("escalations", []))

            elif node_name == "persist":
                ro = node_output.get("reasoning_output", {})
                persist_result = ro.get("persist_result")

    # --- Post-meeting summary ---
    print("\n" + "=" * 60)
    print("  POST-MEETING SUMMARY")
    print("=" * 60)

    print(f"\n  Interventions: {len(all_interventions)}")
    for i, intv in enumerate(all_interventions, 1):
        print(f"    {i}. [{intv.get('turn', '?')}] {intv.get('conflict', 'N/A')}")

    if all_escalations:
        print(f"\n  Escalations for Arjun: {len(all_escalations)}")
        for i, esc in enumerate(all_escalations, 1):
            print(f"    {i}. {esc.get('note', 'N/A')}")
    else:
        print("\n  Escalations: 0 -- all conflicts resolved live")

    if persist_result:
        print("\n  --- Graph Persistence ---")

        for d in persist_result.get("decisions", []):
            print(f"\n  Decision [{d.get('status')}]: {d.get('description', 'N/A')}")

        for item in persist_result.get("action_items", []):
            ttl = f" (TTL: {item['ttl']})" if item.get("ttl") else ""
            print(f"\n  Action Item [{item.get('status')}]: {item.get('description', 'N/A')}")
            print(f"    Owner: {item.get('owner', 'N/A')}{ttl}")

    print("\n" + "=" * 60 + "\n")

    if not mock_mode:
        kg.close()


if __name__ == "__main__":
    main()
