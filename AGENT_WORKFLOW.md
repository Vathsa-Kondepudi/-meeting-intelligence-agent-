# Agent Workflow

## Tools Used

| Tool | Role | What it did |
|---|---|---|
| **Claude.ai (web app)** | Architecture, design, thinking | All major design decisions — node consolidation, chunking strategy, persistence model, tool design. Used as a thinking partner, not a code generator. |
| **Cursor (Claude Sonnet 4.6)** | Code generation, refactoring, debugging | Generated all Python files, Cypher queries, test suite, LangGraph wiring. Handled file restructuring (6-node → 3-node), import updates across files, prompt iteration. |
| **LangGraph** | Agent orchestration | State machine for the meeting loop. `Command(goto=...)` routing, typed state with `MeetingState`, edge-free graph where each node decides its successor. |
| **Neo4j Aura (free tier)** | Knowledge graph | Stores domain knowledge — ADRs, incidents, code modules, ownership. Cypher for traversal. Seeded with `seed.py`, written back to by the persist node. |
| **Anthropic Claude API** | LLM inference | Powers planner (structured brief extraction), reasoning (graph-grounded conflict detection), and persist (meeting outcome structuring). Mock fallback available for demo. |

## Where AI Helped

- **Boilerplate speed.** Cursor generated all Python files, the LangGraph wiring, Cypher queries for seed data and graph persistence, and the full test suite. What would take hours of typing took minutes.
- **Cypher syntax.** I know graph traversal patterns from previous work at Uptime, but Cypher syntax isn't something I write daily. The AI got the `MERGE`/`OPTIONAL MATCH` patterns right on the first try — seed data, graph writes, and the example Cypher in the reasoning prompt.
- **Test suite.** 15 tests with mock LLM responses matching real API schemas — tedious to write manually, fast with AI. **Tests were entirely AI-generated.** I specified what each test should validate (e.g. "webhook proposal should trigger speak, skip-retry should trigger speak, non-actionable should be silent"), Cursor wrote the test code with proper mocks.
- **Prompt iteration.** The planner and reasoning prompts went through several versions. Claude.ai helped me think through edge cases: what if the brief has no proposal? what if the graph query returns empty? what if the same speaker talks twice with an intervention in between?
- **File restructuring.** When I decided to consolidate from 6 nodes to 3, Cursor handled all the import rewiring, state migration, and dead code cleanup across 10+ files without breaking anything.

## Where AI Failed and I Corrected

- **Architecture over-engineering.** The initial 6-node design was textbook LLM agent architecture — and completely wrong for this problem. Entity Extractor → Reflector → Retriever → Conflict Detector → Response Generator → Escalation Router. I asked: "should reasoning happen before, after, or alongside conflict detection?" They're the same step. Consolidated to Planner → Reasoning → Persist. Three nodes, each with one clear job.

- **Chunking correctness bug.** AI proposed `groupby(speaker)` over the full transcript upfront. This silently merges Riya 09:05 ("skip retries?") and Riya 09:07 ("decisions confirmed") into one chunk — because they're both Riya with no other speaker between them. But the agent intervenes after 09:05. Riya 09:07 is a *response to the agent*, not a continuation of the retries proposal. Merging them feeds a garbled two-part thought into the planner. I caught this by tracing the data flow manually. Fix: chunk lazily inside the loop, force a boundary when `agent_just_spoke`.

- **Real-time graph writes.** AI wrote decisions to Neo4j during the meeting as they happened. I pushed back: if Karan changes his mind mid-meeting (which he does — he switches from webhook_handler.py to queue_consumer.py after the agent intervenes), we'd have written stale nodes to the graph. Fix: accumulate in-memory, persist once at the end after Riya's confirmation, with `PENDING_APPROVAL` + 24h TTL for items needing Arjun's async sign-off.

- **4 tools → 1 tool.** AI built four specialized Neo4j tools: `get_module_info`, `find_alternative`, `check_policy`, `get_incident_history`. But the planner brief already tells reasoning exactly what to look for — module names, technical approach, topic. One compound Cypher query pulls module → ADRs → incidents → replacement in a single traversal. Fewer tools = more transparent to the reviewer (they see the exact Cypher and result, not a black-box function call).

- **Prompt examples leaked test data.** The planner prompt originally had examples using `webhook_handler.py` and "skip retry" — the exact scenarios in the demo transcript. This meant the LLM could pattern-match from the examples instead of genuinely reasoning about the turn. I caught this and replaced the examples with unrelated scenarios (JWT auth, compliance migration).

- **Cut unused schema fields.** AI added `scope_signal` and `decision_signal` to PlannerBrief. Neither was used downstream by the reasoning node. I cut them — "where does this get used?" is exactly what a reviewer would ask.

## AI-Generated vs Manually Changed — Summary

### AI generated
- All Python source files, Cypher queries, test suite (15 tests), prompt templates, LangGraph wiring, mock data, `run.py` display logic, `seed.py` graph population

### I changed
- Architecture consolidation (6 → 3 nodes)
- Lazy chunking with intervention boundary (correctness fix)
- Approval-gated persistence with `PENDING_APPROVAL` + TTL
- Single Cypher tool instead of four specialized tools
- Planner brief schema: added motivation, constraints, assumptions fields
- Prompt examples: replaced transcript-matching examples with unrelated ones
- Naming: `note_for_arjun` → `escalations` (owner-agnostic)
- Cut unused schema fields (`scope_signal`, `decision_signal`)

## Best Agent-User Interaction Artifact

This is from the Claude.ai session where I designed the chunking strategy. It led directly to the `TranscriptChunker` implementation and the `agent_spoke` boundary logic — the most architecturally important piece of the parser.

---

**Me:** The chunker groups by speaker. But what happens when Riya says something at 09:05, the agent intervenes, and then Riya continues at 09:07? They're both Riya — same speaker. The groupby merges them.

**Claude:** You're right — that's a bug. If the agent intervenes between two turns from the same speaker, the second turn is a response to the intervention, not a continuation of the first. Merging them would feed the planner a garbled input: half proposal, half confirmation.

**Me:** So we need the chunker to know when the agent spoke. But the chunker shouldn't be coupled to the graph state. How do we pass that signal without making the chunker stateful about the graph?

**Claude:** The chunker can accept a parameter: `agent_spoke: bool`. The graph node (`build_turn`) checks the previous reasoning output — if `action == "speak"`, it passes `agent_spoke=True` to the chunker. The chunker's only job is: "should I break here?" It doesn't need to know why the agent spoke, just that it did.

**Me:** That works. The chunker stays a pure text utility — no imports from the agent layer, no knowledge of MeetingState. The boundary decision lives in `build_turn`, which has access to the state.

---

This interaction shaped three design decisions:
1. The chunker is a stateful iterator that lives *outside* LangGraph state — its internals (cursor position, line grouping) never touch `MeetingState`
2. `build_turn` is the only node that talks to the chunker, and it passes exactly one signal: `agent_spoke`
3. The intervention boundary is tested explicitly in `test_parser.py::test_intervention_boundary`

## How a Teammate Should Audit This Work

### Step 1: Run the demo
```bash
python run.py --mock
```
No API keys needed. Check that the output matches the expected flow:
- Turn 1 → silent (deadline, no proposal)
- Turn 2 → speak (webhook_handler.py conflict, offers queue_consumer.py)
- Turn 3 → silent (question)
- Turn 4 → silent (agreement)
- Turn 5 → speak (skip retries conflict, shows retries are free)
- Persist → 2 APPROVED + 1 PENDING_APPROVAL action items

### Step 2: Run the tests
```bash
python -m pytest tests/ -v
```
15 tests, all mocked. No API keys. Covers parser, planner, reasoning, and full integration.

### Step 3: Trace an intervention
Pick any intervention from the demo output. Follow the chain:
1. **Planner brief** — does the proposal match what the speaker actually said?
2. **Reasoning chain** — does it reference real graph nodes (ADR IDs, module names)?
3. **Evidence** — are these actual nodes in `knowledge_graph/seed.py`?
4. **Intervention text** — does it address the team's motivation (speed, effort), not just block?

### Step 4: Check the graph schema
Read `knowledge_graph/seed.py` and `knowledge_graph/graph.py`. Verify:
- The seed data matches the domain described in `codebase/payment-service/`
- The reasoning prompt's Cypher examples match the actual schema
- The persist node's Cypher writes match the schema

### Step 5: Check persistence logic
In `agent/meeting_agent.py`, verify:
- `APPROVED` for items confirmed in-meeting
- `PENDING_APPROVAL` with TTL for items needing async review
- Graph writes happen only in `persist_node`, never during the loop

## Validation Checklist

| Check | Expected | Status |
|---|---|---|
| Turn 1 (deadline) | Silent — context only, no proposal | ✓ |
| Turn 2 (webhook_handler.py) | Speak — ADR-003 conflict, offers queue_consumer.py | ✓ |
| Turn 3 (any concerns?) | Silent — question, not a proposal | ✓ |
| Turn 4 (agrees to switch) | Silent — acknowledgment | ✓ |
| Turn 5 (skip retries) | Speak — ADR-007 conflict, retries are free | ✓ |
| Persist: action items | 2 APPROVED (Karan) + 1 PENDING (Arjun, 24h TTL) | ✓ |
| Persist: decisions | 1 APPROVED (vendor payment via queue_consumer.py) | ✓ |
| False positives | 0 — silent on all non-conflict turns | ✓ |
