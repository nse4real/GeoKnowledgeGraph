"""Offline checks for snapshot comparison and normalization."""

import unittest
from datetime import date

from verify_queries import QUERY_IDS, ROOT, compare_results, normalize, query_snapshot
from neo4j_loader import split_cypher_statements


class VerifyQueriesTests(unittest.TestCase):
    def test_query_ids_match_script(self):
        script = (ROOT / "cypher" / "04_analytical_queries.cypher").read_text(encoding="utf-8")
        self.assertEqual(len(split_cypher_statements(script)), len(QUERY_IDS))
        self.assertEqual(QUERY_IDS, [f"Q{i}" for i in range(1, 19)])

    def test_all_rows_columns_and_counts_are_compared(self):
        baseline = query_snapshot("Q1", ["name", "value"], [
            {"name": "first", "value": 1}, {"name": "second", "value": 2},
        ])
        self.assertEqual(compare_results(baseline, baseline), [])
        for actual in (
            {**baseline, "columns": ["value", "name"]},
            {**baseline, "row_count": 3},
            {**baseline, "rows": baseline["rows"][:1]},
            {**baseline, "rows": list(reversed(baseline["rows"]))},
            {**baseline, "rows": [baseline["rows"][0], {"name": "second", "value": 3}]},
        ):
            with self.subTest(actual=actual):
                self.assertTrue(compare_results(baseline, actual))

    def test_recursive_values_and_float_tolerance(self):
        self.assertEqual(compare_results({"x": [None, {"y": 2.0}]},
                                         {"x": [None, {"y": 2.0000005}]}), [])
        self.assertTrue(compare_results(2.0, 2.000002))
        self.assertTrue(compare_results(1e9, 1e9 + 0.1))
        self.assertTrue(compare_results(True, 1))
        self.assertTrue(compare_results(None, "None"))
        self.assertTrue(compare_results({"x": 1}, {"y": 1}))

    def test_normalization_is_recursive(self):
        class Other:
            def __str__(self):
                return "other"

        actual = normalize({"z": (date(2026, 1, 2), None), "a": {"value": Other()}})
        self.assertEqual(list(actual), ["a", "z"])
        self.assertEqual(actual, {"a": {"value": "other"}, "z": ["2026-01-02", None]})

    def test_q11_pins_endpoints_length_and_hops(self):
        def snapshot(route, hops=4):
            return query_snapshot("Q11", ["route", "hops"], [{"route": route, "hops": hops}])

        baseline = snapshot(["A", "middle", "B"])
        self.assertEqual(compare_results(baseline, snapshot(["A", "different", "B"])), [])
        for actual in (snapshot(["C", "middle", "B"]), snapshot(["A", "middle", "C"]),
                       snapshot(["A", "B"]), snapshot(["A", "middle", "B"], hops=6)):
            self.assertTrue(compare_results(baseline, actual))


if __name__ == "__main__":
    unittest.main()
