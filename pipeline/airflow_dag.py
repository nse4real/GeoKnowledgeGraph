"""
airflow_dag.py
==============
GeoKnowledgeGraph — Apache Airflow DAG for end-to-end CSV to Neo4j ingestion.

DAG overview:
  1. validate_sources         — Confirm sources exist; outline pairs may be header-only.
  2. apply_constraints        — Run 01_create_constraints.cypher (idempotent).
  3. load_data_sources        — MERGE DataSource nodes.
  4. load_basins              — MERGE Basin nodes from basins.csv.
  5. load_licence_blocks      — MERGE LicenceBlock nodes.
  6. load_operators           — MERGE Operator nodes from operators.csv.
  7. load_formations          — MERGE Formation nodes from formations.csv.
  8. load_surveys             — MERGE Survey nodes from surveys.csv.
  9. load_wells               — MERGE Well nodes from wells.csv.
 10. load_relationships       — Run 03_load_relationships.cypher.
 11. load_well_relationships  — Load generated block, operator, and formation edges.
 12. load_survey_relationships — Link surveys and derive basin relationships.
 13. load_licence_relationships — Load operatorship and licensee periods.
 14. load_discoveries_and_fields — Load discovery register, fields and current operators.
 15. load_well_survey_outlines — Link well surface locations to net survey outlines.
 16. validate_graph           — Check counts and required relationships for every well.
 17. notify_completion        — Log a structured completion summary.

Task dependency graph:
  validate_sources -> apply_constraints -> load_data_sources
       -> basins -> licence_blocks -> wells
       -> operators -> wells
       -> formations / surveys
       -> load_relationships -> load_well_relationships
       -> load_survey_relationships / load_licence_relationships
       wells / operators -> load_discoveries_and_fields
       wells / surveys -> load_well_survey_outlines
       -> validate_graph -> notify_completion

JD mapping:
  - Apache Airflow orchestration (essential criteria — named technology)
  - End-to-end, metadata-driven pipeline design (key responsibility)
  - Modular, extensible framework — each task is a discrete, reusable unit
  - Resilience: retry logic, upstream failure propagation, validation gate
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.decorators import task
from airflow.exceptions import AirflowFailException
from airflow.models import Variable

# ---------------------------------------------------------------------------
# DAG-level configuration
# ---------------------------------------------------------------------------
# Read Airflow Variables only during task execution; parsing needs no secrets
# or metadata database. Non-secret defaults support local development.

DAG_ID = "geo_knowledge_graph_ingest"

# Base directory containing the project.  In production this would be a
# mounted volume path or an S3 prefix (if using S3Hook).
def _project_root() -> Path:
    return Path(Variable.get("GEO_KG_PROJECT_ROOT", default_var="/opt/airflow/geo_kg"))


def _data_dir() -> Path:
    return _project_root() / "data"


def _cypher_dir() -> Path:
    return _project_root() / "cypher"

# Minimum node counts for the validation gate.
# Fail the DAG run if the graph is below these thresholds after loading.
VALIDATION_THRESHOLDS: dict[str, int] = {
    "Basin":        3,   # real NCS data has 3 main areas; synthetic has 5
    "Operator":     8,
    "Well":        15,
    "Formation":   10,
    "Survey":       6,
    "LicenceBlock": 6,
    "DataSource":   1,
}

# CSV files expected in DATA_DIR.
REQUIRED_CSV_FILES: list[str] = [
    "data_sources.csv",
    "basins.csv",
    "licence_blocks.csv",
    "operators.csv",
    "formations.csv",
    "surveys.csv",
    "wells.csv",
    "well_operators.csv",
    "well_formations.csv",
    "licence_operators.csv",
    "licence_licensees.csv",
    "discoveries.csv",
    "fields.csv",
    "well_survey_outlines.csv",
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
        import sys
        password = Variable.get("NEO4J_PASSWORD", default_var=None)
        if not password:
            raise AirflowFailException(
                "NEO4J_PASSWORD is required at task runtime; configure an Airflow "
                "Variable or AIRFLOW_VAR_NEO4J_PASSWORD."
            )
        pipeline_dir = str(_project_root() / "pipeline")
        if pipeline_dir not in sys.path:
            sys.path.insert(0, pipeline_dir)
        from neo4j_loader import Neo4jLoader  # noqa: PLC0415

        loader = Neo4jLoader(
            uri=Variable.get("NEO4J_URI", default_var="bolt://neo4j:7687"),
            user=Variable.get("NEO4J_USER", default_var="neo4j"),
            password=password,
            database=Variable.get("NEO4J_DATABASE", default_var="neo4j"),
        )
        loader.verify_connectivity(retries=5, delay_s=3.0)
        return loader

    # -----------------------------------------------------------------------
    # Task 1 — Validate source files
    # -----------------------------------------------------------------------

    @task(task_id="validate_sources")
    def validate_sources() -> dict[str, int]:
        """
        Check required sources; outline pairs may contain only a header.
        Returns a dict of {filename: row_count} for logging.

        Raises AirflowFailException immediately if any file is missing or
        empty (except header-only outline pairs) — downstream tasks will not run.
        """
        import csv as csv_module

        issues: list[str] = []
        file_stats: dict[str, int] = {}

        for filename in REQUIRED_CSV_FILES:
            path = _data_dir() / filename
            if not path.exists():
                issues.append(f"MISSING: {path}")
                continue
            if path.stat().st_size == 0:
                issues.append(f"EMPTY: {path}")
                continue
            # Count data rows (excluding header)
            with path.open(encoding="utf-8") as fh:
                row_count = sum(1 for _ in csv_module.DictReader(fh))
            if row_count == 0 and filename != "well_survey_outlines.csv":
                issues.append(f"NO DATA ROWS: {path}")
            else:
                file_stats[filename] = row_count
                logger.info("Source file OK | %s | rows=%d", filename, row_count)

        for filename in REQUIRED_CYPHER_FILES:
            path = _cypher_dir() / filename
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
            loader.run_cypher_file(_cypher_dir() / "01_create_constraints.cypher")
            logger.info("Constraints and indexes applied.")
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Node loaders
    # -----------------------------------------------------------------------

    @task(task_id="load_data_sources")
    def load_data_sources() -> int:
        """MERGE DataSource nodes from data_sources.csv."""
        loader = _get_loader()
        try:
            return loader.load_data_sources(_data_dir() / "data_sources.csv")
        finally:
            loader.close()

    @task(task_id="load_basins")
    def load_basins() -> int:
        """MERGE Basin nodes from basins.csv."""
        loader = _get_loader()
        try:
            return loader.load_basins(_data_dir() / "basins.csv")
        finally:
            loader.close()

    @task(task_id="load_licence_blocks")
    def load_licence_blocks() -> int:
        """MERGE LicenceBlock nodes from licence_blocks.csv."""
        loader = _get_loader()
        try:
            return loader.load_licence_blocks(_data_dir() / "licence_blocks.csv")
        finally:
            loader.close()

    @task(task_id="load_operators")
    def load_operators() -> int:
        """MERGE Operator nodes from operators.csv."""
        loader = _get_loader()
        try:
            return loader.load_operators(_data_dir() / "operators.csv")
        finally:
            loader.close()

    @task(task_id="load_formations")
    def load_formations() -> int:
        """MERGE Formation nodes from formations.csv."""
        loader = _get_loader()
        try:
            return loader.load_formations(_data_dir() / "formations.csv")
        finally:
            loader.close()

    @task(task_id="load_surveys")
    def load_surveys() -> int:
        """MERGE Survey nodes from surveys.csv."""
        loader = _get_loader()
        try:
            return loader.load_surveys(_data_dir() / "surveys.csv")
        finally:
            loader.close()

    @task(task_id="load_wells")
    def load_wells() -> int:
        """MERGE Well nodes after their basin, block, and operator inputs."""
        loader = _get_loader()
        try:
            return loader.load_wells(_data_dir() / "wells.csv")
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Relationship loaders
    # -----------------------------------------------------------------------

    @task(task_id="load_relationships")
    def load_relationships() -> None:
        """Execute the curated MATCH + MERGE relationship script."""
        loader = _get_loader()
        try:
            loader.run_cypher_file(_cypher_dir() / "03_load_relationships.cypher")
        finally:
            loader.close()

    @task(task_id="load_well_relationships")
    def load_well_relationships() -> int:
        """Load block, operator, and formation relationships from CSV files."""
        loader = _get_loader()
        try:
            return loader.load_well_relationships(
                _data_dir() / "wells.csv",
                _data_dir() / "well_operators.csv",
                _data_dir() / "well_formations.csv",
            )
        finally:
            loader.close()

    @task(task_id="load_survey_relationships")
    def load_survey_relationships() -> int:
        """Link surveys to basins and companies; derive operator basins."""
        loader = _get_loader()
        try:
            return loader.load_survey_relationships(
                _data_dir() / "surveys.csv", _data_dir() / "survey_operators.csv"
            )
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 13 — Licence history
    # -----------------------------------------------------------------------

    @task(task_id="load_licence_relationships")
    def load_licence_relationships() -> int:
        """Load operatorship and licensee periods for existing licences."""
        loader = _get_loader()
        try:
            return loader.load_licence_relationships(
                _data_dir() / "licence_operators.csv", _data_dir() / "licence_licensees.csv"
            )
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 14 — Discovery register and fields
    # -----------------------------------------------------------------------

    @task(task_id="load_discoveries_and_fields")
    def load_discoveries_and_fields() -> int:
        """Load discovery and field nodes plus their relationships."""
        loader = _get_loader()
        try:
            return loader.load_discoveries_and_fields(
                _data_dir() / "discoveries.csv", _data_dir() / "fields.csv"
            )
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 15 — Survey outline overlap
    # -----------------------------------------------------------------------

    @task(task_id="load_well_survey_outlines")
    def load_well_survey_outlines() -> int:
        """Load recorded net outline overlap for well surface locations."""
        loader = _get_loader()
        try:
            return loader.load_well_survey_outlines(_data_dir() / "well_survey_outlines.csv")
        finally:
            loader.close()

    # -----------------------------------------------------------------------
    # Task 16 — Validate graph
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
            counts = loader.validate_graph(_data_dir() / "wells.csv")
        except ValueError as exc:
            raise AirflowFailException(str(exc)) from exc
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
    # Task 17 — Notify completion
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

    t_validate_sources = validate_sources()
    t_apply_constraints = apply_constraints()
    t_load_data_sources = load_data_sources()
    t_load_basins = load_basins()
    t_load_licence_blocks = load_licence_blocks()
    t_load_operators = load_operators()
    t_load_formations = load_formations()
    t_load_surveys = load_surveys()
    t_load_wells = load_wells()
    t_load_relationships = load_relationships()
    t_load_well_relationships = load_well_relationships()
    t_load_survey_relationships = load_survey_relationships()
    t_load_licence_relationships = load_licence_relationships()
    t_load_discoveries_and_fields = load_discoveries_and_fields()
    t_load_well_survey_outlines = load_well_survey_outlines()
    t_validate_graph = validate_graph()
    t_notify = notify_completion(t_validate_graph)

    t_validate_sources >> t_apply_constraints >> t_load_data_sources
    t_load_data_sources >> [
        t_load_basins,
        t_load_operators,
        t_load_formations,
        t_load_surveys,
    ]
    t_load_basins >> t_load_licence_blocks
    [t_load_licence_blocks, t_load_operators] >> t_load_wells
    [t_load_licence_blocks, t_load_operators] >> t_load_licence_relationships
    t_load_licence_relationships >> t_validate_graph
    [t_load_wells, t_load_operators] >> t_load_discoveries_and_fields
    t_load_discoveries_and_fields >> t_validate_graph
    [t_load_wells, t_load_surveys] >> t_load_well_survey_outlines
    t_load_well_survey_outlines >> t_validate_graph
    [t_load_wells, t_load_formations, t_load_surveys] >> t_load_relationships
    (
        t_load_relationships
        >> t_load_well_relationships
        >> t_load_survey_relationships
        >> t_validate_graph
        >> t_notify
    )
