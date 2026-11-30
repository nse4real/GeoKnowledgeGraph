"""
geokg_qa.py
===========
GeoKnowledgeGraph — guarded natural-language Q&A over the analytical catalogue.

The query catalogue (cypher/04_analytical_queries.cypher) is the single source
of truth: literal parameter lines such as `WITH '7120/8-1' AS wellName` are
rewritten to `$wellName` so callers can substitute values, while the defaults
reproduce the pinned snapshot exactly.

Read-only is enforced in code because Neo4j Community has no role-based access
control: text-level rejections, an EXPLAIN plan probe, a server-side
transaction timeout, and a READ_ACCESS session all stack on top of each other.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from pathlib import Path

from neo4j_loader import split_cypher_statements
from verify_queries import query_snapshot

ROOT = Path(__file__).resolve().parent.parent
QUERY_FILE = ROOT / "cypher" / "04_analytical_queries.cypher"
SCHEMA_FILE = ROOT / "schema" / "graph_schema.md"
GLOSSARY_FILE = ROOT / "schema" / "glossary.md"

QUERY_IDS = [f"Q{i}" for i in range(1, 21)]
ROW_LIMIT = 200
QUERY_TIMEOUT_S = 10
MAX_CYPHER_CHARS = 5000


class GuardError(Exception):
    """A query or parameter was refused by the read-only guard."""


# ---------------------------------------------------------------------------
# Catalogue loading
# ---------------------------------------------------------------------------

_TITLE_RE = re.compile(r"^//\s*(Q\d+)\s+—\s+(.+?)\s*$", re.MULTILINE)
_LITERAL = r"'(?:[^'\\]|\\.)*'|-?\d+(?:\.\d+)?"
_ASSIGN_RE = re.compile(rf"^\s*({_LITERAL})\s+AS\s+([A-Za-z_]\w*)\s*$")


def _parse_param_line(line: str) -> dict | None:
    """Parse `WITH <literal> AS <name>[, ...]` into {name: default}, else None."""
    if not line.startswith("WITH "):
        return None
    params = {}
    for part in line[len("WITH "):].split(","):
        match = _ASSIGN_RE.match(part)
        if not match:
            return None
        literal, name = match.groups()
        if literal.startswith("'"):
            value = literal[1:-1].replace("\\'", "'").replace("\\\\", "\\")
        elif "." in literal:
            value = float(literal)
        else:
            value = int(literal)
        params[name] = value
    return params or None


def load_catalogue(query_file: Path = QUERY_FILE) -> dict:
    """Return {Qn: {title, cypher, params}} with parameter lines rewritten to $name."""
    text = query_file.read_text(encoding="utf-8")
    titles = dict(_TITLE_RE.findall(text))
    statements = split_cypher_statements(text)
    if len(statements) != len(QUERY_IDS) or set(titles) != set(QUERY_IDS):
        raise ValueError(
            f"catalogue must hold exactly {QUERY_IDS[0]}..{QUERY_IDS[-1]}: "
            f"{len(statements)} statements, {len(titles)} titles"
        )
    catalogue = {}
    for query_id, statement in zip(QUERY_IDS, statements):
        first_line, _, rest = statement.partition("\n")
        params = _parse_param_line(first_line.strip())
        if params:
            rewritten = "WITH " + ", ".join(f"${name} AS {name}" for name in params)
            cypher = rewritten + ("\n" + rest if rest else "")
        else:
            params, cypher = {}, statement
        catalogue[query_id] = {"title": titles[query_id], "cypher": cypher, "params": params}
    return catalogue


def load_schema_text() -> str:
    """Schema doc, query file header notes, and the repository glossary."""
    header_lines = []
    fences = 0
    for line in QUERY_FILE.read_text(encoding="utf-8").splitlines():
        header_lines.append(line)
        if line.startswith("// ===="):
            fences += 1
            if fences == 2:
                break
    schema = SCHEMA_FILE.read_text(encoding="utf-8").rstrip()
    glossary = GLOSSARY_FILE.read_text(encoding="utf-8").strip()
    return schema + "\n\n" + "\n".join(header_lines).strip() + "\n\n" + glossary + "\n"


# ---------------------------------------------------------------------------
# Guarded execution
# ---------------------------------------------------------------------------

_APOC_RE = re.compile(r"(?i)\bapoc\.")
UNKNOWN_NAME_CODES = frozenset(
    "Neo.ClientNotification.Statement." + name
    for name in ("UnknownLabelWarning", "UnknownRelationshipTypeWarning", "UnknownPropertyKeyWarning")
)


def _unknown_name_warnings(summary) -> list[dict]:
    """Surface native diagnostics; positions refer to the EXPLAIN query text."""
    return [
        {"code": note.code, "description": note.description,
         "position": ({"line": note.position.line, "column": note.position.column,
                       "offset": note.position.offset} if note.position else None)}
        for note in summary.summary_notifications
        if note.code in UNKNOWN_NAME_CODES
    ]


def describe_error(exc: BaseException) -> str:
    """Report an error by exception type and Neo4j code only, never its message."""
    code = getattr(exc, "code", None)
    suffix = f" ({code})" if code else ""
    return f"query failed: {type(exc).__name__}{suffix}"


def _find_banned_operator(plan) -> str | None:
    """Walk a plan dict (operatorType/children) for procedure calls or LOAD CSV."""
    if not isinstance(plan, Mapping):
        return None
    operator = str(plan.get("operatorType", ""))
    if "ProcedureCall" in operator or "LoadCSV" in operator:
        return operator
    for child in plan.get("children") or []:
        found = _find_banned_operator(child)
        if found:
            return found
    return None


def _check_summary(summary) -> None:
    query_type = getattr(summary.query_type, "value", summary.query_type)
    if query_type != "r":
        raise GuardError("only read queries are allowed")
    banned = _find_banned_operator(summary.plan or {})
    if banned:
        if "ProcedureCall" in banned:
            raise GuardError("procedure calls are not allowed; use get_schema or list_queries")
        raise GuardError("LOAD CSV is not allowed")


def _rollback_quietly(tx) -> None:
    try:
        tx.rollback()
    except Exception:
        pass


def run_guarded(session, cypher: str, params: dict | None = None,
                timeout: float = QUERY_TIMEOUT_S) -> dict:
    """Run a guarded read, returning rows and Neo4j's unknown-name diagnostics."""
    if not isinstance(cypher, str) or not cypher.strip():
        raise GuardError("empty query")
    if len(cypher) > MAX_CYPHER_CHARS:
        raise GuardError(f"query text is over {MAX_CYPHER_CHARS} characters")
    first_word = cypher.lstrip().split(None, 1)[0].upper()
    if first_word in ("EXPLAIN", "PROFILE"):
        raise GuardError("EXPLAIN and PROFILE are not allowed; the guard runs EXPLAIN itself")
    if _APOC_RE.search(cypher):
        raise GuardError("apoc.* is not allowed; use get_schema or list_queries")

    params = dict(params or {})
    tx = None
    try:
        tx = session.begin_transaction(timeout=timeout)
        summary = tx.run("EXPLAIN " + cypher, params).consume()
        _check_summary(summary)
        warnings = _unknown_name_warnings(summary)
        result = tx.run(cypher, params)
        records = []
        truncated = False
        for record in result:
            if len(records) == ROW_LIMIT:
                truncated = True
                # shortcut: commit drains the remaining rows; the server-side timeout caps a huge result, add LIMIT in Cypher to avoid it
                break
            records.append(dict(record))
        snapshot = query_snapshot(None, result.keys(), records)
        tx.commit()
    except GuardError:
        if tx is not None:
            _rollback_quietly(tx)
        raise
    except Exception as exc:
        if tx is not None:
            _rollback_quietly(tx)
        raise GuardError(describe_error(exc)) from exc
    return {
        "cypher": cypher,
        "params": params,
        "columns": snapshot["columns"],
        "rows": snapshot["rows"],
        "truncated": truncated,
        "warnings": warnings,
    }


def run_catalogue(session, query_id: str, params: dict | None = None,
                  timeout: float = QUERY_TIMEOUT_S, catalogue: dict | None = None) -> dict:
    """Run one catalogue query with defaults merged over validated caller params."""
    catalogue = load_catalogue() if catalogue is None else catalogue
    if query_id not in catalogue:
        raise GuardError(f"unknown query id: {query_id!r}")
    entry = catalogue[query_id]
    merged = dict(entry["params"])
    for name, value in (params or {}).items():
        if name not in entry["params"]:
            raise GuardError(f"unknown param {name!r} for {query_id}")
        default = entry["params"][name]
        expected = str if isinstance(default, str) else (int, float)
        if isinstance(value, bool) or not isinstance(value, expected):
            raise GuardError(f"param {name!r} must be of type {type(default).__name__}")
        merged[name] = value
    return run_guarded(session, entry["cypher"], merged, timeout=timeout)


# ---------------------------------------------------------------------------
# Answer extraction and model scoring
# ---------------------------------------------------------------------------

def _dig(value, path: str):
    """Follow a dotted path; integer parts index lists, other parts map keys."""
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, (list, tuple)) else value[part]
    return value


def extract_answer(snapshot: Mapping, columns: list, rows, unnest: str | None = None) -> list:
    """Pick the chosen columns of the chosen rows ("all" or indices) of a result.

    A column may be a dotted path into nested values, e.g. `top5.0.formation`.
    If unnest is set, project columns from its list of maps in one selected row.
    """
    selected = snapshot["rows"] if rows == "all" else [snapshot["rows"][i] for i in rows]
    if unnest is not None:
        if len(selected) != 1:
            raise ValueError("unnest requires exactly one selected row")
        selected = _dig(selected[0], unnest)
    return [[_dig(row, column) for column in columns] for row in selected]


def _value_equal(left, right) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(left, right, rel_tol=1e-3, abs_tol=0.01)
    if isinstance(left, str) and isinstance(right, str):
        return left == right
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(
            _value_equal(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(
            _value_equal(left[key], right[key]) for key in left
        )
    return False


def _row_match(expected_values: list, result_values: list) -> bool:
    """Every expected value appears in the result row (multiset containment)."""
    remaining = list(result_values)
    for value in expected_values:
        for i, other in enumerate(remaining):
            if _value_equal(value, other):
                del remaining[i]
                break
        else:
            return False
    return True


def score(expected_rows: list, result_rows: list, ordered: bool) -> bool:
    """True when a model result returns exactly the expected rows (extra columns allowed)."""
    if len(result_rows) != len(expected_rows):
        return False
    result_values = [
        list(row.values()) if isinstance(row, Mapping) else list(row)
        for row in result_rows
    ]
    expected_values = [
        list(row.values()) if isinstance(row, Mapping) else list(row)
        for row in expected_rows
    ]
    if ordered:
        return all(
            _row_match(expected, result)
            for expected, result in zip(expected_values, result_values)
        )
    remaining = list(result_values)
    for expected in expected_values:
        for i, candidate in enumerate(remaining):
            if _row_match(expected, candidate):
                del remaining[i]
                break
        else:
            return False
    return True
