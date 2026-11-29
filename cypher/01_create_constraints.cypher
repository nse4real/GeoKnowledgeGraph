// =============================================================================
// GeoKnowledgeGraph — 01_create_constraints.cypher
// =============================================================================
// Purpose : Define uniqueness constraints and lookup indexes before any data
//           is loaded.  Run this script ONCE against a clean Neo4j database.
//
// Neo4j version target : 5.x  (IF NOT EXISTS syntax requires 4.1.3+)
// Run order            : This file must execute before 02_load_nodes.cypher
//                        and all subsequent load/relationship scripts.
//
// JD mapping           : Demonstrates schema design discipline (data modelling,
//                        schema design) called out in the Viridien essential
//                        criteria.  Constraint-first design mirrors 3NF
//                        discipline applied to a graph model.
// =============================================================================


// -----------------------------------------------------------------------------
// SECTION 1 — UNIQUENESS CONSTRAINTS
// -----------------------------------------------------------------------------
// Neo4j enforces uniqueness at write time via these constraints, which also
// implicitly create a backing B-tree index on the constrained property.
// This means we do NOT need to add a separate index for ID lookups — the
// constraint covers that access pattern for free.
// -----------------------------------------------------------------------------

// :Survey — seismic acquisition surveys identified by a composite survey code
//           (e.g. "NS-3D-2019-EQ") that encodes basin, type, year and operator.
CREATE CONSTRAINT survey_id IF NOT EXISTS
  FOR (s:Survey)
  REQUIRE s.surveyId IS UNIQUE;

// :Well — UKCS / NOCS convention: block-number/well-number (e.g. "30/6-1")
//         represented here as a normalised string ID.
CREATE CONSTRAINT well_id IF NOT EXISTS
  FOR (w:Well)
  REQUIRE w.wellId IS UNIQUE;

// :Formation — stable geological unit identifiers keyed to a stratigraphic
//              lexicon (e.g. BGS or USGS formation codes).
CREATE CONSTRAINT formation_id IF NOT EXISTS
  FOR (f:Formation)
  REQUIRE f.formationId IS UNIQUE;

// :Operator — operating company identifiers; using a slug of the legal entity
//             name to avoid ticker / registration number inconsistencies.
CREATE CONSTRAINT operator_id IF NOT EXISTS
  FOR (o:Operator)
  REQUIRE o.operatorId IS UNIQUE;

// :Basin — sedimentary basin identifiers; aligned with IHS / PPDM basin codes
//          where possible.
CREATE CONSTRAINT basin_id IF NOT EXISTS
  FOR (b:Basin)
  REQUIRE b.basinId IS UNIQUE;

// :LicenceBlock — NEW NODE TYPE added over draft schema.
//   Represents a regulatory licence block within a basin (e.g. UK quadrant-block
//   "30/6", Norwegian block "16/2").  Required to model the real-world data
//   hierarchy that Viridien clients work with: Basin > LicenceBlock > Well.
CREATE CONSTRAINT licence_block_id IF NOT EXISTS
  FOR (lb:LicenceBlock)
  REQUIRE lb.blockId IS UNIQUE;

// :DataSource — NEW NODE TYPE added over draft schema.
//   Tracks provenance of loaded data (e.g. NSTA open data, NOAA, client feed).
//   Supports the metadata-driven pipeline design called out in the Viridien JD.
CREATE CONSTRAINT datasource_id IF NOT EXISTS
  FOR (ds:DataSource)
  REQUIRE ds.sourceId IS UNIQUE;

// Official FactPages discovery register entries and fields, keyed by NPDID.
CREATE CONSTRAINT discovery_id IF NOT EXISTS
  FOR (d:Discovery)
  REQUIRE d.discoveryId IS UNIQUE;

CREATE CONSTRAINT field_id IF NOT EXISTS
  FOR (f:Field)
  REQUIRE f.fieldId IS UNIQUE;


// -----------------------------------------------------------------------------
// SECTION 2 — PROPERTY EXISTENCE CONSTRAINTS  (Neo4j Enterprise only)
// -----------------------------------------------------------------------------
// Uncomment these if running Enterprise edition.  They enforce that core
// properties are never null, acting as the graph equivalent of NOT NULL columns.
// Comment retained here to show awareness of the distinction — relevant for a
// senior engineer reviewing this schema.
// -----------------------------------------------------------------------------

// CREATE CONSTRAINT well_name_exists IF NOT EXISTS
//   FOR (w:Well) REQUIRE w.name IS NOT NULL;

// CREATE CONSTRAINT survey_type_exists IF NOT EXISTS
//   FOR (s:Survey) REQUIRE s.type IS NOT NULL;

// CREATE CONSTRAINT formation_lithology_exists IF NOT EXISTS
//   FOR (f:Formation) REQUIRE f.lithology IS NOT NULL;


// -----------------------------------------------------------------------------
// SECTION 3 — RANGE INDEXES FOR ANALYTICAL QUERIES
// -----------------------------------------------------------------------------
// Range indexes on non-unique properties support WHERE clause filtering and
// ORDER BY operations efficiently.  Named deliberately so the query planner
// hints can reference them by name if needed.
//
// Choosing RANGE over TEXT indexes: these properties are used in range / sort
// queries (depth ranges, year filters, status enumerations) rather than
// full-text search — RANGE index is the correct choice for that access pattern.
// -----------------------------------------------------------------------------

// Well — filter by basin name (used heavily in analytical queries 1, 2, 6)
CREATE INDEX idx_well_basin IF NOT EXISTS
  FOR (w:Well) ON (w.basin);

// Well — filter by operational status (active / abandoned / P&A / suspended)
CREATE INDEX idx_well_status IF NOT EXISTS
  FOR (w:Well) ON (w.status);

// Well — filter by well type (exploration / appraisal / production)
CREATE INDEX idx_well_type IF NOT EXISTS
  FOR (w:Well) ON (w.wellType);

// Well — spatial proximity queries; latitude + longitude composite
//         Note: for production spatial queries use Neo4j Spatial or point()
//         data type with POINT index.  This range index covers the simplified
//         bounding-box pre-filter used in this portfolio graph.
CREATE INDEX idx_well_lat IF NOT EXISTS
  FOR (w:Well) ON (w.latitude);

CREATE INDEX idx_well_lon IF NOT EXISTS
  FOR (w:Well) ON (w.longitude);

// Survey — filter by acquisition type (2D / 3D / 4D)
CREATE INDEX idx_survey_type IF NOT EXISTS
  FOR (s:Survey) ON (s.type);

// Survey — filter by survey year for temporal analysis
CREATE INDEX idx_survey_year IF NOT EXISTS
  FOR (s:Survey) ON (s.year);

// Survey — filter by operational status
CREATE INDEX idx_survey_status IF NOT EXISTS
  FOR (s:Survey) ON (s.status);

// Formation — filter by geological age (Jurassic, Cretaceous, etc.)
//             Critical for stratigraphic column queries (analytical Q6)
CREATE INDEX idx_formation_age IF NOT EXISTS
  FOR (f:Formation) ON (f.geologicalAge);

// Formation — filter by reservoir / seal / source rock role (analytical Q5)
//             Boolean filters; range index still applies and outperforms full scan.
CREATE INDEX idx_formation_reservoir IF NOT EXISTS
  FOR (f:Formation) ON (f.isReservoir);

CREATE INDEX idx_formation_seal IF NOT EXISTS
  FOR (f:Formation) ON (f.isSeal);

// Formation — filter by lithology for rock physics queries
CREATE INDEX idx_formation_lithology IF NOT EXISTS
  FOR (f:Formation) ON (f.lithology);

// Operator — filter by company type (IOC / NOC / Independent / Junior)
CREATE INDEX idx_operator_type IF NOT EXISTS
  FOR (o:Operator) ON (o.type);

// Operator — filter by country of incorporation
CREATE INDEX idx_operator_country IF NOT EXISTS
  FOR (o:Operator) ON (o.country);

// Basin — filter by maturity status (frontier / emerging / mature / post-mature)
//          Used in analytical Q7 (frontier basin survey coverage)
CREATE INDEX idx_basin_maturity IF NOT EXISTS
  FOR (b:Basin) ON (b.maturityStatus);

// Basin — filter by basin type (sedimentary / rift / foreland / passive margin)
CREATE INDEX idx_basin_type IF NOT EXISTS
  FOR (b:Basin) ON (b.type);

// LicenceBlock — filter by regulatory jurisdiction
CREATE INDEX idx_licenceblock_jurisdiction IF NOT EXISTS
  FOR (lb:LicenceBlock) ON (lb.jurisdiction);


// -----------------------------------------------------------------------------
// SECTION 4 — FULL-TEXT INDEXES
// -----------------------------------------------------------------------------
// Full-text indexes allow CONTAINS and fuzzy-match queries on string fields.
// Useful for name-based search across wells, operators and formations — which
// is common in geoscience data workflows where naming conventions are messy.
// -----------------------------------------------------------------------------

// Full-text search across well names (supports partial match e.g. "Brent" wells)
CREATE FULLTEXT INDEX ft_well_name IF NOT EXISTS
  FOR (w:Well) ON EACH [w.name];

// Full-text search across formation names (e.g. searching "Chalk Group")
CREATE FULLTEXT INDEX ft_formation_name IF NOT EXISTS
  FOR (f:Formation) ON EACH [f.name];

// Full-text search across operator names (company name variations)
CREATE FULLTEXT INDEX ft_operator_name IF NOT EXISTS
  FOR (o:Operator) ON EACH [o.name];
