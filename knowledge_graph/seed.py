"""
Seed the Neo4j knowledge graph with Arjun's domain knowledge.

Run once:  python knowledge_graph/seed.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from knowledge_graph.graph import KnowledgeGraph


SEED_CYPHER = """
// --- Persons ---
MERGE (arjun:PERSON {name: "Arjun"})
  SET arjun.role = "Backend Engineer"
MERGE (karan:PERSON {name: "Karan"})
  SET karan.role = "Developer"
MERGE (riya:PERSON {name: "Riya"})
  SET riya.role = "Product Manager"

// --- Code Modules ---
MERGE (wh:CODE_MODULE {name: "webhook_handler.py"})
  SET wh.status = "DEPRECATED",
      wh.description = "Legacy sync payment handler. Do not use for new integrations. Causes timeout under load."

MERGE (qc:CODE_MODULE {name: "queue_consumer.py"})
  SET qc.status = "ACTIVE",
      qc.description = "Async payment handler. Retry logic built in via RETRY_CONFIG. Add new payment types here. Handles PAYMENT message type."

MERGE (cfg:CODE_MODULE {name: "config.py"})
  SET cfg.status = "ACTIVE",
      cfg.description = "Defines MESSAGE_TYPES and RETRY_CONFIG. RETRY_CONFIG = {max_attempts: 3, backoff: exponential}. Add VENDOR_PAYMENT to MESSAGE_TYPES to enable new type."

// --- Decisions (ADRs) ---
MERGE (adr3:DECISION {id: "ADR-003"})
  SET adr3.description = "All payment gateway calls must be async via queue_consumer.py. webhook_handler.py is deprecated.",
      adr3.status = "ACTIVE",
      adr3.date = "2026-03-15"

MERGE (adr7:DECISION {id: "ADR-007"})
  SET adr7.description = "All payment operations must have retry logic — min 3 attempts with exponential backoff.",
      adr7.status = "ACTIVE",
      adr7.date = "2026-03-15"

// --- Incidents ---
MERGE (inc47:INCIDENT {id: "INC-47"})
  SET inc47.description = "Sync webhook call timed out under load. 12-minute outage. March 14.",
      inc47.severity = "HIGH",
      inc47.date = "2026-03-14"

// --- Relationships ---
// ADR-003 supersedes webhook_handler.py
MERGE (adr3)-[:SUPERSEDES]->(wh)
// ADR-003 is enforced by queue_consumer.py
MERGE (adr3)-[:ENFORCED_BY]->(qc)
// ADR-003 was caused by Incident #47
MERGE (inc47)-[:CAUSED_BY]->(wh)

// ADR-007 enforced by queue_consumer.py and config.py
MERGE (adr7)-[:ENFORCED_BY]->(qc)
MERGE (adr7)-[:ENFORCED_BY]->(cfg)

// Ownership
MERGE (arjun)-[:OWNS]->(wh)
MERGE (arjun)-[:OWNS]->(qc)
MERGE (arjun)-[:OWNS]->(cfg)
MERGE (arjun)-[:AUTHORED]->(adr3)
MERGE (arjun)-[:AUTHORED]->(adr7)
"""


def seed():
    kg = KnowledgeGraph()
    try:
        if not kg.is_empty():
            print("Graph already seeded — skipping.")
            print("To re-seed, clear the database first:")
            print("  MATCH (n) DETACH DELETE n")
            return

        kg.query(SEED_CYPHER)

        counts = kg.query(
            "MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt ORDER BY label"
        )
        print("Graph seeded successfully:")
        for row in counts:
            print(f"  {row['label']}: {row['cnt']}")

        rels = kg.query(
            "MATCH ()-[r]->() RETURN type(r) AS rel, count(r) AS cnt ORDER BY rel"
        )
        print("Relationships:")
        for row in rels:
            print(f"  {row['rel']}: {row['cnt']}")
    finally:
        kg.close()


if __name__ == "__main__":
    seed()
