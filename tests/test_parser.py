"""Tests for transcript parser and lazy chunker."""

import pytest
from parser import TranscriptChunker, TranscriptLine

SAMPLE_TRANSCRIPT = """\
[09:00] Riya (PM): Morning everyone. Sprint goal this week — ship the new vendor payment integration.

[09:01] Karan (Dev): I looked at the codebase yesterday. Fastest path is webhook_handler.py.

[09:02] Riya (PM): Wednesday works. Any concerns?

[09:04] Karan (Dev): Oh I didn't realize queue_consumer.py was handling the same gateway.

[09:05] Riya (PM): Good catch. What about retries?
"""


def test_parse_lines():
    chunker = TranscriptChunker(SAMPLE_TRANSCRIPT)
    assert len(chunker.lines) == 5
    assert chunker.lines[0].speaker == "Riya"
    assert chunker.lines[1].speaker == "Karan"
    assert chunker.lines[2].speaker == "Riya"


def test_next_turn_groups_same_speaker():
    transcript = """\
[09:00] Riya (PM): First line.

[09:01] Riya (PM): Second line.

[09:02] Karan (Dev): Different speaker.
"""
    chunker = TranscriptChunker(transcript)
    turn1 = chunker.next_turn()
    assert turn1.speaker == "Riya"
    assert "First line" in turn1.text
    assert "Second line" in turn1.text

    turn2 = chunker.next_turn()
    assert turn2.speaker == "Karan"


def test_intervention_boundary():
    """When agent_spoke=True, force a chunk boundary even if same speaker."""
    transcript = """\
[09:00] Riya (PM): First thought.

[09:01] Riya (PM): After agent spoke.

[09:02] Karan (Dev): Something else.
"""
    chunker = TranscriptChunker(transcript)

    turn1 = chunker.next_turn(agent_spoke=False)
    assert turn1.speaker == "Riya"
    assert "First thought" in turn1.text
    assert "After agent spoke" in turn1.text

    chunker2 = TranscriptChunker(transcript)
    t1 = chunker2.next_turn(agent_spoke=False)
    assert t1.speaker == "Riya"
    assert "First thought" in t1.text
    assert "After agent spoke" in t1.text

    chunker3 = TranscriptChunker(transcript)
    t1 = chunker3.next_turn(agent_spoke=True)
    assert t1.speaker == "Riya"
    assert "First thought" in t1.text
    assert "After agent spoke" not in t1.text

    t2 = chunker3.next_turn(agent_spoke=False)
    assert t2.speaker == "Riya"
    assert "After agent spoke" in t2.text


def test_exhaustion():
    chunker = TranscriptChunker("[09:00] Riya (PM): Only line.")
    turn1 = chunker.next_turn()
    assert turn1 is not None
    turn2 = chunker.next_turn()
    assert turn2 is None


def test_full_demo_transcript():
    chunker = TranscriptChunker(SAMPLE_TRANSCRIPT)
    turns = []
    while True:
        t = chunker.next_turn(agent_spoke=False)
        if t is None:
            break
        turns.append(t)

    speakers = [t.speaker for t in turns]
    assert speakers == ["Riya", "Karan", "Riya", "Karan", "Riya"]
