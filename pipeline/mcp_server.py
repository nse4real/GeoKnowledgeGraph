"""
mcp_server.py
=============
GeoKnowledgeGraph — stdio MCP server for guarded, read-only graph Q&A.

Any MCP client (Claude Code, Kimi, ...) can ask questions in natural language:
the agent reads the schema, picks a catalogue query or writes Cypher, and this
server executes it behind the geokg_qa guard (Neo4j Community has no read-only
user, so read-only is enforced here). Every result includes the Cypher that ran.

Credentials come from NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD (+
optional NEO4J_DATABASE). Nothing is printed to stdout; the MCP protocol owns
stdout and any logging goes to stderr.
"""

from __future__ import annotations

import os
from contextlib import contextmanager

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from neo4j import GraphDatabase, READ_ACCESS

from geokg_qa import (
    GuardError,
    describe_error,
    load_catalogue,
    load_schema_text,
    run_catalogue,
    run_guarded,
)

server = MCPServer(
    name="geokg",
    instructions=(
        "Read-only access to the GeoKnowledgeGraph Norwegian Continental Shelf "
        "graph. Call get_schema first, prefer list_queries/run_query for the 20 "
        "curated questions, and use run_cypher only for what the catalogue does "
        "not cover. Return scalar columns: nodes and relationships come back as "
        "driver text, not structured data."
    ),
)

_driver = None


def _get_driver():
    global _driver
    if _driver is None:
        missing = [key for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
                   if not os.environ.get(key)]
        if missing:
            raise GuardError(f"missing environment variables: {', '.join(missing)}")
        _driver = GraphDatabase.driver(
            os.environ["NEO4J_URI"],
            auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
            notifications_min_severity="WARNING",
        )
    return _driver


@contextmanager
def _session():
    session = _get_driver().session(
        database=os.environ.get("NEO4J_DATABASE", "neo4j"),
        default_access_mode=READ_ACCESS,
    )
    try:
        yield session
    finally:
        session.close()


def _guarded(fn, *args):
    try:
        return fn(*args)
    except GuardError as exc:
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        raise ToolError(describe_error(exc)) from exc


def _list_queries() -> list:
    return [
        {"id": query_id, "title": entry["title"], "params": entry["params"]}
        for query_id, entry in load_catalogue().items()
    ]


def _run_query(query_id: str, params: dict | None) -> dict:
    with _session() as session:
        return run_catalogue(session, query_id, params)


def _run_cypher(cypher: str, params: dict | None) -> dict:
    with _session() as session:
        return run_guarded(session, cypher, params)


@server.tool(
    description=(
        "Return the graph schema (labels, relationship types, properties) plus "
        "the catalogue header notes: the repository discovery definition and the "
        "depth references used by formation tops, plus the repository glossary. "
        "Read this before writing Cypher."
    )
)
def get_schema() -> str:
    return _guarded(load_schema_text)


@server.tool(
    description=(
        "List the 20 curated analytical queries (Q1-Q20) with their titles and "
        "parameter defaults. Prefer these over hand-written Cypher."
    )
)
def list_queries() -> list:
    return _guarded(_list_queries)


@server.tool(
    description=(
        "Run one curated catalogue query by id (e.g. 'Q4') with optional "
        "parameter overrides. Unknown ids, unknown parameter names and wrong "
        "parameter types are refused. Returns the Cypher that ran, its params, "
        "columns, up to 200 rows, a truncated flag and Neo4j unknown-name warnings."
    )
)
def run_query(query_id: str, params: dict | None = None) -> dict:
    return _guarded(_run_query, query_id, params)


@server.tool(
    description=(
        "Run a read-only Cypher query under guard: no writes, no EXPLAIN/PROFILE, "
        "no apoc.*, no procedure calls, no LOAD CSV, 10 s timeout, at most 200 "
        "rows (truncated flag set when more exist). Return scalar columns only: "
        "nodes and relationships come back as driver text, not structured data. "
        "The result includes the exact Cypher and params that ran, plus Neo4j's "
        "unknown-name diagnostics (code, description, EXPLAIN position)."
    )
)
def run_cypher(cypher: str, params: dict | None = None) -> dict:
    return _guarded(_run_cypher, cypher, params)


if __name__ == "__main__":
    server.run()
