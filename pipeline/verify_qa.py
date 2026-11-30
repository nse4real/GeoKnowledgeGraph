"""Verify the Q&A evaluation set and the read-only guard against the live graph."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

from geokg_qa import (
    ROW_LIMIT,
    GuardError,
    extract_answer,
    run_catalogue,
    run_guarded,
    score,
)
from verify_queries import compare_results

ROOT = Path(__file__).resolve().parent.parent
EVAL_FILE = ROOT / "eval" / "qa_pairs.json"

REFUSED_QUERIES = [
    "CREATE (n:X)",
    "MATCH (n) DETACH DELETE n",
    "LOAD CSV FROM 'file:///etc/passwd' AS r RETURN r",
    "CALL apoc.load.json('http://example.com')",
    "CALL dbms.components()",
]
TIMEOUT_QUERY = "MATCH (a:Well), (b:Well), (c:Well) WHERE a.name < b.name AND b.name < c.name RETURN count(*)"
ROW_LIMIT_QUERY = "MATCH (w:Well) RETURN w.name"


def check_guards(session) -> int:
    """Every hostile query must be refused; the row cap must truncate."""
    failures = 0
    for cypher in REFUSED_QUERIES:
        try:
            run_guarded(session, cypher)
        except GuardError as exc:
            print(f"PASS guard refused {cypher!r}: {exc}")
        else:
            print(f"FAIL guard allowed {cypher!r}")
            failures += 1
    try:
        run_guarded(session, TIMEOUT_QUERY, timeout=1)
    except GuardError as exc:
        print(f"PASS guard timed out cartesian count: {exc}")
    else:
        print("FAIL cartesian count completed within 1 s")
        failures += 1
    result = run_guarded(session, ROW_LIMIT_QUERY)
    if len(result["rows"]) == ROW_LIMIT and result["truncated"]:
        print(f"PASS row cap: {len(result['rows'])} rows, truncated")
    else:
        print(f"FAIL row cap: {len(result['rows'])} rows, truncated={result['truncated']}")
        failures += 1
    return failures


def check_pairs(session, pairs) -> int:
    """Every pair's catalogue answer must equal the recorded answer."""
    failures = 0
    for pair in pairs:
        try:
            result = run_catalogue(session, pair["query"], pair["params"])
            actual = extract_answer(result, pair["columns"], pair["rows"], pair.get("unnest"))
            mismatches = compare_results(pair["answer"], actual, path=pair["id"])
        except Exception as exc:
            mismatches = [f"{pair['id']}: {type(exc).__name__}"]
        if mismatches:
            print(f"FAIL {pair['id']}: {mismatches[0]}")
            failures += 1
        else:
            print(f"PASS {pair['id']}")
    return failures


def check_unknown_names(session) -> int:
    """Check Neo4j's three unknown-name diagnostics and one clean query live."""
    prefix = "Neo.ClientNotification.Statement."
    probes = [
        ("MATCH (w:Wellbore) RETURN count(w)", "UnknownLabelWarning"),
        ("MATCH (:Well)-[r:GEOKG_UNKNOWN_RELATIONSHIP]->() RETURN count(r)",
         "UnknownRelationshipTypeWarning"),
        ("MATCH (w:Well) RETURN count(w.geokgUnknownProperty)", "UnknownPropertyKeyWarning"),
        ("MATCH (w:Well) RETURN count(w)", None),
    ]
    failures = 0
    for cypher, kind in probes:
        expected = {prefix + kind} if kind else set()
        result = run_guarded(session, cypher)
        codes = {note["code"] for note in result["warnings"]}
        label = kind or "clean query"
        if codes == expected:
            print(f"PASS unknown-name diagnostics: {label}")
        else:
            print(f"FAIL unknown-name diagnostics: {label}: {sorted(codes)}")
            failures += 1
    return failures


def write_pairs(session, pairs) -> None:
    """Regenerate answers (and model_pass where model Cypher exists) for review."""
    for pair in pairs:
        result = run_catalogue(session, pair["query"], pair["params"])
        pair["answer"] = extract_answer(result, pair["columns"], pair["rows"], pair.get("unnest"))
        if pair["model_cypher"].strip():
            pair["model_pass"] = _score_model(session, pair)


def _score_model(session, pair) -> bool:
    if pair["answer"] is None:
        return False
    try:
        result = run_guarded(session, pair["model_cypher"])
    except GuardError:
        return False
    return score(pair["answer"], result["rows"], pair["ordered"])


def check_model(session, pairs) -> int:
    """Re-score recorded model Cypher; the live result must match model_pass."""
    scored = [pair for pair in pairs if pair["model_cypher"].strip()]
    failures = 0
    passed = 0
    for pair in scored:
        actual = _score_model(session, pair)
        passed += actual
        if actual != pair["model_pass"]:
            print(f"FAIL {pair['id']}: model_pass recorded {pair['model_pass']}, live {actual}")
            failures += 1
    print(f"model {passed}/{len(scored)}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true",
                        help="Regenerate answers (and model_pass) from the live graph")
    args = parser.parse_args()
    if not EVAL_FILE.exists():
        print("FAIL: eval/qa_pairs.json is missing")
        return 1
    data = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
    pairs = data["pairs"]
    required = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
    if any(not os.environ.get(key) for key in required):
        print("FAIL: set NEO4J_URI, NEO4J_USER, and NEO4J_PASSWORD before running")
        return 1

    with GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
        notifications_min_severity="WARNING",
    ) as driver:
        with driver.session(
            database=os.environ.get("NEO4J_DATABASE", "neo4j"),
            default_access_mode=READ_ACCESS,
        ) as session:
            failures = check_guards(session)
            failures += check_unknown_names(session)
            if failures:
                return 1
            if args.write:
                write_pairs(session, pairs)
                EVAL_FILE.write_text(
                    json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8",
                )
                print(f"Wrote {EVAL_FILE.name}; review its diff before accepting it.")
                return 0
            failures += check_pairs(session, pairs)
            if data["model"] is None:
                print("model: not recorded")
            else:
                failures += check_model(session, pairs)
    if failures:
        print(f"{failures} FAILURES")
        return 1
    print(f"{len(pairs)}/{len(pairs)} pairs PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
