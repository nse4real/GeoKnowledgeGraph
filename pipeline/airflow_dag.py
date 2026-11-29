"""
airflow_dag.py
==============
GeoKnowledgeGraph — Apache Airflow DAG for end-to-end CSV to Neo4j ingestion.

DAG overview:
  1. validate_sources    — Confirm all source CSVs exist and are non-empty.
  2. apply_constraints   — Run 01_create_constraints.cypher (idempotent).
  3. load_basins         — MERGE Basin nodes from basins.csv.
  4. load_operators      — MERGE Operator nodes from operators.csv.
  5. load_wells          — MERGE Well nodes from wells.csv.
                           (Depends on basins + operators to ensure FK targets exist)
  6. load_formations     — MERGE Formation nodes from formations.csv.
  7. load_surveys        — MERGE Survey nodes from surveys.csv.
  8. load_relationships  — Run 03_load_relationships.cypher.
                           (Depends on all node loaders)
  9. validate_graph      — Run a set of count assertions; fail if counts are
                           below expected thresholds.
 10. notify_completion   — Log a structured completion summary (extend with
                           Slack / email operator in production).

Task dependency graph:
  validate_sources
       |
  apply_constraints
       |
  +----+----------+----------+----------+
  |              |           |          |
load_basins  load_ops  load_formations  load_surveys
  |              |
  +----+----+----+
           |
       load_wells
           |
  +--------+--------+--------+--------+
                             |
                    load_relationships
                             |
                     validate_graph
                             |
                   notify_completion

JD mapping:
  - Apache Airflow orchestration (essential criteria — named technology)
  - End-to-end, metadata-driven pipeline design (key responsibility)
  - Modular, extensible framework — each task is a discrete, reusable unit
  - Resilience: retry logic, upstream failure propagation, validation gate
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.decorators import task
from airflow.exceptions import AirflowFailException
from airflow.models import Variable

# ---------------------------------------------------------------------------
# DAG-level configuration
# ---------------------------------------------------------------------------
# All configurable values are read from Airflow Variables so they can be
# changed at runtime without touching this file.  Defaults are provided for
# local development.

DAG_ID = "geo_knowledge_graph_ingest"

# Base directory containing the project.  In production this would be a
# mounted volume path or an S3 prefix (if using S3Hook).
PROJECT_ROOT = Path(Variable.get("GEO_KG_PROJECT_ROOT", default_var="/opt/airflow/geo_kg"))
DATA_DIR = PROJECT_ROOT / "data"
CYPHER_DIR = PROJECT_ROOT / "cypher"

# Neo4j connection — read from Airflow Variables (backed by Airflow Secrets
# in production; here defaulting to Docker Compose service name).
NEO4J_URI = Variable.get("NEO4J_URI",      default_var="bolt://neo4j:7687")
NEO4J_USER = Variable.get("NEO4J_USER",    default_var="neo4j")
NEO4J_PASS = Variable.get("NEO4J_PASSWORD", default_var="geo_kg_password")
NEO4J_DB = Variable.get("NEO4J_DATABASE",  default_var="neo4j")

# Minimum node counts for the validation gate.
# Fail the DAG run if the graph is below these thresholds after loading.
VALIDATION_THRESHOLDS: dict[str, int] = {
    "Basin":        5,
    "Operator":     8,
    "Well":        15,
    "Formation":   10,
    "Survey":       6,
    "LicenceBlock": 6,
}

# CSV files expected in DATA_DIR.
REQUIRED_CSV_FILES: list[str] = [
    "basins.csv",
    "operators.csv",
    "wells.csv",
    "formations.csv",
    "surveys.csv",
]

# Cypher scripts that must exist.
REQUIRED_CYPHER_FILES: list[str] = [
    "01_create_constraints.cypher",
    "03_load_relationships.cypher",
]

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default task arguments
# ---------------------------------------------------------------------------
default_args = {
    "owner": "geo-kg-team",
    "depends_on_past": False,
    "email_on_failure": False,      # Set True in production; configure SMTP
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=10),
}

# ---------------------------------------------------------------------------
# DAG definition
# ---------------------------------------------------------------------------

with DAG(
    dag_id=DAG_ID,
    description=(
        "End-to-end ingestion pipeline: validates source CSVs, applies Neo4j "
        "constraints, loads geoscience entity nodes, applies relationships, "
        "and validates the resulting graph."
    ),
    default_args=default_args,
    start_date=datetime(2024, 1, 1),
    schedule_interval="@daily",     # Run daily; adjust to @weekly for static data
    catchup=False,                  # Don't backfill historical runs
    max_active_runs=1,              # Prevent concurrent ingest races
    tags=["geo-kg", "neo4j", "geoscience", "etl"],
    doc_md=__doc__,
) as dag:

    # -----------------------------------------------------------------------
    # Helper: get a configured Neo4jLoader inside a task
    # -----------------------------------------------------------------------
    # Defined as a module-level function (not a method) so it can be called
    # from any @task function without capturing `self`.

    def _get_loader():
        """
        Construct and return a connected Neo4jLoader.
        Imports here (not at module level) to keep Airflow's DAG parse time
        fast — the neo4j driver is only imported when a task actually runs.
        """
        # neo4j_loader is expected to be importable from the same directory.
        # In a packaged deployment, add the project root to PYTHONPATH.
        import sys
        sys.path.insert(0, str(PROJECT_ROOT))
        from neo4j_loader import Neo4jLoader  # noqa: PLC0415

        os.environ["NEO4J_URI"]      = NEO4J_URI
        os.environ["NEO4J_USER"]     = NEO4J_USER
        os.environ["NEO4J_PASSWORD"] = NEO4J_PASS
        os.environ["NEO4J_DATABASE"] = NEO4J_DB

        loader = Neo4jLoader.from_env()
        loader.verify_connectivity(retries=5, delay_s=3.0)
        return loader

    # -----------------------------------------------------------------------
    # Task 1 — Validate source files
    # -----------------------------------------------------------------------

    @task(task_id="validate_sources")
    def validate_sources() -> dict[str, int]:
        """
        Check that all required CSV and Cypher files exist and are non-empty.
        Returns a dict of {filename: row_count} for logging.

        Raises AirflowFailException immediately if any file is missing or
        empty — downstream tasks will not run.
        """
        import csv as csv_module

        issues: list[str] = []
        file_stats: dict[str, int] = {}

        for filename in REQUIRED_CSV_FILES:
            path = DATA_DIR / filename
            if not path.exists():
                issues.append(f"MISSING: {path}")
                continue
            if path.stat().st_size == 0:
                issues.append(f"EMPTY: {path}")
                continue
            # Count data rows (excluding header)
            with path.open(encoding="utf-8") as fh:
                row_count = sum(1 for _ in csv_module.DictReader(fh))
            if row_count == 0:
                issues.append(f"NO DATA ROWS: {path}")
            else:
                file_stats[filename] = row_count
                logger.info("Source file OK | %s | rows=%d", filename, row_count)

        for filename in REQUIRED_CYPHER_FILES:
            path = CYPHER_DIR / filename
            if not path.exists():
                issues.append(f"MISSING CYPHER: {path}")

        if issues:
            raise AirflowFailException(
                f"Source validation failed with {len(issues)} issue(s):\n"
                + "\n".join(f"  - {i}" for i in issues)
            )

        logger.info("All source files validated. Row counts: %s", file_stats)
        return file_stats

    # -----------------------------------------------------------------------
    # Task 2 — Apply constraints and indexes
    # -----------------------------------------------------------------------

    @task(task_id="apply_constraints")
    def apply_constraints() -> None:
        """
        Execute 01_create_constraints.cypher against Neo4j.
        Idempotent: IF NOT EXISTS clauses mean re-running has no side effects.
        """
        loader = _get_loader()
        try:
            loader.run_cypher_file(CYPHER_DIR / "01_create_constraints.cypher")
            logger.info("Constraints and indexes applied.")
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 3 — Load Basin nodes
    # -----------------------------------------------------------------------

    @task(task_id="load_basins")
    def load_basins() -> int:
        """
        MERGE Basin nodes from basins.csv.
        Returns the number of rows processed.
        """
        loader = _get_loader()
        try:
            count = loader.load_basins(DATA_DIR / "basins.csv")
            logger.info("Basins loaded: %d", count)
            return count
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 4 — Load Operator nodes
    # -----------------------------------------------------------------------

    @task(task_id="load_operators")
    def load_operators() -> int:
        """MERGE Operator nodes from operators.csv."""
        loader = _get_loader()
        try:
            count = loader.load_operators(DATA_DIR / "operators.csv")
            logger.info("Operators loaded: %d", count)
            return count
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 5 — Load Formation nodes
    # -----------------------------------------------------------------------

    @task(task_id="load_formations")
    def load_formations() -> int:
        """MERGE Formation nodes from formations.csv."""
        loader = _get_loader()
        try:
            count = loader.load_formations(DATA_DIR / "formations.csv")
            logger.info("Formations loaded: %d", count)
            return count
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 6 — Load Survey nodes
    # -----------------------------------------------------------------------

    @task(task_id="load_surveys")
    def load_surveys() -> int:
        """MERGE Survey nodes from surveys.csv."""
        loader = _get_loader()
        try:
            count = loader.load_surveys(DATA_DIR / "surveys.csv")
            logger.info("Surveys loaded: %d", count)
            return count
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 7 — Load Well nodes
    # -----------------------------------------------------------------------
    # Wells reference Basin and Operator IDs, so this task depends on both
    # load_basins and load_operators completing first to ensure FK targets
    # exist before relationship creation.

    @task(task_id="load_wells")
    def load_wells() -> int:
        """
        MERGE Well nodes from wells.csv.
        Must run after load_basins and load_operators.
        """
        loader = _get_loader()
        try:
            count = loader.load_wells(DATA_DIR / "wells.csv")
            logger.info("Wells loaded: %d", count)
            return count
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 8 — Load relationships
    # -----------------------------------------------------------------------
    # Must execute after ALL node loaders — MATCH statements in the
    # relationship script require both endpoint nodes to exist.

    @task(task_id="load_relationships")
    def load_relationships() -> None:
        """
        Execute 03_load_relationships.cypher.
        All MATCH + MERGE statements; idempotent on re-run.
        """
        loader = _get_loader()
        try:
            loader.run_cypher_file(CYPHER_DIR / "03_load_relationships.cypher")
            logger.info("Relationships loaded.")
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 9 — Validate graph
    # -----------------------------------------------------------------------

    @task(task_id="validate_graph")
    def validate_graph() -> dict[str, int]:
        """
        Count nodes per label and assert against VALIDATION_THRESHOLDS.
        Fails the DAG run if any count is below threshold, providing an
        early warning before downstream consumers query the graph.
        """
        loader = _get_loader()
        try:
            counts = loader.get_node_counts()
        finally:
            loader.close()

        failures: list[str] = []
        for label, threshold in VALIDATION_THRESHOLDS.items():
            actual = counts.get(label, 0)
            status = "OK" if actual >= threshold else "FAIL"
            logger.info(
                "Graph validation | %s | expected>=%d | actual=%d | %s",
                label, threshold, actual, status,
            )
            if actual < threshold:
                failures.append(
                    f"{label}: expected >= {threshold}, got {actual}"
                )

        if failures:
            raise AirflowFailException(
                f"Graph validation failed:\n" + "\n".join(f"  - {f}" for f in failures)
            )

        logger.info("Graph validation passed. Node counts: %s", counts)
        return counts

    # -----------------------------------------------------------------------
    # Task 10 — Notify completion
    # -----------------------------------------------------------------------

    @task(task_id="notify_completion")
    def notify_completion(node_counts: dict[str, int]) -> None:
        """
        Emit a structured completion log.  Extend with SlackWebhookOperator
        or EmailOperator in production.

        Args:
            node_counts: XCom-pushed dict from validate_graph.
        """
        summary_lines = [
            "=" * 60,
            f"GeoKnowledgeGraph ingestion complete | DAG: {DAG_ID}",
            "-" * 60,
        ]
        for label, count in sorted(node_counts.items()):
            summary_lines.append(f"  {label:<20} : {count:>6} nodes")
        summary_lines.append("=" * 60)

        for line in summary_lines:
            logger.info(line)

        # --- Production extension point ---
        # from airflow.providers.slack.operators.slack_webhook import SlackWebhookOperator
        # SlackWebhookOperator(
        #     task_id="slack_alert",
        #     http_conn_id="slack_geo_kg",
        #     message="\n".join(summary_lines),
        # ).execute(context={})

    # -----------------------------------------------------------------------
    # Task instantiation and dependency wiring
    # -----------------------------------------------------------------------

    # Instantiate all tasks
    t_validate_sources   = validate_sources()
    t_apply_constraints  = apply_constraints()
    t_load_basins        = load_basins()
    t_load_operators     = load_operators()
    t_load_formations    = load_formations()
    t_load_surveys       = load_surveys()
    t_load_wells         = load_wells()
    t_load_relationships = load_relationships()
    t_validate_graph     = validate_graph()
    t_notify             = notify_completion(t_validate_graph)

    # Wire the dependency graph:
    #
    # validate_sources
    #        |
    # apply_constraints
    #        |
    # +------+------+------+
    # |      |      |      |
    # basins ops  forms surveys
    # |      |
    # +--+---+
    #    |
    #  wells
    #    |
    #  load_relationships
    #    |
    #  validate_graph
    #    |
    #  notify_completion
    #
    t_validate_sources >> t_apply_constraints
    t_apply_constraints >> [t_load_basins, t_load_operators, t_load_formations, t_load_surveys]
    [t_load_basins, t_load_operators] >> t_load_wells
    [t_load_wells, t_load_formations, t_load_surveys] >> t_load_relationships
    t_load_relationships >> t_validate_graph
    t_validate_graph >> t_notify
