"""
Shared mock data and fixtures for tests.

These are the same responses the real LLM would produce, used to test
node logic without requiring an API key.
"""

MOCK_PLANNER_RESPONSES = {
    0: {
        "is_actionable": True,
        "speaker": "Riya",
        "proposal": None,
        "code_modules": [],
        "technical_approach": None,
        "motivation": None,
        "constraints": "Friday deadline for vendor payment integration",
        "assumptions": None,
    },
    1: {
        "is_actionable": True,
        "speaker": "Karan",
        "proposal": "Use webhook_handler.py with sync gateway call for vendor payments",
        "code_modules": ["webhook_handler.py"],
        "technical_approach": "sync",
        "motivation": "Speed — wants the fastest path to ship",
        "constraints": "Wednesday deadline",
        "assumptions": "Low effort — believes this is straightforward and easy",
    },
    2: {"is_actionable": False, "speaker": "Riya"},
    3: {"is_actionable": False, "speaker": "Karan"},
    4: {
        "is_actionable": True,
        "speaker": "Riya",
        "proposal": "Skip retry logic for v1, add it later",
        "code_modules": [],
        "technical_approach": "skip retry",
        "motivation": "Reduce scope to hit deadline",
        "constraints": "Tight on time — Friday deadline pressure",
        "assumptions": "Believes retries are extra work that can be deferred",
    },
    5: {"is_actionable": False, "speaker": "Riya"},
}

MOCK_REASONING_RESPONSES = {
    "webhook_handler.py": {
        "action": "speak",
        "intervention_text": (
            "webhook_handler.py is deprecated — we moved away from sync gateway "
            "calls after Incident #47, where a timeout caused a 12-minute outage "
            "under load. ADR-003 covers this.\n\n"
            "On effort: you don't need to build async from scratch. "
            "queue_consumer.py already handles payment gateway calls. "
            "Adding vendor payment means:\n"
            '  1. Add "VENDOR_PAYMENT" to MESSAGE_TYPES in config.py\n'
            "  2. Add one handler function in queue_consumer.py\n\n"
            "Same effort as sync. Wednesday is still realistic."
        ),
        "reasoning_chain": (
            "Karan proposes webhook_handler.py (sync) for speed. "
            "Queried graph: webhook_handler.py is DEPRECATED (ADR-003), "
            "caused Incident #47 (12-min outage). Replacement is "
            "queue_consumer.py (ACTIVE). Team assumes sync is less effort, "
            "but async infra already exists — same effort, same timeline."
        ),
        "conflict": "Proposal to use deprecated webhook_handler.py violates ADR-003",
        "evidence": ["ADR-003", "INC-47", "webhook_handler.py", "queue_consumer.py"],
        "escalation_note": None,
    },
    "skip retry": {
        "action": "speak",
        "intervention_text": (
            "Skipping retries on payments isn't safe to defer. A gateway timeout "
            "with no retry risks silent payment failures — the vendor doesn't "
            "get paid, nobody knows until it's too late.\n\n"
            "Good news: retries are already built into queue_consumer.py. "
            "The VENDOR_PAYMENT handler inherits RETRY_CONFIG from config.py "
            "automatically — 3 attempts, exponential backoff, zero extra scope.\n\n"
            "No extra work needed. Retries come for free."
        ),
        "reasoning_chain": (
            "Riya proposes skipping retries to cut scope. "
            "Queried graph: ADR-007 requires retries on all payment ops. "
            "queue_consumer.py already has retry logic via RETRY_CONFIG in config.py. "
            "VENDOR_PAYMENT inherits it automatically — zero extra work."
        ),
        "conflict": "Proposal to skip retries violates ADR-007",
        "evidence": ["ADR-007", "queue_consumer.py", "config.py"],
        "escalation_note": None,
    },
    "__default__": {
        "action": "silent",
        "intervention_text": None,
        "reasoning_chain": "No conflict detected with any active ADR or policy.",
        "conflict": None,
        "evidence": [],
        "escalation_note": None,
    },
}

MOCK_PERSIST_RESPONSE = {
    "decisions": [
        {
            "id": "MEETING-2026-07-01-1",
            "description": "Vendor payment via queue_consumer.py",
            "status": "APPROVED",
            "approved_by": "Riya",
            "enforced_by": "queue_consumer.py",
            "references": "ADR-003",
        }
    ],
    "action_items": [
        {
            "id": "AI-001",
            "description": "Add VENDOR_PAYMENT to MESSAGE_TYPES in config.py",
            "owner": "Karan",
            "status": "APPROVED",
        },
        {
            "id": "AI-002",
            "description": "Add vendor_payment handler in queue_consumer.py",
            "owner": "Karan",
            "status": "APPROVED",
        },
        {
            "id": "AI-003",
            "description": "Confirm vendor payment approach",
            "owner": "Arjun",
            "status": "PENDING_APPROVAL",
            "ttl": "24h",
        },
    ],
}
