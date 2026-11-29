// =============================================================================
// GeoKnowledgeGraph — 03_load_relationships.cypher
// =============================================================================
// Purpose  : Create all edges between nodes loaded in 02_load_nodes.cypher.
//            Uses MATCH + MERGE pattern: MATCH guarantees both endpoints exist
//            before the edge is written; MERGE on the relationship prevents
//            duplicate edges on re-run.
//
// Run order: Execute AFTER 02_load_nodes.cypher.
//
// Pattern  : All relationship MERGE blocks follow this structure:
//              MATCH  (a:Label {id: 'value'})
//              MATCH  (b:Label {id: 'value'})
//              MERGE  (a)-[:REL_TYPE {key_props}]->(b)
//              ON CREATE SET rel.createdAt = datetime()
//              ON MATCH  SET rel.updatedAt = datetime();
//
//            ON CREATE / ON MATCH timestamps support incremental load auditing,
//            which mirrors the metadata-driven pipeline approach in the JD.
//
// JD mapping: Demonstrates graph data modelling, relationship-property design,
//             and idempotent write patterns.  The petrophysical properties on
//             PENETRATES (netPayM, shows, fluidType) and the JV stake on
//             JV_PARTNER_WITH demonstrate domain knowledge a geoscience data
//             engineer would be expected to model correctly.
// =============================================================================


// =============================================================================
// SECTION 1 — ADMINISTRATIVE HIERARCHY
// Basin --> LicenceBlock --> Well
// =============================================================================
// This three-level hierarchy is the backbone of any upstream data model.
// Modelling it explicitly (rather than embedding basinId as a string property
// on Well) makes traversal queries significantly simpler and more performant.
// =============================================================================

// ---------------------------------------------------------------------------
// 1a. Basin CONTAINS LicenceBlock
// ---------------------------------------------------------------------------

MATCH (b:Basin      {basinId: 'CNS-UK'})
MATCH (lb:LicenceBlock {blockId: 'UKCS-30-6'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();

MATCH (b:Basin      {basinId: 'CNS-UK'})
MATCH (lb:LicenceBlock {blockId: 'UKCS-21-1'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();

MATCH (b:Basin      {basinId: 'BAR-NOR'})
MATCH (lb:LicenceBlock {blockId: 'NCS-7120-1'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();

MATCH (b:Basin      {basinId: 'CAM-BRA'})
MATCH (lb:LicenceBlock {blockId: 'BM-C-41'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();

MATCH (b:Basin      {basinId: 'PER-USA'})
MATCH (lb:LicenceBlock {blockId: 'PER-MIDLAND-A'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();

MATCH (b:Basin      {basinId: 'ORA-NAM'})
MATCH (lb:LicenceBlock {blockId: 'ORA-2B'})
MERGE (b)-[r:CONTAINS]->(lb)
ON CREATE SET r.createdAt = datetime();


// ---------------------------------------------------------------------------
// 1b. LicenceBlock CONTAINS Well
// ---------------------------------------------------------------------------
// Every well sits inside exactly one regulatory block.  This relationship
// encodes the legal drilling authority chain: the operator holds a licence
// on the block; the block sits in the basin.

// CNS-UK / Block 30/6
MATCH (lb:LicenceBlock {blockId: 'UKCS-30-6'})
MATCH (w:Well          {wellId:  'UKCS-30-6-1'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'UKCS-30-6'})
MATCH (w:Well          {wellId:  'UKCS-30-6-2'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

// CNS-UK / Block 21/1
MATCH (lb:LicenceBlock {blockId: 'UKCS-21-1'})
MATCH (w:Well          {wellId:  'UKCS-21-1-1'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'UKCS-21-1'})
MATCH (w:Well          {wellId:  'UKCS-21-1-2'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'UKCS-21-1'})
MATCH (w:Well          {wellId:  'UKCS-21-1-3'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

// Barents Sea / Block 7120/1
MATCH (lb:LicenceBlock {blockId: 'NCS-7120-1'})
MATCH (w:Well          {wellId:  'NCS-7120-1-1'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'NCS-7120-1'})
MATCH (w:Well          {wellId:  'NCS-7120-1-2'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'NCS-7120-1'})
MATCH (w:Well          {wellId:  'NCS-7120-1-3'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

// Campos Basin / Block BM-C-41
MATCH (lb:LicenceBlock {blockId: 'BM-C-41'})
MATCH (w:Well          {wellId:  'BRA-BMC41-1'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'BM-C-41'})
MATCH (w:Well          {wellId:  'BRA-BMC41-2'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'BM-C-41'})
MATCH (w:Well          {wellId:  'BRA-BMC41-3'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

// Permian Basin
MATCH (lb:LicenceBlock {blockId: 'PER-MIDLAND-A'})
MATCH (w:Well          {wellId:  'USA-PER-WC-001'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'PER-MIDLAND-A'})
MATCH (w:Well          {wellId:  'USA-PER-WC-002'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

// Orange Basin / Block 2B
MATCH (lb:LicenceBlock {blockId: 'ORA-2B'})
MATCH (w:Well          {wellId:  'NAM-ORA-2B-1'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (lb:LicenceBlock {blockId: 'ORA-2B'})
MATCH (w:Well          {wellId:  'NAM-ORA-2B-2'})
MERGE (lb)-[r:CONTAINS]->(w)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// SECTION 2 — WELL DRILLED BY OPERATOR
// (w:Well)-[:DRILLED_BY {role, stakePct}]->(o:Operator)
// =============================================================================
// stakePct captures the operator's working interest at time of drilling.
// role distinguishes operator from non-operator partner (for JV wells).
// This replaces the string property `operator` on Well nodes — no redundancy.
// =============================================================================

// CNS-UK wells — Shell operated the Forties field from discovery
MATCH (w:Well     {wellId:     'UKCS-30-6-1'})
MATCH (o:Operator {operatorId: 'SHELL'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'UKCS-30-6-2'})
MATCH (o:Operator {operatorId: 'SHELL'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Buchan wells — Harbour Energy (absorbed the original operator)
MATCH (w:Well     {wellId:     'UKCS-21-1-1'})
MATCH (o:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Ithaca Energy holds the other 50% interest in Buchan
MATCH (w:Well     {wellId:     'UKCS-21-1-1'})
MATCH (o:Operator {operatorId: 'ITHACA-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'UKCS-21-1-2'})
MATCH (o:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'UKCS-21-1-2'})
MATCH (o:Operator {operatorId: 'ITHACA-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'UKCS-21-1-3'})
MATCH (o:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'UKCS-21-1-3'})
MATCH (o:Operator {operatorId: 'ITHACA-ENERGY'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Barents Sea wells — Equinor operated Snohvit; TotalEnergies holds JV stake
MATCH (w:Well     {wellId:     'NCS-7120-1-1'})
MATCH (o:Operator {operatorId: 'EQUINOR'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 36.79}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NCS-7120-1-1'})
MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 18.4}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NCS-7120-1-2'})
MATCH (o:Operator {operatorId: 'EQUINOR'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 36.79}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NCS-7120-1-3'})
MATCH (o:Operator {operatorId: 'EQUINOR'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 65.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Campos Basin wells — Petrobras sole operator on Roncador
MATCH (w:Well     {wellId:     'BRA-BMC41-1'})
MATCH (o:Operator {operatorId: 'PETROBRAS'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'BRA-BMC41-2'})
MATCH (o:Operator {operatorId: 'PETROBRAS'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'BRA-BMC41-3'})
MATCH (o:Operator {operatorId: 'PETROBRAS'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 75.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Permian Basin wells — Pioneer sole operator
MATCH (w:Well     {wellId:     'USA-PER-WC-001'})
MATCH (o:Operator {operatorId: 'PIONEER-NAT'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'USA-PER-WC-002'})
MATCH (o:Operator {operatorId: 'PIONEER-NAT'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Orange Basin wells — TotalEnergies operator; NAMCOR carried interest
MATCH (w:Well     {wellId:     'NAM-ORA-2B-1'})
MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 40.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NAM-ORA-2B-1'})
MATCH (o:Operator {operatorId: 'NAMCOR'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 10.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NAM-ORA-2B-2'})
MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MERGE (w)-[r:DRILLED_BY {role: 'operator', stakePct: 40.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (w:Well     {wellId:     'NAM-ORA-2B-2'})
MATCH (o:Operator {operatorId: 'NAMCOR'})
MERGE (w)-[r:DRILLED_BY {role: 'non-operator', stakePct: 10.0}]->(o)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// SECTION 3 — SURVEY ACQUIRED BY OPERATOR
// (s:Survey)-[:ACQUIRED_BY {role, stakePct}]->(o:Operator)
// =============================================================================

MATCH (s:Survey   {surveyId:   'SRV-CNS-3D-1994-SHELL'})
MATCH (o:Operator {operatorId: 'SHELL'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// Harbour Energy commissioned the 4D time-lapse over the Buchan reservoir.
// Ithaca holds a participation interest in the survey licence.
MATCH (s:Survey   {surveyId:   'SRV-CNS-4D-2018-HARBOUR'})
MATCH (o:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-CNS-4D-2018-HARBOUR'})
MATCH (o:Operator {operatorId: 'ITHACA-ENERGY'})
MERGE (s)-[r:ACQUIRED_BY {role: 'non-operator', stakePct: 50.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-BAR-3D-2010-EQUINOR'})
MATCH (o:Operator {operatorId: 'EQUINOR'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 36.79}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-BAR-3D-2010-EQUINOR'})
MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MERGE (s)-[r:ACQUIRED_BY {role: 'non-operator', stakePct: 18.4}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-CAM-3D-2001-PBR'})
MATCH (o:Operator {operatorId: 'PETROBRAS'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-PER-2D-2009-PXD'})
MATCH (o:Operator {operatorId: 'PIONEER-NAT'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 100.0}]->(o)
ON CREATE SET r.createdAt = datetime();

// TotalEnergies acquired the Orange Basin 3D in advance of the Venus drill.
// NAMCOR holds a state carry on the survey costs.
MATCH (s:Survey   {surveyId:   'SRV-ORA-3D-2019-TOT'})
MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MERGE (s)-[r:ACQUIRED_BY {role: 'operator', stakePct: 40.0}]->(o)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey   {surveyId:   'SRV-ORA-3D-2019-TOT'})
MATCH (o:Operator {operatorId: 'NAMCOR'})
MERGE (s)-[r:ACQUIRED_BY {role: 'non-operator', stakePct: 10.0}]->(o)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// SECTION 4 — SURVEY COVERS BASIN
// (s:Survey)-[:COVERS]->(b:Basin)
// =============================================================================

MATCH (s:Survey {surveyId: 'SRV-CNS-3D-1994-SHELL'})
MATCH (b:Basin  {basinId:  'CNS-UK'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CNS-4D-2018-HARBOUR'})
MATCH (b:Basin  {basinId:  'CNS-UK'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-BAR-3D-2010-EQUINOR'})
MATCH (b:Basin  {basinId:  'BAR-NOR'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CAM-3D-2001-PBR'})
MATCH (b:Basin  {basinId:  'CAM-BRA'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-PER-2D-2009-PXD'})
MATCH (b:Basin  {basinId:  'PER-USA'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-ORA-3D-2019-TOT'})
MATCH (b:Basin  {basinId:  'ORA-NAM'})
MERGE (s)-[r:COVERS]->(b)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// SECTION 5 — SURVEY NEAR WELL  (spatial proximity)
// (s:Survey)-[:NEAR_WELL {distanceKm}]->(w:Well)
// =============================================================================
// In a production graph this would be computed dynamically using Neo4j Spatial
// point() types and the distance() function.  For this portfolio graph the
// distances are pre-computed from the lat/lon coordinates in the node data.
// The comment below shows what the production Cypher would look like.
//
// Production equivalent (requires POINT index on w.location):
//   MATCH (s:Survey), (w:Well)
//   WHERE point.distance(s.centroid, w.location) < 50000   -- 50 km in metres
//   MERGE (s)-[:NEAR_WELL {distanceKm: round(
//       point.distance(s.centroid, w.location) / 1000, 2
//   )}]->(w)
// =============================================================================

// CNS 3D 1994 survey footprint covers the Forties area; 30/6-1 and 30/6-2
// are within the survey boundary.  Buchan wells are ~180 km north.
MATCH (s:Survey {surveyId: 'SRV-CNS-3D-1994-SHELL'})
MATCH (w:Well   {wellId:   'UKCS-30-6-1'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 4.2}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CNS-3D-1994-SHELL'})
MATCH (w:Well   {wellId:   'UKCS-30-6-2'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 1.8}]->(w)
ON CREATE SET r.createdAt = datetime();

// Buchan 4D survey is tightly focussed on the Buchan reservoir; all three
// 21/1 wells are within the survey footprint.
MATCH (s:Survey {surveyId: 'SRV-CNS-4D-2018-HARBOUR'})
MATCH (w:Well   {wellId:   'UKCS-21-1-1'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 3.1}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CNS-4D-2018-HARBOUR'})
MATCH (w:Well   {wellId:   'UKCS-21-1-2'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 2.4}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CNS-4D-2018-HARBOUR'})
MATCH (w:Well   {wellId:   'UKCS-21-1-3'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 0.8}]->(w)
ON CREATE SET r.createdAt = datetime();

// Snohvit 3D covers all three Barents Sea wells.
MATCH (s:Survey {surveyId: 'SRV-BAR-3D-2010-EQUINOR'})
MATCH (w:Well   {wellId:   'NCS-7120-1-1'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 8.5}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-BAR-3D-2010-EQUINOR'})
MATCH (w:Well   {wellId:   'NCS-7120-1-2'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 7.9}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-BAR-3D-2010-EQUINOR'})
MATCH (w:Well   {wellId:   'NCS-7120-1-3'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 43.2}]->(w)
ON CREATE SET r.createdAt = datetime();

// Roncador 3D survey covers all Campos wells.
MATCH (s:Survey {surveyId: 'SRV-CAM-3D-2001-PBR'})
MATCH (w:Well   {wellId:   'BRA-BMC41-1'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 5.6}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CAM-3D-2001-PBR'})
MATCH (w:Well   {wellId:   'BRA-BMC41-2'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 4.1}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-CAM-3D-2001-PBR'})
MATCH (w:Well   {wellId:   'BRA-BMC41-3'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 6.3}]->(w)
ON CREATE SET r.createdAt = datetime();

// Midland 2D regional grid covers both Permian wells.
MATCH (s:Survey {surveyId: 'SRV-PER-2D-2009-PXD'})
MATCH (w:Well   {wellId:   'USA-PER-WC-001'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 2.9}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-PER-2D-2009-PXD'})
MATCH (w:Well   {wellId:   'USA-PER-WC-002'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 1.2}]->(w)
ON CREATE SET r.createdAt = datetime();

// Orange Basin 3D — acquired to de-risk the Venus drill location.
MATCH (s:Survey {surveyId: 'SRV-ORA-3D-2019-TOT'})
MATCH (w:Well   {wellId:   'NAM-ORA-2B-1'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 12.4}]->(w)
ON CREATE SET r.createdAt = datetime();

MATCH (s:Survey {surveyId: 'SRV-ORA-3D-2019-TOT'})
MATCH (w:Well   {wellId:   'NAM-ORA-2B-2'})
MERGE (s)-[r:NEAR_WELL {distanceKm: 14.1}]->(w)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// SECTION 6 — WELL PENETRATES FORMATION
// (w:Well)-[:PENETRATES {topDepth_m, baseDepth_m, netPayM, shows, fluidType}]->(f:Formation)
// =============================================================================
// This is the most data-rich relationship in the graph.  Properties capture
// the petrophysical intersection between a specific wellbore and a formation:
//
//   topDepth_m  : measured depth at which the well entered the formation top
//   baseDepth_m : measured depth at which the well exited the formation base
//   netPayM     : net reservoir pay thickness (reservoir-quality rock only)
//   shows       : qualitative mud-log observation (none / gas / oil / condensate)
//   fluidType   : tested fluid type if DST / MDT was run
//   swc         : connate water saturation (fraction, 0-1) from log analysis
// =============================================================================

// --- CNS wells vs Chalk Group (regional seal / fractured reservoir) ---
MATCH (w:Well      {wellId:      'UKCS-30-6-1'})
MATCH (f:Formation {formationId: 'FM-CHALK-GRP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2010.0, baseDepth_m: 2480.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'UKCS-30-6-2'})
MATCH (f:Formation {formationId: 'FM-CHALK-GRP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2015.0, baseDepth_m: 2490.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

// --- CNS wells vs Brent Group (primary reservoir) ---
MATCH (w:Well      {wellId:      'UKCS-21-1-1'})
MATCH (f:Formation {formationId: 'FM-BRENT-GRP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2540.0, baseDepth_m: 3080.0}]->(f)
ON CREATE SET
  r.netPayM    = 42.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.18,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'UKCS-21-1-2'})
MATCH (f:Formation {formationId: 'FM-BRENT-GRP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2560.0, baseDepth_m: 3090.0}]->(f)
ON CREATE SET
  r.netPayM    = 38.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.21,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'UKCS-21-1-3'})
MATCH (f:Formation {formationId: 'FM-BRENT-GRP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2530.0, baseDepth_m: 3070.0}]->(f)
ON CREATE SET
  r.netPayM    = 55.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.16,
  r.createdAt  = datetime();

// --- CNS wells vs Kimmeridge Clay (source rock; not reservoir) ---
MATCH (w:Well      {wellId:      'UKCS-21-1-1'})
MATCH (f:Formation {formationId: 'FM-KCF'})
MERGE (w)-[r:PENETRATES {topDepth_m: 3080.0, baseDepth_m: 3420.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'gas',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'UKCS-21-1-2'})
MATCH (f:Formation {formationId: 'FM-KCF'})
MERGE (w)-[r:PENETRATES {topDepth_m: 3095.0, baseDepth_m: 3440.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'gas',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

// --- Barents Sea wells vs Åre Formation ---
MATCH (w:Well      {wellId:      'NCS-7120-1-1'})
MATCH (f:Formation {formationId: 'FM-AARE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2210.0, baseDepth_m: 2870.0}]->(f)
ON CREATE SET
  r.netPayM    = 98.0,
  r.shows      = 'gas',
  r.fluidType  = 'gas',
  r.swc        = 0.12,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'NCS-7120-1-2'})
MATCH (f:Formation {formationId: 'FM-AARE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2225.0, baseDepth_m: 2880.0}]->(f)
ON CREATE SET
  r.netPayM    = 88.0,
  r.shows      = 'gas',
  r.fluidType  = 'gas',
  r.swc        = 0.14,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'NCS-7120-1-3'})
MATCH (f:Formation {formationId: 'FM-AARE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 1940.0, baseDepth_m: 2020.0}]->(f)
ON CREATE SET
  r.netPayM    = 12.0,
  r.shows      = 'gas',
  r.fluidType  = 'gas',
  r.swc        = 0.28,
  r.createdAt  = datetime();

// --- Barents Sea wells vs Hekkingen Formation (source rock) ---
MATCH (w:Well      {wellId:      'NCS-7120-1-1'})
MATCH (f:Formation {formationId: 'FM-HEKKINGEN'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2870.0, baseDepth_m: 3210.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

// --- Campos wells vs Macaé Formation (post-salt carbonate reservoir) ---
MATCH (w:Well      {wellId:      'BRA-BMC41-1'})
MATCH (f:Formation {formationId: 'FM-MACAE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 3820.0, baseDepth_m: 4550.0}]->(f)
ON CREATE SET
  r.netPayM    = 35.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.24,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'BRA-BMC41-2'})
MATCH (f:Formation {formationId: 'FM-MACAE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 3840.0, baseDepth_m: 4570.0}]->(f)
ON CREATE SET
  r.netPayM    = 28.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.26,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'BRA-BMC41-3'})
MATCH (f:Formation {formationId: 'FM-MACAE'})
MERGE (w)-[r:PENETRATES {topDepth_m: 3810.0, baseDepth_m: 4540.0}]->(f)
ON CREATE SET
  r.netPayM    = 41.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.21,
  r.createdAt  = datetime();

// --- Campos wells vs Aptian Salt (regional seal) ---
MATCH (w:Well      {wellId:      'BRA-BMC41-1'})
MATCH (f:Formation {formationId: 'FM-APTIAN-SALT'})
MERGE (w)-[r:PENETRATES {topDepth_m: 4590.0, baseDepth_m: 5060.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'BRA-BMC41-2'})
MATCH (f:Formation {formationId: 'FM-APTIAN-SALT'})
MERGE (w)-[r:PENETRATES {topDepth_m: 4610.0, baseDepth_m: 5090.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();

// --- Campos wells vs Barra Velha (pre-salt microbialite) ---
MATCH (w:Well      {wellId:      'BRA-BMC41-1'})
MATCH (f:Formation {formationId: 'FM-BARRA-VELHA'})
MERGE (w)-[r:PENETRATES {topDepth_m: 5095.0, baseDepth_m: 5240.0}]->(f)
ON CREATE SET
  r.netPayM    = 68.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.19,
  r.createdAt  = datetime();

// --- Permian wells vs Wolfcamp Shale ---
MATCH (w:Well      {wellId:      'USA-PER-WC-001'})
MATCH (f:Formation {formationId: 'FM-WOLFCAMP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2050.0, baseDepth_m: 3180.0}]->(f)
ON CREATE SET
  r.netPayM    = 210.0,
  r.shows      = 'oil',
  r.fluidType  = 'tight_oil',
  r.swc        = 0.35,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'USA-PER-WC-002'})
MATCH (f:Formation {formationId: 'FM-WOLFCAMP'})
MERGE (w)-[r:PENETRATES {topDepth_m: 2040.0, baseDepth_m: 3170.0}]->(f)
ON CREATE SET
  r.netPayM    = 245.0,
  r.shows      = 'oil',
  r.fluidType  = 'tight_oil',
  r.swc        = 0.33,
  r.createdAt  = datetime();

// --- Orange Basin wells vs Springbok Formation ---
MATCH (w:Well      {wellId:      'NAM-ORA-2B-1'})
MATCH (f:Formation {formationId: 'FM-SPRINGBOK'})
MERGE (w)-[r:PENETRATES {topDepth_m: 4230.0, baseDepth_m: 4980.0}]->(f)
ON CREATE SET
  r.netPayM    = 150.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.11,
  r.createdAt  = datetime();

MATCH (w:Well      {wellId:      'NAM-ORA-2B-2'})
MATCH (f:Formation {formationId: 'FM-SPRINGBOK'})
MERGE (w)-[r:PENETRATES {topDepth_m: 4240.0, baseDepth_m: 4995.0}]->(f)
ON CREATE SET
  r.netPayM    = 162.0,
  r.shows      = 'oil',
  r.fluidType  = 'oil',
  r.swc        = 0.10,
  r.createdAt  = datetime();

// --- Orange Basin wells vs Aptian Salt (also present in South Atlantic) ---
MATCH (w:Well      {wellId:      'NAM-ORA-2B-1'})
MATCH (f:Formation {formationId: 'FM-APTIAN-SALT'})
MERGE (w)-[r:PENETRATES {topDepth_m: 5010.0, baseDepth_m: 5380.0}]->(f)
ON CREATE SET
  r.netPayM    = 0.0,
  r.shows      = 'none',
  r.fluidType  = null,
  r.swc        = null,
  r.createdAt  = datetime();


// =============================================================================
// SECTION 7 — FORMATION STRATIGRAPHY
// (f1:Formation)-[:OVERLIES]->(f2:Formation)
// =============================================================================
// Directed from younger (shallower) to older (deeper) formation.
// Enables reconstruction of a full stratigraphic column for a basin and
// supports queries like "what is the seal for formation X?"
// =============================================================================

// North Sea stratigraphic column (top to base):
//   Chalk Group -> Kimmeridge Clay -> Brent Group
MATCH (f_above:Formation {formationId: 'FM-CHALK-GRP'})
MATCH (f_below:Formation {formationId: 'FM-KCF'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'CNS-UK', r.createdAt = datetime();

MATCH (f_above:Formation {formationId: 'FM-KCF'})
MATCH (f_below:Formation {formationId: 'FM-BRENT-GRP'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'CNS-UK', r.createdAt = datetime();

// Barents Sea column:
//   Hekkingen Formation -> Åre Formation
MATCH (f_above:Formation {formationId: 'FM-HEKKINGEN'})
MATCH (f_below:Formation {formationId: 'FM-AARE'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'BAR-NOR', r.createdAt = datetime();

// South Atlantic passive margin column (Campos and Orange share this):
//   Macaé -> Aptian Salt -> Barra Velha
MATCH (f_above:Formation {formationId: 'FM-MACAE'})
MATCH (f_below:Formation {formationId: 'FM-APTIAN-SALT'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'CAM-BRA,ORA-NAM', r.createdAt = datetime();

MATCH (f_above:Formation {formationId: 'FM-APTIAN-SALT'})
MATCH (f_below:Formation {formationId: 'FM-BARRA-VELHA'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'CAM-BRA', r.createdAt = datetime();

// Orange Basin column: Springbok -> Aptian Salt
MATCH (f_above:Formation {formationId: 'FM-SPRINGBOK'})
MATCH (f_below:Formation {formationId: 'FM-APTIAN-SALT'})
MERGE (f_above)-[r:OVERLIES]->(f_below)
ON CREATE SET r.basinContext = 'ORA-NAM', r.createdAt = datetime();


// =============================================================================
// SECTION 8 — OPERATOR OPERATES IN BASIN
// (o:Operator)-[:OPERATES_IN {since, acreageKm2, primaryRole}]->(b:Basin)
// =============================================================================
// primaryRole: operator / non-operator / data-licensor
// since: year of first acreage entry in that basin
// =============================================================================

MATCH (o:Operator {operatorId: 'SHELL'})
MATCH (b:Basin    {basinId:    'CNS-UK'})
MERGE (o)-[r:OPERATES_IN {since: 1964, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 2100.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'HARBOUR-ENERGY'})
MATCH (b:Basin    {basinId:    'CNS-UK'})
MERGE (o)-[r:OPERATES_IN {since: 2021, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 850.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'ITHACA-ENERGY'})
MATCH (b:Basin    {basinId:    'CNS-UK'})
MERGE (o)-[r:OPERATES_IN {since: 2018, primaryRole: 'non-operator'}]->(b)
ON CREATE SET r.acreageKm2 = 420.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'EQUINOR'})
MATCH (b:Basin    {basinId:    'BAR-NOR'})
MERGE (o)-[r:OPERATES_IN {since: 1980, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 18000.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MATCH (b:Basin    {basinId:    'BAR-NOR'})
MERGE (o)-[r:OPERATES_IN {since: 1989, primaryRole: 'non-operator'}]->(b)
ON CREATE SET r.acreageKm2 = 5200.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'PETROBRAS'})
MATCH (b:Basin    {basinId:    'CAM-BRA'})
MERGE (o)-[r:OPERATES_IN {since: 1976, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 25000.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'PIONEER-NAT'})
MATCH (b:Basin    {basinId:    'PER-USA'})
MERGE (o)-[r:OPERATES_IN {since: 1997, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 3400.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'TOTALENERGIES'})
MATCH (b:Basin    {basinId:    'ORA-NAM'})
MERGE (o)-[r:OPERATES_IN {since: 2014, primaryRole: 'operator'}]->(b)
ON CREATE SET r.acreageKm2 = 8000.0, r.createdAt = datetime();

MATCH (o:Operator {operatorId: 'NAMCOR'})
MATCH (b:Basin    {basinId:    'ORA-NAM'})
MERGE (o)-[r:OPERATES_IN {since: 2014, primaryRole: 'non-operator'}]->(b)
ON CREATE SET r.acreageKm2 = 8000.0, r.createdAt = datetime();


// =============================================================================
// SECTION 9 — OPERATOR JV PARTNERSHIPS
// (o1:Operator)-[:JV_PARTNER_WITH {project, stakePct, basinId}]->(o2:Operator)
// =============================================================================
// Bidirectional in intent but stored as directed for consistent traversal.
// All JV_PARTNER_WITH relationships are created in both directions so that
// shortest-path queries work correctly regardless of traversal start point.
// =============================================================================

// Harbour Energy / Ithaca Energy — Buchan JV (CNS-UK)
MATCH (o1:Operator {operatorId: 'HARBOUR-ENERGY'})
MATCH (o2:Operator {operatorId: 'ITHACA-ENERGY'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Buchan Redevelopment', basinId: 'CNS-UK'}]->(o2)
ON CREATE SET r.stakePct = 50.0, r.since = 2021, r.createdAt = datetime();

MATCH (o1:Operator {operatorId: 'ITHACA-ENERGY'})
MATCH (o2:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Buchan Redevelopment', basinId: 'CNS-UK'}]->(o2)
ON CREATE SET r.stakePct = 50.0, r.since = 2021, r.createdAt = datetime();

// Equinor / TotalEnergies — Snohvit LNG (Barents Sea)
MATCH (o1:Operator {operatorId: 'EQUINOR'})
MATCH (o2:Operator {operatorId: 'TOTALENERGIES'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Snohvit LNG', basinId: 'BAR-NOR'}]->(o2)
ON CREATE SET r.stakePct = 36.79, r.since = 2007, r.createdAt = datetime();

MATCH (o1:Operator {operatorId: 'TOTALENERGIES'})
MATCH (o2:Operator {operatorId: 'EQUINOR'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Snohvit LNG', basinId: 'BAR-NOR'}]->(o2)
ON CREATE SET r.stakePct = 18.4, r.since = 2007, r.createdAt = datetime();

// TotalEnergies / NAMCOR — Venus exploration (Orange Basin)
MATCH (o1:Operator {operatorId: 'TOTALENERGIES'})
MATCH (o2:Operator {operatorId: 'NAMCOR'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Venus Block 2B', basinId: 'ORA-NAM'}]->(o2)
ON CREATE SET r.stakePct = 40.0, r.since = 2014, r.createdAt = datetime();

MATCH (o1:Operator {operatorId: 'NAMCOR'})
MATCH (o2:Operator {operatorId: 'TOTALENERGIES'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'Venus Block 2B', basinId: 'ORA-NAM'}]->(o2)
ON CREATE SET r.stakePct = 10.0, r.since = 2014, r.createdAt = datetime();

// Shell / Harbour Energy — historical CNS data-sharing agreement
// (demonstrates multi-hop network connectivity for path queries)
MATCH (o1:Operator {operatorId: 'SHELL'})
MATCH (o2:Operator {operatorId: 'HARBOUR-ENERGY'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'CNS Data Alliance', basinId: 'CNS-UK'}]->(o2)
ON CREATE SET r.stakePct = null, r.since = 2019, r.createdAt = datetime();

MATCH (o1:Operator {operatorId: 'HARBOUR-ENERGY'})
MATCH (o2:Operator {operatorId: 'SHELL'})
MERGE (o1)-[r:JV_PARTNER_WITH {project: 'CNS Data Alliance', basinId: 'CNS-UK'}]->(o2)
ON CREATE SET r.stakePct = null, r.since = 2019, r.createdAt = datetime();


// =============================================================================
// SECTION 10 — WELL SPATIAL PROXIMITY
// (w1:Well)-[:NEAR_WELL {distanceKm}]->(w2:Well)
// =============================================================================
// Captures well-to-well proximity within a basin.  Useful for identifying
// potential step-out targets and well interference risks.
// Only intra-basin pairs are loaded here; cross-basin proximity is meaningless.
// Stored as directed pairs (w1 -> w2) where w1.wellId < w2.wellId to avoid
// storing duplicate reverse edges — the analytical query script uses
// MATCH (w1)-[:NEAR_WELL]-(w2) (undirected) to traverse both ways.
// =============================================================================

// CNS Forties pair (30/6-1 and 30/6-2 are ~3.5 km apart on the same structure)
MATCH (w1:Well {wellId: 'UKCS-30-6-1'})
MATCH (w2:Well {wellId: 'UKCS-30-6-2'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 3.5}]->(w2)
ON CREATE SET r.createdAt = datetime();

// CNS Buchan cluster (three wells on the same reservoir anticline)
MATCH (w1:Well {wellId: 'UKCS-21-1-1'})
MATCH (w2:Well {wellId: 'UKCS-21-1-2'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 1.8}]->(w2)
ON CREATE SET r.createdAt = datetime();

MATCH (w1:Well {wellId: 'UKCS-21-1-1'})
MATCH (w2:Well {wellId: 'UKCS-21-1-3'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 2.4}]->(w2)
ON CREATE SET r.createdAt = datetime();

MATCH (w1:Well {wellId: 'UKCS-21-1-2'})
MATCH (w2:Well {wellId: 'UKCS-21-1-3'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 1.1}]->(w2)
ON CREATE SET r.createdAt = datetime();

// Barents Sea Snohvit cluster
MATCH (w1:Well {wellId: 'NCS-7120-1-1'})
MATCH (w2:Well {wellId: 'NCS-7120-1-2'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 2.6}]->(w2)
ON CREATE SET r.createdAt = datetime();

// Alta exploration well is ~40 km from Snohvit; still within the 50 km threshold
MATCH (w1:Well {wellId: 'NCS-7120-1-1'})
MATCH (w2:Well {wellId: 'NCS-7120-1-3'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 43.8}]->(w2)
ON CREATE SET r.createdAt = datetime();

// Campos Roncador cluster
MATCH (w1:Well {wellId: 'BRA-BMC41-1'})
MATCH (w2:Well {wellId: 'BRA-BMC41-2'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 2.8}]->(w2)
ON CREATE SET r.createdAt = datetime();

MATCH (w1:Well {wellId: 'BRA-BMC41-1'})
MATCH (w2:Well {wellId: 'BRA-BMC41-3'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 1.6}]->(w2)
ON CREATE SET r.createdAt = datetime();

// Permian pair
MATCH (w1:Well {wellId: 'USA-PER-WC-001'})
MATCH (w2:Well {wellId: 'USA-PER-WC-002'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 1.9}]->(w2)
ON CREATE SET r.createdAt = datetime();

// Orange Basin Venus pair
MATCH (w1:Well {wellId: 'NAM-ORA-2B-1'})
MATCH (w2:Well {wellId: 'NAM-ORA-2B-2'})
MERGE (w1)-[r:NEAR_WELL {distanceKm: 2.7}]->(w2)
ON CREATE SET r.createdAt = datetime();


// =============================================================================
// End of 03_load_relationships.cypher
// Run 04_analytical_queries.cypher to validate the graph with domain queries.
// =============================================================================
