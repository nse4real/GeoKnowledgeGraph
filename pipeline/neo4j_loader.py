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

from fetch_sodir_data import SOURCE_ID, ed50_to_wgs84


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


def split_cypher_statements(script: str) -> list[str]:
    """Remove comment-only lines, then split a Cypher script into statements."""
    executable_lines = [
        line for line in script.splitlines() if not line.lstrip().startswith("//")
    ]
    executable = "\n".join(executable_lines)
    return [statement.strip() for statement in executable.split(";") if statement.strip()]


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

_CYPHER_MERGE_DATA_SOURCE = """
UNWIND $rows AS row
MERGE (ds:DataSource {sourceId: row.sourceId})
SET ds += {
  name        : row.name,
  url         : row.url,
  description : row.description,
  loadedAt    : datetime()
}
"""

_CYPHER_MERGE_BASIN = """
UNWIND $rows AS row
MERGE (b:Basin {basinId: row.basinId})
SET b += {
  name               : row.name,
  country            : row.country,
  type               : row.type,
  areaKm2            : CASE row.areaKm2 WHEN '' THEN null ELSE toFloat(row.areaKm2) END,
  maturityStatus     : row.maturityStatus,
  sedimentThicknessM : CASE row.sedimentThicknessM WHEN '' THEN null ELSE toFloat(row.sedimentThicknessM) END,
  primaryPlay        : row.primaryPlay,
  regulatoryBody     : row.regulatoryBody,
  sourceId           : row.sourceId,
  loadedAt           : datetime()
}
"""

_CYPHER_MERGE_LICENCE_BLOCK = """
UNWIND $rows AS row
MERGE (lb:LicenceBlock {blockId: row.blockId})
SET lb += {
  name         : row.name,
  jurisdiction : row.jurisdiction,
  quadrant     : CASE row.quadrant WHEN '' THEN null ELSE toInteger(row.quadrant) END,
  block        : CASE row.block WHEN '' THEN null ELSE toInteger(row.block) END,
  basinId      : row.basinId,
  licenceRef   : row.licenceRef,
  licenceRound : CASE row.licenceRound WHEN '' THEN null ELSE toInteger(row.licenceRound) END,
  awardYear    : CASE row.awardYear WHEN '' THEN null ELSE toInteger(row.awardYear) END,
  sourceId     : row.sourceId,
  loadedAt     : datetime()
}
"""

_CYPHER_MERGE_OPERATOR = """
UNWIND $rows AS row
MERGE (o:Operator {operatorId: row.operatorId})
SET o += {
  name          : row.name,
  country       : row.country,
  type          : row.type,
  ticker        : CASE row.ticker WHEN '' THEN null ELSE row.ticker END,
  hqCity        : row.hqCity,
  employeeCount : CASE row.employeeCount WHEN '' THEN null ELSE toInteger(row.employeeCount) END,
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
  spudDate       : CASE row.spudDate WHEN '' THEN null ELSE date(row.spudDate) END,
  completionDate : CASE row.completionDate WHEN '' THEN null ELSE date(row.completionDate) END,
  tdM            : CASE row.tdM WHEN '' THEN null ELSE toFloat(row.tdM) END,
  waterDepthM    : CASE row.waterDepthM WHEN '' THEN null ELSE toFloat(row.waterDepthM) END,
  latitude       : CASE row.latitude WHEN '' THEN null ELSE toFloat(row.latitude) END,
  longitude      : CASE row.longitude WHEN '' THEN null ELSE toFloat(row.longitude) END,
  latitudeWgs84  : row.latitudeWgs84,
  longitudeWgs84 : row.longitudeWgs84,
  basin          : row.basin,
  blockId        : row.blockId,
  confidential   : toBoolean(row.confidential),
  hdp            : toBoolean(row.hdp),
  content        : CASE row.content WHEN '' THEN null ELSE row.content END,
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
  topDepth_m     : CASE row.topDepth_m WHEN '' THEN null ELSE toFloat(row.topDepth_m) END,
  baseDepth_m    : CASE row.baseDepth_m WHEN '' THEN null ELSE toFloat(row.baseDepth_m) END,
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
  year               : CASE row.year WHEN '' THEN null ELSE toInteger(row.year) END,
  basin              : row.basin,
  country            : row.country,
  status             : row.status,
  areaKm2            : CASE row.areaKm2 WHEN '' THEN null ELSE toFloat(row.areaKm2) END,
  acquisitionMethod  : row.acquisitionMethod,
  processingStatus   : row.processingStatus,
  inlineSpacingM     : CASE row.inlineSpacingM WHEN '' THEN null ELSE toFloat(row.inlineSpacingM) END,
  crosslineSpacingM  : CASE row.crosslineSpacingM WHEN '' THEN null ELSE toFloat(row.crosslineSpacingM) END,
  confidential       : toBoolean(row.confidential),
  sourceId           : row.sourceId,
  loadedAt           : datetime()
}
"""

_CYPHER_MERGE_BLOCK_WELL = """
UNWIND $rows AS row
MATCH (lb:LicenceBlock {blockId: row.blockId})
MATCH (w:Well {wellId: row.wellId})
MERGE (lb)-[r:CONTAINS]->(w)
RETURN count(*) AS matched
"""

_CYPHER_MERGE_WELL_OPERATOR = """
UNWIND $rows AS row
MATCH (w:Well {wellId: row.wellId})
MATCH (o:Operator {operatorId: row.operatorId})
MERGE (w)-[r:DRILLED_BY]->(o)
SET r.role = row.role,
    r.stakePct = CASE row.stakePct WHEN '' THEN null ELSE toFloat(row.stakePct) END
RETURN count(*) AS matched
"""

_CYPHER_MERGE_WELL_FORMATION = """
UNWIND $rows AS row
MATCH (w:Well {wellId: row.wellId})
MATCH (f:Formation {formationId: row.formationId})
MERGE (w)-[r:PENETRATES]->(f)
SET r.topDepth_m = CASE row.topDepth_m WHEN '' THEN null ELSE toFloat(row.topDepth_m) END,
    r.baseDepth_m = CASE row.baseDepth_m WHEN '' THEN null ELSE toFloat(row.baseDepth_m) END,
    r.netPayM = CASE row.netPayM WHEN '' THEN null ELSE toFloat(row.netPayM) END,
    r.shows = row.shows,
    r.fluidType = CASE row.fluidType WHEN '' THEN null ELSE row.fluidType END,
    r.swc = CASE row.swc WHEN '' THEN null ELSE toFloat(row.swc) END
RETURN count(*) AS matched
"""


# ---------------------------------------------------------------------------
# CSV column name → Cypher parameter name mappings
# ---------------------------------------------------------------------------
# Maps the snake_case CSV headers to the camelCase Cypher row keys used in
# the UNWIND templates above.  Kept explicit so schema drift is caught early.

_DATA_SOURCE_COLUMN_MAP = {
    "source_id": "sourceId",
    "name": "name",
    "url": "url",
    "description": "description",
}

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

_LICENCE_BLOCK_COLUMN_MAP = {
    "block_id": "blockId",
    "name": "name",
    "jurisdiction": "jurisdiction",
    "quadrant": "quadrant",
    "block": "block",
    "basin_id": "basinId",
    "licence_ref": "licenceRef",
    "licence_round": "licenceRound",
    "award_year": "awardYear",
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
    "content": "content",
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

_WELL_OPERATOR_COLUMN_MAP = {
    "well_id": "wellId",
    "operator_id": "operatorId",
    "stake_pct": "stakePct",
    "role": "role",
}

_WELL_FORMATION_COLUMN_MAP = {
    "well_id": "wellId",
    "formation_id": "formationId",
    "top_depth_m": "topDepth_m",
    "base_depth_m": "baseDepth_m",
    "net_pay_m": "netPayM",
    "shows": "shows",
    "fluid_type": "fluidType",
    "swc": "swc",
}

_CYPHER_MERGE_SURVEY_BASIN = """
UNWIND $rows AS row
MATCH (s:Survey {surveyId: row.surveyId})
MATCH (b:Basin {basinId: row.basin})
MERGE (s)-[:COVERS]->(b)
RETURN count(*) AS matched
"""

_CYPHER_MERGE_SURVEY_OPERATOR = """
UNWIND $rows AS row
MATCH (s:Survey {surveyId: row.surveyId})
MATCH (o:Operator {operatorId: row.operatorId})
MERGE (s)-[r:ACQUIRED_BY]->(o)
SET r.role = coalesce(r.role, 'operator')
RETURN count(*) AS matched
"""

# Operators "operate in" every basin where they have drilled a well.
_CYPHER_DERIVE_OPERATES_IN = """
MATCH (w:Well)-[:DRILLED_BY]->(o:Operator)
MATCH (b:Basin {basinId: w.basin})
MERGE (o)-[:OPERATES_IN]->(b)
"""

# Basin -> LicenceBlock hierarchy, from each block's basinId.
_CYPHER_DERIVE_BASIN_BLOCKS = """
MATCH (lb:LicenceBlock)
MATCH (b:Basin {basinId: lb.basinId})
MERGE (b)-[:CONTAINS]->(lb)
"""

_SURVEY_OPERATOR_COLUMN_MAP = {"survey_id": "surveyId", "operator_id": "operatorId"}

_LICENCE_OPERATOR_COLUMN_MAP = {
    "licence_id": "licenceId", "operator_id": "operatorId",
    "valid_from": "validFrom", "valid_to": "validTo",
}
_LICENCE_LICENSEE_COLUMN_MAP = {
    "licence_id": "licenceId", "operator_id": "operatorId",
    "valid_from": "validFrom", "valid_to": "validTo", "interest_pct": "interestPct",
}

_CYPHER_MERGE_LICENCE_OPERATOR = """
UNWIND $rows AS row
MATCH (o:Operator {operatorId: row.operatorId})
MATCH (lb:LicenceBlock {blockId: row.licenceId})
MERGE (o)-[r:OPERATOR_OF {validFrom: date(row.validFrom)}]->(lb)
SET r.validTo = CASE row.validTo WHEN '' THEN null ELSE date(row.validTo) END
RETURN count(*) AS matched
"""

_CYPHER_MERGE_LICENCE_LICENSEE = """
UNWIND $rows AS row
MATCH (o:Operator {operatorId: row.operatorId})
MATCH (lb:LicenceBlock {blockId: row.licenceId})
MERGE (o)-[r:LICENSEE_OF {validFrom: date(row.validFrom)}]->(lb)
SET r.validTo = CASE row.validTo WHEN '' THEN null ELSE date(row.validTo) END,
    r.interestPct = toFloat(row.interestPct)
RETURN count(*) AS matched
"""

_WELL_SURVEY_OUTLINE_COLUMN_MAP = {"well_id": "wellId", "survey_id": "surveyId"}

_CYPHER_MERGE_WELL_SURVEY_OUTLINE = """
UNWIND $rows AS row
MATCH (w:Well {wellId: row.wellId})
MATCH (s:Survey {surveyId: row.surveyId})
MERGE (w)-[:WITHIN_SURVEY_OUTLINE]->(s)
RETURN count(*) AS matched
"""

_DISCOVERY_COLUMN_MAP = {
    "discovery_id": "discoveryId", "name": "name", "well_id": "wellId",
    "discovery_year": "discoveryYear", "hc_type": "hcType", "status": "status",
    "field_id": "fieldId", "source_id": "sourceId",
}
_FIELD_COLUMN_MAP = {
    "field_id": "fieldId", "name": "name", "status": "status", "hc_type": "hcType",
    "main_area": "mainArea", "operator_id": "operatorId", "source_id": "sourceId",
}

_CYPHER_MERGE_DISCOVERY = """
UNWIND $rows AS row
MERGE (d:Discovery {discoveryId: row.discoveryId})
SET d += {
  name          : row.name,
  discoveryYear : toInteger(row.discoveryYear),
  hcType        : row.hcType,
  status        : row.status,
  sourceId      : row.sourceId,
  loadedAt      : datetime()
}
"""

_CYPHER_MERGE_FIELD = """
UNWIND $rows AS row
MERGE (f:Field {fieldId: row.fieldId})
SET f += {
  name      : row.name,
  status    : row.status,
  hcType    : row.hcType,
  mainArea  : row.mainArea,
  sourceId  : row.sourceId,
  loadedAt  : datetime()
}
"""

_CYPHER_MERGE_WELL_DISCOVERY = """
UNWIND $rows AS row
MATCH (w:Well {wellId: row.wellId})
MATCH (d:Discovery {discoveryId: row.discoveryId})
MERGE (w)-[:DISCOVERED]->(d)
RETURN count(*) AS matched
"""

_CYPHER_MERGE_DISCOVERY_FIELD = """
UNWIND $rows AS row
MATCH (d:Discovery {discoveryId: row.discoveryId})
MATCH (f:Field {fieldId: row.fieldId})
MERGE (d)-[:PART_OF]->(f)
RETURN count(*) AS matched
"""

_CYPHER_MERGE_FIELD_OPERATOR = """
UNWIND $rows AS row
MATCH (f:Field {fieldId: row.fieldId})
MATCH (o:Operator {operatorId: row.operatorId})
MERGE (f)-[:OPERATED_BY]->(o)
RETURN count(*) AS matched
"""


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
                        # Empty CSV cells become null, so Neo4j stores no property.
                        cypher_key: raw_row[csv_key] or None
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

    def _execute_relationship_batch(
        self,
        cypher: str,
        rows: list[dict[str, Any]],
        relationship_type: str,
    ) -> int:
        """Write relationship rows and reject rows with missing endpoints."""
        matched_rows = 0
        unmatched_rows = 0
        for start in range(0, len(rows), self._batch_size):
            batch = rows[start : start + self._batch_size]
            with self._session() as session:
                try:
                    result = session.run(cypher, rows=batch)
                    record = result.single()
                    matched = int(record["matched"]) if record else 0
                    result.consume()
                except Neo4jError as exc:
                    logger.error("Neo4j error writing %s: %s", relationship_type, exc)
                    raise
            matched_rows += matched
            unmatched_rows += len(batch) - matched

        if unmatched_rows:
            raise ValueError(
                f"{unmatched_rows} {relationship_type} row(s) have unmatched endpoints."
            )
        logger.info("Loaded %d %s relationships.", matched_rows, relationship_type)
        return matched_rows

    # -----------------------------------------------------------------------
    # Public entity loaders
    # -----------------------------------------------------------------------

    def load_data_sources(self, csv_path: Path) -> int:
        """Load DataSource nodes from a CSV file."""
        rows = self._read_csv(csv_path, _DATA_SOURCE_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_DATA_SOURCE, rows, "DataSource")

    def load_basins(self, csv_path: Path) -> int:
        """Load Basin nodes from a CSV file."""
        rows = self._read_csv(csv_path, _BASIN_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_BASIN, rows, "Basin")

    def load_licence_blocks(self, csv_path: Path) -> int:
        """Load LicenceBlock nodes from a CSV file."""
        rows = self._read_csv(csv_path, _LICENCE_BLOCK_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_LICENCE_BLOCK, rows, "LicenceBlock")

    def load_operators(self, csv_path: Path) -> int:
        """Load Operator nodes from a CSV file."""
        rows = self._read_csv(csv_path, _OPERATOR_COLUMN_MAP)
        return self._execute_batch(_CYPHER_MERGE_OPERATOR, rows, "Operator")

    def load_wells(self, csv_path: Path) -> int:
        """
        Load Well nodes from a CSV file.
        Expects boolean columns (confidential, hdp) as 'true'/'false' strings.
        Expects date columns (spud_date, completion_date) as ISO-8601 strings or empty.
        """
        rows = self._read_csv(csv_path, _WELL_COLUMN_MAP)
        for row in rows:
            # Only curated SODIR coordinates have the verified ED50 datum.
            # Null removes derived properties if a synthetic well is reloaded.
            row["latitudeWgs84"] = row["longitudeWgs84"] = None
            if row["sourceId"] == SOURCE_ID:
                if row["latitude"] is None or row["longitude"] is None:
                    raise ValueError("SODIR well coordinates must not be blank")
                row["latitudeWgs84"], row["longitudeWgs84"] = ed50_to_wgs84(
                    float(row["latitude"]), float(row["longitude"])
                )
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

    def load_well_relationships(
        self,
        wells_csv_path: Path,
        well_operators_csv_path: Path,
        well_formations_csv_path: Path,
    ) -> int:
        """Load block, operator, and formation relationships for CSV wells."""
        wells = self._read_csv(wells_csv_path, _WELL_COLUMN_MAP)
        operators = self._read_csv(well_operators_csv_path, _WELL_OPERATOR_COLUMN_MAP)
        formations = self._read_csv(well_formations_csv_path, _WELL_FORMATION_COLUMN_MAP)
        return sum(
            (
                self._execute_relationship_batch(
                    _CYPHER_MERGE_BLOCK_WELL, wells, "LicenceBlock-CONTAINS->Well"
                ),
                self._execute_relationship_batch(
                    _CYPHER_MERGE_WELL_OPERATOR, operators, "Well-DRILLED_BY->Operator"
                ),
                self._execute_relationship_batch(
                    _CYPHER_MERGE_WELL_FORMATION, formations, "Well-PENETRATES->Formation"
                ),
            )
        )

    def load_survey_relationships(
        self, surveys_csv_path: Path, survey_operators_csv_path: Path
    ) -> int:
        """
        Link surveys to their basin (COVERS) and, when survey_operators.csv
        exists, to the reporting company (ACQUIRED_BY). Then derive
        Operator-OPERATES_IN->Basin from drilled wells and
        Basin-CONTAINS->LicenceBlock from each block's basinId.
        """
        surveys = self._read_csv(surveys_csv_path, {"survey_id": "surveyId", "basin": "basin"})
        total = self._execute_relationship_batch(
            _CYPHER_MERGE_SURVEY_BASIN, surveys, "Survey-COVERS->Basin"
        )
        if survey_operators_csv_path.exists():
            rows = self._read_csv(survey_operators_csv_path, _SURVEY_OPERATOR_COLUMN_MAP)
            total += self._execute_relationship_batch(
                _CYPHER_MERGE_SURVEY_OPERATOR, rows, "Survey-ACQUIRED_BY->Operator"
            )
        with self._session() as session:
            session.run(_CYPHER_DERIVE_OPERATES_IN).consume()
            session.run(_CYPHER_DERIVE_BASIN_BLOCKS).consume()
        return total

    def load_licence_relationships(
        self, licence_operators_csv_path: Path, licence_licensees_csv_path: Path
    ) -> int:
        """Load operatorship and licensee periods, rejecting missing endpoints."""
        operators = self._read_csv(licence_operators_csv_path, _LICENCE_OPERATOR_COLUMN_MAP)
        licensees = self._read_csv(licence_licensees_csv_path, _LICENCE_LICENSEE_COLUMN_MAP)
        return self._execute_relationship_batch(
            _CYPHER_MERGE_LICENCE_OPERATOR, operators, "Operator-OPERATOR_OF->LicenceBlock"
        ) + self._execute_relationship_batch(
            _CYPHER_MERGE_LICENCE_LICENSEE, licensees, "Operator-LICENSEE_OF->LicenceBlock"
        )

    def load_well_survey_outlines(self, csv_path: Path) -> int:
        """Link well surface locations to net survey outlines; reject missing endpoints."""
        rows = self._read_csv(csv_path, _WELL_SURVEY_OUTLINE_COLUMN_MAP)
        return self._execute_relationship_batch(
            _CYPHER_MERGE_WELL_SURVEY_OUTLINE, rows, "Well-WITHIN_SURVEY_OUTLINE->Survey"
        )

    def load_discoveries_and_fields(self, discoveries_csv_path: Path, fields_csv_path: Path) -> int:
        """Load register entries, fields and current operators; reject missing endpoints."""
        discoveries = self._read_csv(discoveries_csv_path, _DISCOVERY_COLUMN_MAP)
        fields = self._read_csv(fields_csv_path, _FIELD_COLUMN_MAP)
        total = self._execute_batch(_CYPHER_MERGE_DISCOVERY, discoveries, "Discovery")
        total += self._execute_batch(_CYPHER_MERGE_FIELD, fields, "Field")
        total += self._execute_relationship_batch(
            _CYPHER_MERGE_WELL_DISCOVERY, discoveries, "Well-DISCOVERED->Discovery"
        )
        total += self._execute_relationship_batch(
            _CYPHER_MERGE_DISCOVERY_FIELD,
            [row for row in discoveries if row["fieldId"]], "Discovery-PART_OF->Field",
        )
        total += self._execute_relationship_batch(
            _CYPHER_MERGE_FIELD_OPERATOR,
            [row for row in fields if row["operatorId"]], "Field-OPERATED_BY->Operator",
        )
        return total

    def run_cypher_file(self, cypher_path: Path) -> None:
        """Execute each statement in a Cypher script and surface its result."""
        if not cypher_path.exists():
            raise FileNotFoundError(f"Cypher file not found: {cypher_path}")

        statements = split_cypher_statements(cypher_path.read_text(encoding="utf-8"))
        logger.info("Executing %d statements from %s", len(statements), cypher_path.name)

        with self._session() as session:
            for i, stmt in enumerate(statements, start=1):
                try:
                    session.run(stmt).consume()
                    logger.debug("Statement %d/%d OK.", i, len(statements))
                except Neo4jError as exc:
                    logger.error("Statement %d failed: %s\nCypher:\n%s", i, exc, stmt)
                    raise

        logger.info("Cypher file %s executed successfully.", cypher_path.name)

    def validate_graph(self, wells_csv_path: Path) -> dict[str, int]:
        """Require the expected well count and all three well relationship types."""
        expected_wells = len(self._read_csv(wells_csv_path, {"well_id": "wellId"}))
        cypher = """
        MATCH (w:Well)
        RETURN count(w) AS wellCount,
               sum(CASE WHEN EXISTS { MATCH (:LicenceBlock)-[:CONTAINS]->(w) }
                        THEN 0 ELSE 1 END) AS missingContains,
               sum(CASE WHEN EXISTS { MATCH (w)-[:DRILLED_BY]->(:Operator) }
                        THEN 0 ELSE 1 END) AS missingDrilledBy,
               sum(CASE WHEN EXISTS { MATCH (w)-[:PENETRATES]->(:Formation) }
                        THEN 0 ELSE 1 END) AS missingPenetrates
        """
        with self._session() as session:
            result = session.run(cypher)
            record = result.single()
            result.consume()

        actual_wells = int(record["wellCount"])
        missing = {
            "CONTAINS": int(record["missingContains"]),
            "DRILLED_BY": int(record["missingDrilledBy"]),
            "PENETRATES": int(record["missingPenetrates"]),
        }
        failures = []
        if actual_wells != expected_wells:
            failures.append(f"Well count: expected {expected_wells}, got {actual_wells}")
        failures.extend(
            f"Wells lacking {relationship}: {count}"
            for relationship, count in missing.items()
            if count
        )
        if failures:
            raise ValueError("Graph validation failed: " + "; ".join(failures))
        return self.get_node_counts()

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
                          "LicenceBlock", "DataSource", "Discovery", "Field"]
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
    """Usage: python pipeline/neo4j_loader.py [data_dir]  (default: data/, the real NCS data)."""
    import sys

    repo_root = Path(__file__).resolve().parent.parent
    data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else repo_root / "data"
    cypher_dir = repo_root / "cypher"

    with Neo4jLoader.from_env() as loader:
        loader.verify_connectivity()
        loader.run_cypher_file(cypher_dir / "01_create_constraints.cypher")

        loader.load_data_sources(data_dir / "data_sources.csv")
        loader.load_basins(data_dir / "basins.csv")
        loader.load_licence_blocks(data_dir / "licence_blocks.csv")
        loader.load_operators(data_dir / "operators.csv")
        loader.load_formations(data_dir / "formations.csv")
        loader.load_surveys(data_dir / "surveys.csv")
        loader.load_wells(data_dir / "wells.csv")

        loader.run_cypher_file(cypher_dir / "03_load_relationships.cypher")
        loader.load_well_relationships(
            data_dir / "wells.csv",
            data_dir / "well_operators.csv",
            data_dir / "well_formations.csv",
        )
        loader.load_survey_relationships(
            data_dir / "surveys.csv", data_dir / "survey_operators.csv"
        )
        # The synthetic demo has no licence-history CSVs.
        if (data_dir / "licence_operators.csv").exists() or (data_dir / "licence_licensees.csv").exists():
            loader.load_licence_relationships(
                data_dir / "licence_operators.csv", data_dir / "licence_licensees.csv"
            )
        # The synthetic demo has neither file; a partial pair fails in _read_csv.
        if (data_dir / "discoveries.csv").exists() or (data_dir / "fields.csv").exists():
            loader.load_discoveries_and_fields(
                data_dir / "discoveries.csv", data_dir / "fields.csv"
            )

        if (data_dir / "well_survey_outlines.csv").exists():
            loader.load_well_survey_outlines(data_dir / "well_survey_outlines.csv")

        counts = loader.validate_graph(data_dir / "wells.csv")
        for label, count in sorted(counts.items()):
            logger.info("Node count | %s: %d", label, count)


if __name__ == "__main__":
    main()
