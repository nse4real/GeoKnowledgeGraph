"""Verify all analytical queries against a reviewed, live-graph snapshot."""

from __future__ import annotations

import argparse
import json
import math
import os
from collections.abc import Mapping
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

from neo4j_loader import split_cypher_statements


ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "cypher" / "expected_results.json"
QUERY_IDS = [f"Q{i}" for i in range(1, 19)]


def normalize(value):
    """Convert driver values recursively to deterministic JSON values."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, Mapping):
        return {key: normalize(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    for method in ("iso_format", "isoformat"):
        formatter = getattr(value, method, None)
        if callable(formatter):
            return formatter()
    return str(value)


def query_snapshot(query_id, columns, rows):
    """Pin every row, except the interchangeable interior of Q11's path."""
    rows = normalize(rows)
    if query_id == "Q11":
        for row in rows:
            route = row["route"]
            row["route"] = {
                "length": len(route),
                "first": route[0] if route else None,
                "last": route[-1] if route else None,
            }
    return {"row_count": len(rows), "columns": list(columns), "rows": rows}


def compare_results(expected, actual, path="result") -> list[str]:
    """Return mismatch locations; floats use an absolute tolerance of 1e-6."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        if expected.keys() != actual.keys():
            return [f"{path}: keys differ"]
        return [
            mismatch
            for key in sorted(expected)
            for mismatch in compare_results(expected[key], actual[key], f"{path}.{key}")
        ]
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return [f"{path}: lengths differ"]
        return [
            mismatch
            for i, (left, right) in enumerate(zip(expected, actual))
            for mismatch in compare_results(left, right, f"{path}[{i}]")
        ]
    numeric = (int, float)
    if (type(expected) in numeric and type(actual) in numeric
            and (isinstance(expected, float) or isinstance(actual, float))):
        equal = math.isclose(expected, actual, rel_tol=0, abs_tol=1e-6)
    else:
        equal = type(expected) is type(actual) and expected == actual
    return [] if equal else [f"{path}: values differ"]


def read_query(tx, query, query_id):
    result = tx.run(query)
    return query_snapshot(query_id, result.keys(), [dict(record) for record in result])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the snapshot from the live graph")
    args = parser.parse_args()
    statements = split_cypher_statements(
        (ROOT / "cypher" / "04_analytical_queries.cypher").read_text(encoding="utf-8")
    )
    if len(statements) != len(QUERY_IDS):
        print(f"FAIL: expected {len(QUERY_IDS)} query statements, found {len(statements)}")
        return 1
    expected = {}
    if not args.write:
        if not SNAPSHOT.exists():
            print("FAIL: cypher/expected_results.json is missing; load the real data, then run "
                  "pipeline/verify_queries.py --write and review the snapshot.")
            return 1
        expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        if set(expected) != set(QUERY_IDS):
            print(f"FAIL: snapshot must contain exactly {QUERY_IDS[0]} through {QUERY_IDS[-1]}")
            return 1
    required = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
    if any(not os.environ.get(key) for key in required):
        print("FAIL: set NEO4J_URI, NEO4J_USER, and NEO4J_PASSWORD before running")
        return 1

    snapshots = {}
    failed = False
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    ) as driver:
        with driver.session(
            database=os.environ.get("NEO4J_DATABASE", "neo4j"),
            default_access_mode=READ_ACCESS,
        ) as session:
            for query_id, statement in zip(QUERY_IDS, statements):
                try:
                    actual = session.execute_read(read_query, statement, query_id)
                except Exception as exc:
                    # Driver error messages can include connection details. Only print the type.
                    print(f"FAIL {query_id}: query execution failed ({type(exc).__name__})")
                    failed = True
                    continue
                snapshots[query_id] = actual
                mismatches = [] if args.write else compare_results(expected[query_id], actual)
                if mismatches:
                    print(f"FAIL {query_id}: {mismatches[0]}")
                    failed = True
                else:
                    suffix = " (snapshot captured)" if args.write else ""
                    print(f"PASS {query_id}{suffix}")
    if failed:
        return 1
    if args.write:
        SNAPSHOT.write_text(json.dumps(snapshots, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                            encoding="utf-8")
        print("Wrote cypher/expected_results.json; review its diff before accepting it.")
    print(f"{len(QUERY_IDS)}/{len(QUERY_IDS)} PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
