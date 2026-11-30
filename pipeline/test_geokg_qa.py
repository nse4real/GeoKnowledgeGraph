"""Offline unit tests for geokg_qa, the eval set, and the MCP server wiring."""

from __future__ import annotations

import asyncio
import json
import os
import re
import unittest

import geokg_qa
import mcp_server
from geokg_qa import GuardError, extract_answer, load_catalogue, run_catalogue, run_guarded, score
from mcp.server.mcpserver.exceptions import ToolError
from neo4j_loader import split_cypher_statements
from neo4j._work.summary import SummaryNotification, SummaryInputPosition
from verify_queries import compare_results

ROOT = geokg_qa.ROOT
PARAMETRISED = {
    "Q4": {"wellName": "7120/8-1"},
    "Q7": {"wellName": "7120/8-1", "radiusKm": 25.0},
    "Q8": {"area": "NCS-BARENTS-SEA"},
    "Q11": {"fromCompany": "Lundin Norway AS", "toCompany": "Norsk Hydro Produksjon AS"},
    "Q15": {"licenceName": "PL 001"},
    "Q19": {"wellName": "31/2-1"},
}


class FakeSummary:
    def __init__(self, query_type="r", plan=None, notifications=()):
        self.query_type = query_type
        self.plan = plan if plan is not None else {"operatorType": "ProduceResults", "children": []}
        self.summary_notifications = list(notifications)


class FakeResult:
    def __init__(self, records, summary=None):
        self._records = records
        self._summary = summary or FakeSummary()

    def __iter__(self):
        return iter(self._records)

    def keys(self):
        return list(self._records[0].keys()) if self._records else []

    def consume(self):
        return self._summary


class FakeTx:
    def __init__(self, result):
        self._result = result
        self.runs = []

    def run(self, cypher, params=None):
        self.runs.append((cypher, params))
        return self._result

    def commit(self):
        pass

    def rollback(self):
        pass


class FakeSession:
    def __init__(self, records=(), summary=None):
        self._result = FakeResult(list(records), summary)
        self.timeouts = []
        self.tx = None

    def begin_transaction(self, timeout=None):
        self.timeouts.append(timeout)
        self.tx = FakeTx(self._result)
        return self.tx


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = load_catalogue()
        cls.statements = split_cypher_statements(
            (ROOT / "cypher" / "04_analytical_queries.cypher").read_text(encoding="utf-8")
        )

    def test_twenty_entries_with_titles(self):
        self.assertEqual(list(self.catalogue), [f"Q{i}" for i in range(1, 21)])
        for entry in self.catalogue.values():
            self.assertTrue(entry["title"])

    def test_parametised_queries_have_expected_defaults(self):
        for query_id, expected in PARAMETRISED.items():
            self.assertEqual(self.catalogue[query_id]["params"], expected, query_id)
        for query_id, entry in self.catalogue.items():
            if query_id not in PARAMETRISED:
                self.assertEqual(entry["params"], {}, query_id)

    def test_rewritten_first_line_uses_dollar_params(self):
        for query_id, params in PARAMETRISED.items():
            first_line = self.catalogue[query_id]["cypher"].split("\n", 1)[0]
            expected = "WITH " + ", ".join(f"${name} AS {name}" for name in params)
            self.assertEqual(first_line, expected, query_id)

    def test_non_parametised_queries_are_byte_identical(self):
        for query_id, statement in zip(geokg_qa.QUERY_IDS, self.statements):
            if query_id not in PARAMETRISED:
                self.assertEqual(self.catalogue[query_id]["cypher"], statement, query_id)

    def test_parametised_queries_keep_the_rest_of_the_statement(self):
        for query_id in PARAMETRISED:
            statement = self.statements[geokg_qa.QUERY_IDS.index(query_id)]
            rest = statement.partition("\n")[2]
            self.assertTrue(self.catalogue[query_id]["cypher"].endswith(rest), query_id)

    def test_spatial_queries_use_only_derived_coordinates(self):
        for query_id in ("Q7", "Q8"):
            cypher = self.catalogue[query_id]["cypher"]
            self.assertIn(".latitudeWgs84", cypher)
            self.assertIn(".longitudeWgs84", cypher)
            self.assertNotRegex(cypher, r"\.(latitude|longitude)\b")

    def test_glossary_is_appended_and_references_existing_queries(self):
        glossary = geokg_qa.GLOSSARY_FILE.read_text(encoding="utf-8").strip()
        self.assertTrue(geokg_qa.load_schema_text().endswith(glossary + "\n"))
        references = re.findall(r"\[(Q\d+)\]\(([^)]+)\)", glossary)
        self.assertTrue(references)
        for query_id, link in references:
            self.assertIn(query_id, self.catalogue)
            self.assertTrue((geokg_qa.GLOSSARY_FILE.parent / link).is_file())

    def test_glossary_q14_checks_match_exactly(self):
        glossary = geokg_qa.GLOSSARY_FILE.read_text(encoding="utf-8")
        checks = re.findall(r"^\d+\. `([^`]+)`$", glossary, re.MULTILINE)
        expected = re.findall(r"check: '([^']+)'", self.catalogue["Q14"]["cypher"])
        self.assertEqual(len(expected), 8)
        self.assertEqual(checks, expected)

    def test_glossary_graph_names_exist_in_schema(self):
        glossary = geokg_qa.GLOSSARY_FILE.read_text(encoding="utf-8")
        schema = geokg_qa.SCHEMA_FILE.read_text(encoding="utf-8")
        labels = set(re.findall(r"\(([A-Z]\w*)\)", glossary))
        relationships = set(re.findall(r"\[:([A-Z_]+)\]", glossary))
        self.assertTrue(labels)
        self.assertTrue(relationships)
        for name in labels | relationships:
            self.assertRegex(schema, rf"\b{re.escape(name)}\b", name)


class EvalPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "eval" / "qa_pairs.json").read_text(encoding="utf-8"))
        cls.snapshot = json.loads(
            (ROOT / "cypher" / "expected_results.json").read_text(encoding="utf-8")
        )

    def test_count_and_unique_ids(self):
        pairs = self.data["pairs"]
        self.assertGreaterEqual(len(pairs), 50)
        ids = [pair["id"] for pair in pairs]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_query_except_q11_is_covered(self):
        covered = {pair["query"] for pair in self.data["pairs"]}
        self.assertNotIn("Q11", covered)
        self.assertEqual(covered, set(geokg_qa.QUERY_IDS) - {"Q11"})

    def test_about_ten_non_default_param_pairs(self):
        non_default = [pair for pair in self.data["pairs"] if pair["params"]]
        self.assertGreaterEqual(len(non_default), 8)
        self.assertLessEqual(len(non_default), 12)

    def test_default_param_answers_match_the_pinned_snapshot(self):
        for pair in self.data["pairs"]:
            if pair["params"]:
                continue
            self.assertIsNotNone(pair["answer"], pair["id"])
            actual = extract_answer(
                self.snapshot[pair["query"]], pair["columns"], pair["rows"], pair.get("unnest")
            )
            self.assertEqual(pair["answer"], actual, pair["id"])

    def test_pair_structure(self):
        for pair in self.data["pairs"]:
            self.assertEqual(
                set(pair) - {"unnest"},
                {"id", "question", "query", "params", "columns", "rows",
                 "ordered", "answer", "model_cypher", "model_pass"},
                pair["id"],
            )
            self.assertIsInstance(pair["question"], str)
            self.assertIsInstance(pair["ordered"], bool)


class GuardTextTests(unittest.TestCase):
    def assert_refused(self, cypher):
        with self.assertRaises(GuardError):
            run_guarded(FakeSession(), cypher)

    def test_empty_query(self):
        self.assert_refused("")
        self.assert_refused("   \n  ")

    def test_overlong_query(self):
        self.assert_refused("MATCH (n) RETURN n // " + "x" * 5000)

    def test_explain_and_profile(self):
        self.assert_refused("EXPLAIN MATCH (n) RETURN n")
        self.assert_refused("  profile MATCH (n) RETURN n")

    def test_apoc_references(self):
        self.assert_refused("CALL apoc.load.json('http://example.com')")
        self.assert_refused("RETURN apoc.cypher.runFirstColumn('LOAD CSV ...')")


class GuardPlanTests(unittest.TestCase):
    def run_with_summary(self, summary, records=({"n": 1},)):
        session = FakeSession(records, summary)
        return run_guarded(session, "MATCH (n) RETURN n"), session

    def test_non_read_query_types_rejected(self):
        for query_type in ("rw", "w", "s"):
            with self.assertRaises(GuardError, msg=query_type):
                self.run_with_summary(FakeSummary(query_type=query_type))

    def test_nested_procedure_call_rejected(self):
        plan = {
            "operatorType": "ProduceResults",
            "children": [
                {"operatorType": "Projection", "children": [
                    {"operatorType": "ProcedureCall(dbms.components)", "children": []}
                ]}
            ],
        }
        with self.assertRaises(GuardError) as ctx:
            self.run_with_summary(FakeSummary(plan=plan))
        self.assertIn("procedure calls are not allowed", str(ctx.exception))

    def test_nested_load_csv_rejected(self):
        plan = {
            "operatorType": "ProduceResults",
            "children": [{"operatorType": "LoadCSV", "children": []}],
        }
        with self.assertRaises(GuardError) as ctx:
            self.run_with_summary(FakeSummary(plan=plan))
        self.assertIn("LOAD CSV", str(ctx.exception))

    def test_row_limit_and_truncation(self):
        records = [{"w.name": f"well-{i}"} for i in range(geokg_qa.ROW_LIMIT + 50)]
        result, _ = self.run_with_summary(FakeSummary(), records)
        self.assertEqual(len(result["rows"]), geokg_qa.ROW_LIMIT)
        self.assertTrue(result["truncated"])
        exact = [{"w.name": f"well-{i}"} for i in range(geokg_qa.ROW_LIMIT)]
        result, _ = self.run_with_summary(FakeSummary(), exact)
        self.assertEqual(len(result["rows"]), geokg_qa.ROW_LIMIT)
        self.assertFalse(result["truncated"])

    def test_timeout_is_passed_to_the_transaction(self):
        _, session = self.run_with_summary(FakeSummary())
        self.assertEqual(session.timeouts, [geokg_qa.QUERY_TIMEOUT_S])

    def test_explain_probe_runs_first_with_same_params(self):
        session = FakeSession([{"n": 1}])
        run_guarded(session, "MATCH (n) RETURN n", {"x": 1})
        explain_run, query_run = session.tx.runs
        self.assertTrue(explain_run[0].startswith("EXPLAIN "))
        self.assertEqual(explain_run[1], {"x": 1})
        self.assertEqual(query_run[1], {"x": 1})

    def test_unknown_names_are_returned_and_queries_still_run(self):
        for code in geokg_qa.UNKNOWN_NAME_CODES:
            with self.subTest(code=code):
                note = SummaryNotification(code=code, description="Native description",
                                           position=SummaryInputPosition(1, 20, 19))
                result, session = self.run_with_summary(FakeSummary(notifications=[note]))
                self.assertEqual(result["warnings"], [{
                    "code": code, "description": "Native description",
                    "position": {"line": 1, "column": 20, "offset": 19},
                }])
                self.assertEqual(result["rows"], [{"n": 1}])
                self.assertEqual(len(session.tx.runs), 2)

    def test_clean_query_and_unrelated_notifications_have_no_warnings(self):
        for notes in ([], [SummaryNotification(code="Neo.ClientNotification.Statement.CartesianProduct")]):
            result, _ = self.run_with_summary(FakeSummary(notifications=notes))
            self.assertEqual(result["warnings"], [])

    def test_missing_warning_position_is_null(self):
        note = SummaryNotification(code=next(iter(geokg_qa.UNKNOWN_NAME_CODES)))
        result, _ = self.run_with_summary(FakeSummary(notifications=[note]))
        self.assertIsNone(result["warnings"][0]["position"])

    def test_warnings_do_not_bypass_guard_refusals(self):
        note = SummaryNotification(code=next(iter(geokg_qa.UNKNOWN_NAME_CODES)))
        for summary in (FakeSummary(query_type="w", notifications=[note]),
                        FakeSummary(plan={"operatorType": "ProcedureCall"}, notifications=[note]),
                        FakeSummary(plan={"operatorType": "LoadCSV"}, notifications=[note])):
            with self.assertRaises(GuardError):
                self.run_with_summary(summary)


class RunCatalogueTests(unittest.TestCase):
    def test_unknown_query_id(self):
        with self.assertRaises(GuardError):
            run_catalogue(FakeSession(), "Q99")

    def test_unknown_param_name(self):
        with self.assertRaises(GuardError):
            run_catalogue(FakeSession(), "Q4", {"nope": 1})

    def test_param_type_must_match_default(self):
        with self.assertRaises(GuardError):
            run_catalogue(FakeSession(), "Q4", {"wellName": 5})
        with self.assertRaises(GuardError):
            run_catalogue(FakeSession(), "Q7", {"radiusKm": "far"})
        with self.assertRaises(GuardError):
            run_catalogue(FakeSession(), "Q7", {"radiusKm": True})

    def test_params_merge_over_defaults(self):
        session = FakeSession([{"offsetWell": "x"}])
        result = run_catalogue(session, "Q7", {"radiusKm": 10})
        self.assertEqual(result["params"], {"wellName": "7120/8-1", "radiusKm": 10})
        self.assertTrue(result["cypher"].startswith("WITH $wellName AS wellName"))


class ExtractAnswerTests(unittest.TestCase):
    def test_unnest_selected_row_then_project_dotted_columns(self):
        snapshot = {"rows": [
            {"top5": [{"formation": {"name": "ignored"}}]},
            {"top5": [
                {"formation": {"name": "first"}, "wells": 43},
                {"formation": {"name": "second"}, "wells": 16},
            ]},
        ]}
        self.assertEqual(
            extract_answer(snapshot, ["formation.name"], [1], unnest="top5"),
            [["first"], ["second"]],
        )

    def test_unnest_requires_one_selected_row(self):
        for rows in ([], "all"):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                extract_answer({"rows": [{"items": []}, {"items": []}]},
                               ["name"], rows, unnest="items")

    def test_dotted_path_indexes_lists_and_maps(self):
        snapshot = {"rows": [{"area": "Barents Sea", "top5": [
            {"formation": "STØ FM", "wells": 43},
            {"formation": "KOBBE FM", "wells": 16},
        ]}]}
        actual = extract_answer(snapshot, ["top5.0.formation", "top5.1.wells"], [0])
        self.assertEqual(actual, [["STØ FM", 16]])

    def test_plain_column_still_works(self):
        snapshot = {"rows": [{"area": "Barents Sea"}]}
        self.assertEqual(extract_answer(snapshot, ["area"], [0]), [["Barents Sea"]])


class ScoreTests(unittest.TestCase):
    def test_pass_with_extra_columns_and_int_float_mix(self):
        expected = [["North Sea", 86]]
        result = [{"area": "North Sea", "decade": 1990, "discoveries": 86.0}]
        self.assertTrue(score(expected, result, ordered=False))

    def test_wrong_row_count(self):
        self.assertFalse(score([["a"], ["b"]], [{"v": "a"}], ordered=False))

    def test_wrong_value(self):
        self.assertFalse(score([["a", 1]], [{"v": "a", "w": 2}], ordered=False))

    def test_float_tolerance(self):
        self.assertTrue(score([[7.5]], [{"d": 7.500001}], ordered=False))
        self.assertFalse(score([[7.5]], [{"d": 7.6}], ordered=False))

    def test_ordered_vs_unordered(self):
        expected = [["a", 1], ["b", 2]]
        result = [{"v": "b", "w": 2}, {"v": "a", "w": 1}]
        self.assertTrue(score(expected, result, ordered=False))
        self.assertFalse(score(expected, result, ordered=True))

    def test_duplicate_rows_need_duplicate_matches(self):
        self.assertFalse(score([["x"], ["x"]], [{"v": "x"}, {"v": "y"}], ordered=False))
        self.assertTrue(score([["x"], ["x"]], [{"v": "x"}, {"v": "x"}], ordered=False))


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = {key: os.environ.get(key) for key in
                           ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")}
        os.environ["NEO4J_URI"] = "bolt://localhost:7687"
        os.environ["NEO4J_USER"] = "neo4j"
        os.environ["NEO4J_PASSWORD"] = "dummy-offline-test"

    def tearDown(self):
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if mcp_server._driver is not None:
            mcp_server._driver.close()
            mcp_server._driver = None

    def test_four_tools_registered(self):
        names = {tool.name for tool in mcp_server.server._tool_manager.list_tools()}
        self.assertEqual(names, {"get_schema", "list_queries", "run_query", "run_cypher"})

    def test_get_schema_returns_schema_and_header_notes(self):
        text = mcp_server.get_schema()
        self.assertIn("Basin", text)
        self.assertIn("discovery", text)

    def test_list_queries_returns_twenty_entries(self):
        queries = mcp_server.list_queries()
        self.assertEqual(len(queries), 20)
        self.assertEqual(queries[0]["id"], "Q1")
        self.assertEqual(queries[3]["params"], {"wellName": "7120/8-1"})

    def test_rejected_query_reason_reaches_the_caller(self):
        with self.assertRaises(ToolError) as ctx:
            asyncio.run(mcp_server.server.call_tool(
                "run_cypher",
                {"cypher": "CALL apoc.load.json('http://example.com') RETURN 1",
                 "params": None},
            ))
        self.assertIn("apoc", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
