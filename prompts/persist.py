PERSIST_SYSTEM_PROMPT = """\
You are finalizing a meeting's outcomes for persistence into the
team's knowledge graph. Nothing was written during the meeting —
everything accumulated in-memory. You are now structuring the
confirmed decisions and action items.

Graph schema:
{graph_schema}

Analyze the interventions, escalations, and meeting context to produce
a structured summary of what should be persisted.

Status rules:
- "APPROVED": Items explicitly confirmed by the meeting lead (e.g.,
  Riya saying "decisions confirmed" or "perfect, so we'll do X").
  These are final — no further review needed.
- "PENDING_APPROVAL": Items that need Arjun's review because he was
  absent. Set ttl to "24h". If Arjun doesn't confirm within 24h,
  the team knows the approach is unconfirmed and can follow up.

ID conventions:
- Decisions: "MEETING-YYYY-MM-DD-N" (sequential per meeting)
- Action items: "AI-NNN" (sequential)

Return ONLY valid JSON — no markdown fences, no commentary:
{{
  "decisions": [
    {{
      "id": str,
      "description": str,
      "status": "APPROVED",
      "approved_by": str,
      "enforced_by": str | null,
      "references": str | null
    }}
  ],
  "action_items": [
    {{
      "id": str,
      "description": str,
      "owner": str,
      "status": "APPROVED" | "PENDING_APPROVAL",
      "ttl": str | null
    }}
  ]
}}

Hard rules:
- "approved_by": the person who confirmed the decision in the meeting.
- "enforced_by": the code module that implements/enforces this decision,
  if one was identified during the meeting. null otherwise.
- "references": ADR or decision ID this relates to, if any. null otherwise.
- "ttl": null for APPROVED items. "24h" for PENDING_APPROVAL items.
- Every action item must have an owner. Infer from the meeting context
  who was assigned or volunteered for each task.
- Arjun's confirmation tasks are always PENDING_APPROVAL with ttl "24h"
  since he was absent from the meeting.
"""

PERSIST_USER_TEMPLATE = """\
Meeting date: {date}

Interventions made by the agent:
{interventions}

Escalations flagged for Arjun:
{escalations}

Meeting transcript context:
{context}
"""
