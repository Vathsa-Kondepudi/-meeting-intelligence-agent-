import os
from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

GRAPH_SCHEMA = """
Nodes:
  (:PERSON {name, role})
  (:DECISION {id, description, status})
  (:INCIDENT {id, description, severity, date})
  (:CODE_MODULE {name, status, description})
  (:ACTION_ITEM {id, description, owner, status, created_at, ttl})

Relationships:
  (DECISION)-[:SUPERSEDES]->(CODE_MODULE)
  (DECISION)-[:ENFORCED_BY]->(CODE_MODULE)
  (DECISION)-[:REFERENCES]->(DECISION)
  (INCIDENT)-[:CAUSED_BY]->(CODE_MODULE)
  (PERSON)-[:OWNS]->(CODE_MODULE)
  (PERSON)-[:AUTHORED]->(DECISION)
  (ACTION_ITEM)-[:ASSIGNED_TO]->(PERSON)
"""


class KnowledgeGraph:
    """Thin wrapper around the Neo4j driver."""

    def __init__(self, uri: str = None, username: str = None, password: str = None):
        self._driver = GraphDatabase.driver(
            uri or NEO4J_URI,
            auth=(username or NEO4J_USERNAME, password or NEO4J_PASSWORD),
        )

    def close(self):
        self._driver.close()

    def query(self, cypher: str, parameters: dict[str, Any] | None = None) -> list[dict]:
        """Execute a Cypher query and return results as a list of dicts."""
        with self._driver.session() as session:
            result = session.run(cypher, parameters or {})
            return [record.data() for record in result]

    def is_empty(self) -> bool:
        result = self.query("MATCH (n) RETURN count(n) AS cnt")
        return result[0]["cnt"] == 0

    def get_known_modules(self) -> list[str]:
        """Return all CODE_MODULE names — used by the planner prompt."""
        rows = self.query("MATCH (m:CODE_MODULE) RETURN m.name AS name")
        return [r["name"] for r in rows]
