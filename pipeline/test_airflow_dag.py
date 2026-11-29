"""Parse the real DAG without Variable lookups, secrets, or a metadata DB."""

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


HAS_AIRFLOW = importlib.util.find_spec("airflow") is not None
REQUIRE_AIRFLOW = os.environ.get("REQUIRE_AIRFLOW") == "1"


class AirflowDagTests(unittest.TestCase):
    @unittest.skipUnless(HAS_AIRFLOW or REQUIRE_AIRFLOW, "Airflow is optional locally")
    def test_dag_parses_without_variables_or_database(self):
        self.assertTrue(HAS_AIRFLOW, "REQUIRE_AIRFLOW=1 but Airflow is not installed")
        with tempfile.TemporaryDirectory() as home:
            with patch.dict(os.environ, {
                "AIRFLOW_HOME": home,
                "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
            }):
                from airflow.models import DagBag, Variable

                with patch.object(Variable, "get", side_effect=AssertionError("Variable read during parse")), \
                     patch("airflow.settings.Session", side_effect=AssertionError("Metadata DB read during parse")):
                    bag = DagBag(
                        dag_folder=str(Path(__file__).with_name("airflow_dag.py")),
                        include_examples=False,
                        safe_mode=False,
                    )
                self.assertEqual(bag.import_errors, {})
                self.assertEqual(set(bag.dags), {"geo_knowledge_graph_ingest"})
                dag = bag.dags["geo_knowledge_graph_ingest"]
                self.assertEqual(set(dag.task_ids), {
                    "validate_sources", "apply_constraints", "load_data_sources", "load_basins",
                    "load_licence_blocks", "load_operators", "load_formations", "load_surveys",
                    "load_wells", "load_relationships", "load_well_relationships",
                    "load_survey_relationships", "load_licence_relationships",
                    "load_discoveries_and_fields",
                    "validate_graph", "notify_completion",
                })
                self.assertEqual(len(dag.topological_sort()), 16)
                self.assertEqual(dag.get_task("load_licence_relationships").upstream_task_ids,
                                 {"load_licence_blocks", "load_operators"})
                self.assertIn("load_licence_relationships",
                              dag.get_task("validate_graph").upstream_task_ids)
                self.assertEqual(dag.get_task("load_discoveries_and_fields").upstream_task_ids,
                                 {"load_wells", "load_operators"})
                self.assertIn("load_discoveries_and_fields",
                              dag.get_task("validate_graph").upstream_task_ids)
                required = dag.get_task("validate_sources").python_callable.__globals__["REQUIRED_CSV_FILES"]
                self.assertTrue({"discoveries.csv", "fields.csv"}.issubset(required))
                self.assertEqual(dag.get_task("notify_completion").upstream_task_ids, {"validate_graph"})


if __name__ == "__main__":
    unittest.main()
