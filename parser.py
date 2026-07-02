"""
Transcript parser and lazy chunker.

Parses raw transcript lines and builds speaker turns lazily inside the
LangGraph loop. Two chunk boundaries:
  1. Speaker changes (natural turn boundary)
  2. Agent just spoke (intervention boundary — next lines are a response
     to the agent, not a continuation of the previous speaker's thought)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LINE_PATTERN = re.compile(
    r"\[(\d{2}:\d{2})\]\s+(\w+)\s+\(([^)]+)\):\s*(.*)", re.DOTALL
)


@dataclass
class TranscriptLine:
    timestamp: str
    speaker: str
    role: str
    text: str


@dataclass
class SpeakerTurn:
    speaker: str
    role: str
    timestamp: str
    text: str


class TranscriptChunker:
    """
    Stateful iterator that builds speaker turns lazily.

    Keeps its own cursor and lines internally — these never
    touch the LangGraph global state.
    """

    def __init__(self, raw_transcript: str):
        self.lines = self._parse_lines(raw_transcript)
        self.cursor = 0

    def next_turn(self, agent_spoke: bool = False) -> SpeakerTurn | None:
        """
        Build the next speaker turn starting from the current cursor.

        If agent_spoke is True, we force a chunk boundary even if the
        same speaker continues — because the next lines are a response
        to the agent's intervention, not a continuation.
        """
        if self.cursor >= len(self.lines):
            return None

        first = self.lines[self.cursor]
        chunk_lines = [first]
        i = self.cursor + 1

        if not agent_spoke:
            while i < len(self.lines) and self.lines[i].speaker == first.speaker:
                chunk_lines.append(self.lines[i])
                i += 1

        self.cursor = i

        return SpeakerTurn(
            speaker=first.speaker,
            role=first.role,
            timestamp=first.timestamp,
            text=" ".join(line.text for line in chunk_lines),
        )

    def _parse_lines(self, raw: str) -> list[TranscriptLine]:
        lines = []
        for block in raw.strip().split("\n\n"):
            block = block.strip()
            if not block:
                continue
            flat = " ".join(block.split("\n"))
            flat = re.sub(r"\s+", " ", flat).strip()
            m = LINE_PATTERN.match(flat)
            if m:
                lines.append(
                    TranscriptLine(
                        timestamp=m.group(1),
                        speaker=m.group(2),
                        role=m.group(3),
                        text=m.group(4).strip(),
                    )
                )
        return lines
