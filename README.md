# Meeting Intelligence Agent

An agent that represents a domain expert (Arjun, backend engineer, payment service) in sprint planning meetings. It queries a Neo4j knowledge graph for ADRs, incidents, and module status — catches conflicts before they become incidents, and captures decisions so nothing gets lost.

## Quick Start

```bash
# Clone and install
git clone <repo>
cd meeting_agent
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Mac/Linux
pip install -r requirements.txt
```

### Demo Path 1: Live mode (with API key)

If you have an Anthropic API key and want to see the LLM reason in real time:

```bash
cp .env.example .env
# Edit .env: add Neo4j Aura credentials + ANTHROPIC_API_KEY
python knowledge_graph/seed.py   # seed the graph
python run.py                    # run the agent
```

**What to look at:** The reasoning node writes Cypher queries to Neo4j, gets real graph data back, and decides whether to intervene. Watch the planner brief → reasoning chain → evidence → intervention text trail. Each intervention should trace back to actual graph nodes.

**How to measure it:** Turn 1 (deadline) should be silent. Turn 2 (webhook_handler.py) should speak with ADR-003 evidence. Turns 3-4 should be silent. Turn 5 (skip retries) should speak with ADR-007 evidence. Zero false positives. See the validation checklist in `AGENT_WORKFLOW.md`.

### Demo Path 2: Mock mode (no API keys)

```bash
python run.py --mock
```

Runs the full pipeline with deterministic pre-built responses. Same output structure, same graph flow, no API keys or Neo4j needed. The mock responses are the same JSON schemas the real LLM produces.

### Demo Path 3: Tests

```bash
python -m pytest tests/ -v
```

15 tests, no API keys needed. All LLM calls mocked with `unittest.mock.patch`. Covers parser, planner, reasoning, and full end-to-end integration.

## Architecture

```
build_turn  →  planner  →  reasoning  →  (loop)  →  persist  →  END
(lazy chunker) (LLM brief)  (LLM + Neo4j)          (write to graph)
```

Three nodes in the main loop, one persist node at exit. Built on LangGraph with `Command(goto=...)` for routing.

**build_turn** — Lazy chunker. Feeds one speaker turn at a time. Forces a chunk boundary when the agent just spoke — prevents merging a speaker's pre-intervention and post-intervention turns into one garbled thought. The chunker is a stateful iterator that lives outside LangGraph state — its internals never touch `MeetingState`.

**planner** — LLM extracts a structured brief: proposal, motivation, constraints, assumptions, code modules. Captures *why* someone is proposing something, not just *what*. This is what makes interventions say "same effort, Wednesday still works" instead of just "that's deprecated."

**reasoning** — LLM receives the planner brief, uses `query_graph(cypher)` to query Neo4j. One compound Cypher query pulls module status + ADRs + incidents + replacement. Decides: `speak` (conflict + concrete alternative), `escalate` (issue but insufficient evidence), or `silent` (no conflict). If the planner brief has no proposal, the reasoning node skips the LLM call entirely — a code-level guard against unnecessary intervention.

**persist** — Runs once after the transcript ends. Structures decisions and action items with `APPROVED` / `PENDING_APPROVAL` status, writes to Neo4j. Pending items get a 24h TTL for async review.

## File Structure

```
meeting_agent/
  agent/
    planner.py              # Node 1: structured brief extraction
    reasoning.py            # Node 2: LLM + query_graph tool
    meeting_agent.py        # MeetingState + graph wiring + persist node
  prompts/
    planner.py              # Planner system prompt + user template
    reasoning.py            # Reasoning system prompt + tool schema
    persist.py              # Persist system prompt + user template
  knowledge_graph/
    graph.py                # Neo4j wrapper + schema
    seed.py                 # Seeds graph with domain knowledge
  codebase/
    payment-service/        # Mock codebase (the code the agent reasons about)
      webhook_handler.py    # Deprecated sync handler (Incident #47)
      queue_consumer.py     # Active async handler with retry logic
      config.py             # MESSAGE_TYPES + RETRY_CONFIG
  meeting/
    transcript.txt          # Sprint planning transcript
  tests/
    conftest.py             # Shared mock data (also powers --mock mode)
    test_parser.py          # Chunker unit tests
    test_planner.py         # Planner mock tests
    test_reasoning.py       # Reasoning mock tests
    test_integration.py     # Full end-to-end flow
  parser.py                 # Transcript parser + lazy chunker
  llm.py                    # Claude API client
  run.py                    # Demo entry point (--mock for no API keys)
  SUBMISSION.md             # Problem understanding, architecture, tradeoffs
  AGENT_WORKFLOW.md         # AI tool usage, best interaction artifact, audit guide
```

## Demo Output

The demo processes a 6-line sprint planning transcript and produces:

- **2 interventions**: ADR-003 violation (webhook_handler.py) and ADR-007 violation (skip retries)
- **0 escalations**: Both conflicts resolved live with concrete alternatives
- **3 action items**: 2 approved (Karan), 1 pending Arjun's review (24h TTL)
- **1 decision**: Vendor payment via queue_consumer.py (approved)

## Assumptions & Limitations

- **Single-domain agent** — one expert's knowledge, not a general meeting assistant. This system is designed for the demo transcript scenario.
- **Fixed transcript format** — `[timestamp] Speaker (Role): text`. In production, this comes from a transcription service.
- **Mock codebase** — three files representing Arjun's payment service, seeded into the knowledge graph.
- **Approval is simulated** — in production, Arjun would approve pending items via Slack/email.

## Future Improvements

### build_turn → Real-time audio input
The current `build_turn` node reads from a static transcript file, but the `TranscriptChunker` interface is already designed for streaming: it consumes one turn at a time via `next_turn()`, not batch processing. Replacing the file reader with a **voice agent pipeline** (Whisper/Deepgram for transcription + speaker diarization) would make this work with live meetings. The chunker's lazy evaluation and intervention boundary logic carry over unchanged — the only change is the input source, not the chunking logic.

### planner → Already optimised for this pattern
The planner's structured brief schema (proposal, motivation, constraints, assumptions) is general enough to work across domains. It captures the *why* behind proposals, which is what makes downstream reasoning produce helpful interventions instead of just correct ones. The prompt and schema are domain-agnostic — swapping the `known_modules` list is all that's needed for a different team's codebase.

### reasoning → Multi-tool support for richer graphs
Currently uses one `query_graph(cypher)` tool. For larger knowledge graphs with hundreds of modules and thousands of ADRs, the reasoning node could benefit from **specialised retrieval tools** — semantic search over ADR descriptions, vector similarity for finding related incidents, or a pre-built index of module dependencies. The single-tool design works at demo scale; production scale would need retrieval optimisation.

### reasoning → Confidence calibration
The speak/escalate/silent decision is currently binary — the LLM decides based on the prompt. Adding a **confidence score** (0-1) to the reasoning output would let the system tune the intervention threshold: high confidence → speak, medium → escalate, low → silent. This would reduce false positives in production where the graph is noisier.

### persist → Graph compounding across meetings
The persist node writes decisions and action items from one meeting. The graph compounds naturally — decisions made today become context for the next meeting. But there's no **cross-meeting linking** yet. Adding `(DECISION)-[:FOLLOWS]->(DECISION)` relationships and `(MEETING {date, participants})` nodes would let the agent say: "we discussed this last sprint and decided X — has anything changed?"

### Multi-agent support
One agent per domain expert. In a meeting with 3 absent engineers, you'd need 3 agents with separate graph partitions, each monitoring for conflicts in their domain. The architecture supports this — each agent is a separate graph instance with its own planner/reasoning prompts — but the orchestration layer (which agent speaks when, how to avoid conflicting interventions) doesn't exist yet.

### Async escalation integration
`PENDING_APPROVAL` items currently just sit in the graph with a TTL. In production, these should trigger **Slack/Teams/email notifications** to the absent expert with the full reasoning chain attached, and a one-click approve/reject flow that writes the result back to the graph.

### Hallucination guardrails at code level
The reasoning prompt says "every claim must trace back to a graph node." This is prompt-level enforcement. A code-level guardrail would **validate the reasoning output against the actual graph query results** — checking that every module name, ADR ID, and incident reference in the intervention text actually appeared in the Cypher result set. This moves from "the LLM is told not to hallucinate" to "the system verifies it didn't."
