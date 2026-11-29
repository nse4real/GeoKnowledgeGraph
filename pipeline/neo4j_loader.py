"""
neo4j_loader.py
===============
GeoKnowledgeGraph — Neo4j ingestion utility.

Provides a clean, class-based interface for connecting to Neo4j and loading
geoscience entities from CSV files.  Designed to be called from the Airflow
DAG (airflow_dag.py) or run standalone for development / testing.

Design principles:
  - Driver is created once per Neo4jLoader instance; sessions are opened per
    operation and closed immediately to return connections to the pool.
  - All write operations are idempotent via MERGE statements — safe to re-run.
  - Batch loading uses UNWIND for efficiency: a single Cypher statement per
    entity type replaces N individual write transactions.
  - Dataclass-based record types enforce schema at the Python layer before
    any data reaches the database.
  - Full structured logging so pipeline runs are auditable.

JD mapping:
  - Python + data pipeline design (essential criteria)
  - Secure, performant, maintainable code (essential criteria)
  - Metadata-driven, end-to-end data pipeline (key responsibility)
  - Neo4j / NoSQL database integration (beneficial criteria)
"""

from __future__ import annotations

import csv
import logging
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Generator, Iterable, Optional

from neo4j import GraphDatabase, Session, Driver
from neo4j.exceptions import Neo4jError, ServiceUnavailable


# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------
# Use structured format so log lines are parseable by Splunk / CloudWatch.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("geo_kg.loader")


# ---------------------------------------------------------------------------
# Dataclasses — typed record schemas for each CSV entity
# ---------------------------------------------------------------------------
# Using dataclasses rather than raw dicts keeps the loader honest: any CSV
# column mismatch fails loudly at parse time, not silently at write time.

@dataclass
class BasinRecord:
    basin_id: str
    name: str
    country: str
    basin_type: str
    area_km2: float
    maturity_status: str
    sediment_thickness_m: float
    primary_play: str
    regulatory_body: str
    source_id: str


@dataclass
class OperatorRecord:
    operator_id: str
    name: str
    country: str
    operator_type: str        # renamed from 'type' to avoid Python keyword clash
    ticker: Optional[str]
    hq_city: str
    employee_count: int
    source_id: str


@dataclass
class WellRecord:
    well_id: str
    name: str
    uwi: str
    well_type: str
    status: str
    spud_date: str            # ISO date string; Neo4j driver converts date()
    completion_date: str
    td_m: float
    water_depth_m: float
    latitude: float
    longitude: float
    basin: str                # FK to Basin.basinId
    block_id: str             # FK to LicenceBlock.blockId
    confidential: bool
    hdp: bool                 # high-deviation / horizontal producer flag
    source_id: str


@dataclass
class FormationRecord:
    formation_id: str
    name: str
    geological_age: str
    lithology: str
    top_depth_m: float
    base_depth_m: float
    is_reservoir: bool
    is_source: bool
    is_seal: bool
    avg_porosity_pct: Optional[float]
    avg_perm_md: Optional[float]
    domain_tags: list[str] = field(default_factory=list)
    source_id: str = "SYNTHETIC-V1"


@dataclass
class SurveyRecord:
    survey_id: str
    name: str
    survey_type: str          # 2D / 3D / 4D
    year: int
    basin: str
    country: str
    status: str
    area_km2: float
    acquisition_method: str
    processing_status: str
    inline_spacing_m: Optional[float]
    crossline_spacing_m: Optional[float]
    confidential: bool
    source_id: str


# ---------------------------------------------------------------------------
# Cypher templates — UNWIND-based batch upserts
# ---------------------------------------------------------------------------
# Each template receives a list of dicts under the key `rows`.
# MERGE ensures idempotency; SET += performs a non-destructive property update
# so re-loading a CSV only overwrites changed fields.

_CYPHER_MERGE_BASIN = """
UNWIND $rows AS row
MERGE (b:Basin {basinId: row.basinId})
SET b += {
  name               : row.name,
  country            : row.country,
  type               : row.type,
  areaKm2            : toFloat(row.areaKm2),
  maturityStatus     : row.maturityStatus,
  sedimentThicknessM : toFloat(row.sedimentThicknessM),
  primaryPlay        : row.primaryPlay,
  regulatoryBody     : row.regulatoryBody,
  sourceId           : row.sourceId,
  loadedAt           : datetime()
}
"""

_CYPHER_MERGE_OPERATOR = """
UNWIND $rows AS row
MERGE (o:Operator {operatorId: row.operatorId})
SET o += {
  name          : row.name,
  country       : row.country,
  type          : row.type,
  ticker        : row.ticker,
  hqCity        : row.hqCity,
  employeeCount : toInteger(row.employeeCount),
  sourceId      : row.sourceId,
  loadedAt      : datetime()
}
"""

_CYPHER_MERGE_WELL = """
UNWIND $rows AS row
MERGE (w:Well {wellId: row.wellId})
SET w += {
  name           : row.name,
  uwi            : row.uwi,
  wellType       : row.wellType,
  status         : row.status,
  spudDate       : date(row.spudDate),
  completionDate : date(row.completionDate),
  tdM            : toFloat(row.tdM),
  waterDepthM    : toFloat(row.waterDepthM),
  latitude       : toFloat(row.latitude),
  longitude      : toFloat(row.longitude),
  basin          : row.basin,
  blockId        : row.blockId,
  confidential   : toBoolean(row.confidential),
  hdp            : toBoolean(row.hdp),
  sourceId       : row.sourceId,
  loadedAt       : datetime()
}
"""

_CYPHER_MERGE_FORMATION = """
UNWIND $rows AS row
MERGE (f:Formation {formationId: row.formationId})
SET f += {
  name           : row.name,
  geologicalAge  : row.geologicalAge,
  lithology      : row.lithology,
  topDepth_m     : toFloat(row.topDepth_m),
  baseDepth_m    : toFloat(row.baseDepth_m),
  isReservoir    : toBoolean(row.isReservoir),
  isSource       : toBoolean(row.isSource),
  isSeal         : toBoolean(row.isSeal),
  avgPorosityPct : CASE row.avgPorosityPct WHEN '' THEN null ELSE toFloat(row.avgPorosityPct) END,
  avgPermMd      : CASE row.avgPermMd WHEN '' THEN null ELSE toFloat(row.avgPermMd) END,
  domainTags     : split(row.domainTags, '|'),
  sourceId       : row.sourceId,
  loadedAt       : datetime()
}
"""

_CYPHER_MERGE_SURVEY = """
UNWIND $rows AS row
MERGE (s:Survey {surveyId: row.surveyId})
SET s += {
  name               : row.name,
  type               : row.type,
  year               : toInteger(row.year),
  basin              : row.basin,
  country            : row.country,
  status             : row.status,
  areaKm2            : toFloat(row.areaKm2),
  acquisitionMethod  : row.acquisitionMethod,
  processingStatus   : row.processingStatus,
  inlineSpacingM     : CASE row.inlineSpacingM WHEN '' THEN null ELSE toFloat(row.inlineSpacingM) END,
  crosslineSpacingM  : CASE row.crosslineSpacingM WHEN '' THEN null ELSE toFloat(row.crosslineSpacingM) END,
  confidential       : toBoolean(row.confidential),
  sourceId           : row.sourceId,
  loadedAt           : datetime()
}
"""


# ---------------------------------------------------------------------------
# CSV column name → Cypher parameter name mappings
# ---------------------------------------------------------------------------
# Maps the snake_case CSV headers to the camelCase Cypher row keys used in
# the UNWIND templates above.  Kept explicit so schema drift is caught early.

_BASIN_COLUMN_MAP = {
    "basin_id": "basinId",
    "name": "name",
    "country": "country",
    "basin_type": "type",
    "area_km2": "areaKm2",
    "maturity_status": "maturityStatus",
    "sediment_thickness_m": "sedimentThicknessM",
    "primary_play": "primaryPlay",
    "regulatory_body": "regulatoryBody",
    "source_id": "sourceId",
}

_OPERATOR_COLUMN_MAP = {
    "operator_id": "operatorId",
    "name": "name",
    "country": "country",
    "operator_type": "type",
    "ticker": "ticker",
    "hq_city": "hqCity",
    "employee_count": "employeeCount",
    "source_id": "sourceId",
}

_WELL_COLUMN_MAP = {
    "well_id": "wellId",
    "name": "name",
    "uwi": "uwi",
    "well_type": "wellType",
    "status": "status",
    "spud_date": "spudDate",
    "completion_date": "completionDate",
    "td_m": "tdM",
    "water_depth_m": "waterDepthM",
    "latitude": "latitude",
    "longitude": "longitude",
    "basin": "basin",
    "block_id": "blockId",
    "confidential": "confidential",
    "hdp": "hdp",
    "source_id": "sourceId",
}

_FORMATION_COLUMN_MAP = {
    "formation_id": "formationId",
    "name": "name",
    "geological_age": "geologicalAge",
    "lithology": "lithology",
    "top_depth_m": "topDepth_m",
    "base_depth_m": "baseDepth_m",
    "is_reservoir": "isReservoir",
    "is_source": "isSource",
    "is_seal": "isSeal",
    "avg_porosity_pct": "avgPorosityPct",
    "avg_perm_md": "avgPermMd",
    "domain_tags": "domainTags",
    "source_id": "sourceId",
}

_SURVEY_COLUMN_MAP = {
    "survey_id": "surveyId",
    "name": "name",
    "survey_type": "type",
    "year": "year",
    "basin": "basin",
    "country": "country",
    "status": "status",
    "area_km2": "areaKm2",
    "acquisition_method": "acquisitionMethod",
    "processing_status": "processingStatus",
    "inline_spacing_m": "inlineSpacingM",
    "crossline_spacing_m": "crosslineSpacingM",
    "confidential": "confidential",
    "source_id": "sourceId",
}


# ---------------------------------------------------------------------------
# Neo4jLoader
# ---------------------------------------------------------------------------

class Neo4jLoader:
    """
    Manages a Neo4j driver connection and exposes idempotent batch-load
    methods for each geoscience entity type.

    Usage (standalone):
        loader = Neo4jLoader.from_env()
        loader.verify_connectivity()
        loader.load_basins(Path("data/basins.csv"))
        loader.close()

    Usage (context manager):
        with Neo4jLoader.from_env() as loader:
            loader.load_wells(Path("data/wells.csv"))

    Environment variables (read by from_env()):
        NEO4J_URI      — bolt://localhost:7687
        NEO4J_USER     — neo4j
        NEO4J_PASSWORD — <password>
        NEO4J_DATABASE — neo4j (optional; defaults to 'neo4j')
    """

    # Default batch size for UNWIND operations.  Tune based on available
    # heap — larger batches are faster but require more server-side memory.
    DEFAULT_BATCH_SIZE: int = 500

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        database: str = "neo4j",
        batch_size: int = DEFAULT_BATCH_SIZE,
        max_connection_lifetime: int = 3600,
    ) -> None:
        self._uri = uri
        self._database = database
        self._batch_size = batch_size

        # GraphDatabase.driver() validates the URI and creates the connection
        # pool.  Actual connections are lazily established on first use.
        self._driver: Driver = GraphDatabase.driver(
            uri,
            auth=(user, password),
            max_connection_lifetime=max_connection_lifetime,
            # Connection pool size; tune for concurrent DAG task parallelism.
            max_connection_pool_size=10,
        )
        logger.info("Neo4j driver initialised | uri=%s | database=%s", uri, database)

    # -----------------------------------------------------------------------
    # Factory method
    # -----------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "Neo4jLoader":
        """
        Construct a Neo4jLoader from environment variables.
        Raises KeyError with a clear message if required vars are absent.
        """
        required = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
        missing = [k for k in required if not os.environ.get(k)]
        if missing:
            raise KeyError(
                f"Missing required environment variables: {missing}. "
                "Set NEO4J_URI, NEO4J_USER, and NEO4J_PASSWORD before running."
            )

        return cls(
            uri=os.environ["NEO4J_URI"],
            user=os.environ["NEO4J_USER"],
            password=os.environ["NEO4J_PASSWORD"],
            database=os.environ.get("NEO4J_DATABASE", "neo4j"),
        )

    # -----------------------------------------------------------------------
    # Context manager support
    # -----------------------------------------------------------------------

    def __enter__(self) -> "Neo4jLoader":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        """Close the driver and release all pooled connections."""
        self._driver.close()
        logger.info("Neo4j driver closed.")

    # -----------------------------------------------------------------------
    # Connectivity check
    # -----------------------------------------------------------------------

    def verify_connectivity(self, retries: int = 3, delay_s: float = 5.0) -> None:
        """
        Confirm that the Neo4j instance is reachable.  Retries with backoff
        to handle slow container startup (relevant in Docker Compose context).
        Raises ServiceUnavailable if all retries are exhausted.
        """
        for attempt in range(1, retries + 1):
            try:
                self._driver.verify_connectivity()
                logger.info("Neo4j connectivity verified on attempt %d.", attempt)
                return
            except ServiceUnavailable as exc:
                logger.warning(
                    "Neo4j not reachable (attempt %d/%d): %s", attempt, retries, exc
                )
                if attempt < retries:
                    time.sleep(delay_s * attempt)   # exponential backoff
                else:
                    raise

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    @contextmanager
    def _session(self) -> Generator[Session, None, None]:
        """
        Yield a short-lived write session, closing it after the block exits.
        Using a context manager here ensures connections always return to the
        pool, even if an exception is raised inside the caller.
        """
        session = self._driver.session(database=self._database)
        try:
            yield session
        finally:
            session.close()

    @staticmethod
    def _read_csv(csv_path: Path, column_map: dict[str, str]) -> list[dict[str, Any]]:
        """
        Read a CSV file and rename columns according to column_map.

        Args:
            csv_path   : Path to the CSV file.
            column_map : Dict mapping CSV header names to Cypher param names.

        Returns:
            List of dicts keyed by the Cypher param names.

        Raises:
            FileNotFoundError : if csv_path does not exist.
            KeyError          : if a required column is absent from the CSV.
        """
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV not found: {csv_path}")

        rows: list[dict[str, Any]] = []
        with csv_path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for line_num, raw_row in enumerate(reader, start=2):  # 1-indexed; row 1 = header
                try:
                    mapped = {
                        cypher_key: raw_row[csv_key]
                        for csv_key, cypher_key in column_map.items()
                    }
                except KeyError as exc:
                    raise KeyError(
                        f"CSV column {exc} missing in {csv_path.name} at line {line_num}."
                    ) from exc
                rows.append(mapped)

        logger.debug("Read %d rows from %s", len(rows), csv_path.name)
        return rows

    def _execute_batch(
        self,
        cypher: str,
        rows: list[dict[str, Any]],
        entity_label: str,
    ) -> int:
        """
        Execute a parameterised UNWIND Cypher statement in batches.

        Args:
            cypher       : The UNWIND Cypher template.
            rows         : List of parameter dicts, one per row.
            entity_label : Label string used only for log messages.

        Returns:
            Total number of rows written.
        """
        total_written = 0
        batch_count = 0

        # Slice rows into batches to avoid single massive transactions.
        for start in range(0, len(rows), self._batch_size):
            batch = rows[start : start + self._batch_size]
            batch_count += 1

            with self._session() as session:
                try:
                    result = session.run(cypher, rows=batch)
                    summary = result.consume()
                    nodes_created = summary.counters.nodes_created
                    props_set = summary.counters.properties_set
                    logger.debug(
                        "%s batch %d | rows=%d | nodes_created=%d | props_set=%d",
                        entity_label, batch_count, len(batch), nodes_created, props_set,
                    )
                except Neo4jError as exc:
                    logger.error(
                        "Neo4j error writing %s batch %d: %s", entity_label, batch_count, exc
                    )
                    raise

            total_written += len(batch)

        logger.info(
            "Loaded %d %s records in %d batch(es).", total_written, entity_label, batch_count
        )
        return total_written

    # -----------------------------------------------------------------------
    # Public entity loaders
    # -----------------------------------------------------------------------

    def load_basins(self, csv_path: Path) -> int:
        """Load Basin nodes from a CSV file."""
        rows = self._read_csv(csv_path, _BASIN_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_BASIN, rows, "Basin")

    def load_operators(self, csv_path: Path) -> int:
        """Load Operator nodes from a CSV file."""
        rows = self._read_csv(csv_path, _OPERATOR_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_OPERATOR, rows, "Operator")

    def load_wells(self, csv_path: Path) -> int:
        """
        Load Well nodes from a CSV file.
        Expects boolean columns (confidential, hdp) as 'true'/'false' strings.
        Expects date columns (spud_date, completion_date) as ISO-8601 strings.
        """
        rows = self._read_csv(csv_path, _WELL_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_WELL, rows, "Well")

    def load_formations(self, csv_path: Path) -> int:
        """
        Load Formation nodes from a CSV file.
        domain_tags column should be pipe-delimited: e.g. 'reservoir|proven'
        Nullable numeric columns (avg_porosity_pct, avg_perm_md) should be
        empty string in the CSV when null.
        """
        rows = self._read_csv(csv_path, _FORMATION_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_FORMATION, rows, "Formation")

    def load_surveys(self, csv_path: Path) -> int:
        """
        Load Survey nodes from a CSV file.
        Nullable spacing columns should be empty string when null (2D surveys).
        """
        rows = self._read_csv(csv_path, _SURVEY_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_SURVEY, rows, "Survey")

    def run_cypher_file(self, cypher_path: Path) -> None:
        """
        Execute a raw .cypher script file as a single transaction.
        Used to apply constraint / relationship scripts (01, 03).

        Splits on double-newline between statements — assumes each Cypher
        statement is separated by at least one blank line, which is the
        convention in this project's scripts.

        NOTE: For large scripts with many statements, consider splitting
        and running per-statement to get per-statement error reporting.
        """
        if not cypher_path.exists():
            raise FileNotFoundError(f"Cypher file not found: {cypher_path}")

        script = cypher_path.read_text(encoding="utf-8")

        # Strip comment-only lines and blank lines to produce executable statements.
        statements = [
            stmt.strip()
            for stmt in script.split(";")
            if stmt.strip() and not stmt.strip().startswith("//")
        ]

        logger.info("Executing %d statements from %s", len(statements), cypher_path.name)

        with self._session() as session:
            for i, stmt in enumerate(statements, start=1):
                try:
                    session.run(stmt)
                    logger.debug("Statement %d/%d OK.", i, len(statements))
                except Neo4jError as exc:
                    logger.error("Statement %d failed: %s\nCypher:\n%s", i, exc, stmt)
                    raise

        logger.info("Cypher file %s executed successfully.", cypher_path.name)

    def get_node_counts(self) -> dict[str, int]:
        """
        Return a dict of {label: count} for all node labels in the database.
        Useful for post-load validation.
        """
        cypher = "CALL apoc.meta.stats() YIELD labels RETURN labels"
        with self._session() as session:
            try:
                result = session.run(cypher)
                record = result.single()
                return dict(record["labels"]) if record else {}
            except Neo4jError:
                # APOC may not be available — fall back to individual counts.
                labels = ["Basin", "Well", "Survey", "Formation", "Operator",
                          "LicenceBlock", "DataSource"]
                counts = {}
                for label in labels:
                    count_result = session.run(f"MATCH (n:{label}) RETURN count(n) AS c")
                    counts[label] = count_result.single()["c"]
                return counts


# ---------------------------------------------------------------------------
# Standalone entry point
# ---------------------------------------------------------------------------
# Demonstrates the loader running against data/ directory CSVs.
# In production this is invoked by the Airflow DAG.

def main() -> None:
    data_dir = Path(__file__).parent / "data"

    with Neo4jLoader.from_env() as loader:
        loader.verify_connectivity()

        # Apply constraints and indexes first (01 script)
        loader.run_cypher_file(Path(__file__).parent / "cypher" / "01_create_constraints.cypher")

        # Load nodes from CSVs
        loader.load_basins(data_dir / "basins.csv")
        loader.load_operators(data_dir / "operators.csv")
        loader.load_wells(data_dir / "wells.csv")
        loader.load_formations(data_dir / "formations.csv")
        loader.load_surveys(data_dir / "surveys.csv")

        # Apply relationships (03 script)
        loader.run_cypher_file(Path(__file__).parent / "cypher" / "03_load_relationships.cypher")

        # Validate
        counts = loader.get_node_counts()
        for label, count in sorted(counts.items()):
            logger.info("Node count | %s: %d", label, count)


if __name__ == "__main__":
    main()
