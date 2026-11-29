// =============================================================================
// GeoKnowledgeGraph — 04_analytical_queries.cypher
// =============================================================================
// Purpose  : A library of analytical Cypher queries demonstrating the
//            value of the graph model for geoscience data intelligence.
//
//            Queries are grouped by theme:
//              A. Proximity & spatial
//              B. Stratigraphic & petrophysical
//              C. Operator network & JV analysis
//              D. Portfolio & basin-level aggregation
//              E. Graph path-finding (GDS-adjacent)
//
// Run order: Execute AFTER 03_load_relationships.cypher.
//
// JD mapping: Directly demonstrates the "complex data transformation" and
//             "analytical query" capability Viridien needs.  Queries covering
//             path-finding (Q10, Q11) show graph-specific value that a
//             relational DB cannot replicate without recursive CTEs.
//             Aggregation queries (Q4, Q7, Q9) demonstrate SQL-equivalent
//             thinking applied to a graph — relevant to Viridien's need for
//             engineers who can work across both paradigms.
// =============================================================================


// =============================================================================
// A — PROXIMITY AND SPATIAL QUERIES
// =============================================================================

// ---------------------------------------------------------------------------
// Q1 — Wells within 50 km of a given seismic survey
// ---------------------------------------------------------------------------
// Business context: before commissioning a new well, a geoscientist needs to
// know which existing wells are covered by available seismic.  This query
// answers that for any survey by name.
//
// Complexity: single-hop traversal with relationship property filter.
// Replace 'SRV-ORA-3D-2019-TOT' with any surveyId to parameterise.
// ---------------------------------------------------------------------------

MATCH (s:Survey {surveyId: 'SRV-ORA-3D-2019-TOT'})-[r:NEAR_WELL]->(w:Well)
WHERE r.distanceKm <= 50.0
RETURN
  s.name                   AS survey,
  w.name                   AS well,
  w.wellType                AS wellType,
  w.status                  AS wellStatus,
  round(r.distanceKm, 2)   AS distanceKm
ORDER BY r.distanceKm ASC;


// ---------------------------------------------------------------------------
// Q2 — Wells within 50 km of a survey that have confirmed hydrocarbon shows
// ---------------------------------------------------------------------------
// Business context: narrows Q1 to wells that actually encountered
// hydrocarbons, giving the exploration team a direct tie point between
// the seismic data and a known charge.
//
// Complexity: relationship property filter + PENETRATES join.
// ---------------------------------------------------------------------------

MATCH (s:Survey)-[near:NEAR_WELL]->(w:Well)-[p:PENETRATES]->(f:Formation)
WHERE near.distanceKm <= 50.0
  AND p.shows IN ['oil', 'gas', 'condensate']
  AND s.surveyId = 'SRV-BAR-3D-2010-EQUINOR'
RETURN
  s.name              AS survey,
  w.name              AS well,
  f.name              AS formation,
  p.shows             AS shows,
  p.netPayM           AS netPayM,
  near.distanceKm     AS distanceKm
ORDER BY p.netPayM DESC;


// ---------------------------------------------------------------------------
// Q3 — Well clusters: find all wells within 10 km of a given well
// ---------------------------------------------------------------------------
// Business context: used in field development planning — which existing
// wells could share infrastructure with a proposed new well?
//
// Complexity: undirected NEAR_WELL traversal; variable-depth optional.
// ---------------------------------------------------------------------------

MATCH (anchor:Well {wellId: 'UKCS-21-1-3'})-[r:NEAR_WELL]-(neighbour:Well)
WHERE r.distanceKm <= 10.0
RETURN
  anchor.name              AS anchorWell,
  neighbour.name           AS nearbyWell,
  neighbour.status         AS status,
  neighbour.wellType       AS wellType,
  round(r.distanceKm, 2)  AS distanceKm
ORDER BY r.distanceKm ASC;


// =============================================================================
// B — STRATIGRAPHIC AND PETROPHYSICAL QUERIES
// =============================================================================

// ---------------------------------------------------------------------------
// Q4 — Formations penetrated by more than N wells in a given basin,
//       with average net pay across all wells
// ---------------------------------------------------------------------------
// Business context: identifies the most drilled formations in a basin,
// ranked by average pay — a proxy for reservoir quality and commercial
// attractiveness.  Classic aggregation query: MATCH + GROUP BY equivalent.
//
// Complexity: multi-hop, aggregation with HAVING-equivalent filter.
// ---------------------------------------------------------------------------

MATCH (w:Well)-[p:PENETRATES]->(f:Formation)
WHERE w.basin = 'CNS-UK'
WITH
  f.name        AS formation,
  f.geologicalAge AS age,
  f.lithology   AS lithology,
  count(w)      AS wellCount,
  avg(p.netPayM) AS avgNetPayM,
  max(p.netPayM) AS maxNetPayM,
  collect(w.name) AS wellNames
WHERE wellCount >= 2
RETURN
  formation,
  age,
  lithology,
  wellCount,
  round(avgNetPayM, 1) AS avgNetPayM,
  round(maxNetPayM, 1) AS maxNetPayM,
  wellNames
ORDER BY avgNetPayM DESC;


// ---------------------------------------------------------------------------
// Q5 — Full stratigraphic column for a basin (top to base)
// ---------------------------------------------------------------------------
// Business context: reconstructs the ordered sequence of formations for a
// basin from the OVERLIES relationships.  The graph can traverse an arbitrary
// number of OVERLIES hops — equivalent to a recursive CTE in SQL but with
// simpler syntax.
//
// Complexity: variable-length path traversal (recursive).
// ---------------------------------------------------------------------------

// Find the top of the column first (no formation overlies it)
MATCH (top:Formation)
WHERE NOT ()-[:OVERLIES]->(top)
  AND EXISTS {
    MATCH (top)-[:OVERLIES*1..]->(f)
    WHERE ANY(tag IN f.domainTags WHERE tag = 'proven')
  }

// Walk down the column
MATCH path = (top)-[:OVERLIES*0..10]->(base)
WITH nodes(path) AS column
UNWIND range(0, size(column) - 1) AS i
WITH column[i] AS formation, i + 1 AS stratigraphicOrder
RETURN
  stratigraphicOrder,
  formation.name         AS formation,
  formation.geologicalAge AS age,
  formation.lithology    AS lithology,
  formation.isReservoir  AS isReservoir,
  formation.isSource     AS isSource,
  formation.isSeal       AS isSeal
ORDER BY stratigraphicOrder ASC;


// ---------------------------------------------------------------------------
// Q6 — Reservoir-quality formations intersected by active production wells
// ---------------------------------------------------------------------------
// Business context: the "active value" screen — which proven reservoirs
// are currently being produced?  Combines node property filters on both
// Well and Formation with a relationship-property filter on PENETRATES.
//
// Complexity: two-node property filter joined via a typed relationship.
// ---------------------------------------------------------------------------

MATCH (w:Well)-[p:PENETRATES]->(f:Formation)
WHERE w.status = 'active'
  AND f.isReservoir = true
  AND p.netPayM > 0.0
RETURN
  w.name            AS producingWell,
  w.basin           AS basin,
  f.name            AS reservoir,
  f.lithology       AS lithology,
  p.netPayM         AS netPayM,
  p.fluidType       AS fluidType,
  p.swc             AS swc
ORDER BY p.netPayM DESC;


// =============================================================================
// C — OPERATOR NETWORK AND JV ANALYSIS
// =============================================================================

// ---------------------------------------------------------------------------
// Q7 — Operator JV network: all direct and second-degree JV partners
//       of a given operator
// ---------------------------------------------------------------------------
// Business context: M&A screening — who is directly or indirectly connected
// to a target company via joint venture relationships?
//
// Complexity: variable-length relationship traversal (1..2 hops), filtering
// out the anchor operator from the result set.
// ---------------------------------------------------------------------------

MATCH (anchor:Operator {operatorId: 'EQUINOR'})
MATCH path = (anchor)-[:JV_PARTNER_WITH*1..2]-(partner:Operator)
WHERE partner <> anchor
WITH
  anchor,
  partner,
  length(path) AS hops,
  [r IN relationships(path) | r.project] AS projects
RETURN DISTINCT
  anchor.name   AS operator,
  partner.name  AS jvPartner,
  partner.type  AS partnerType,
  hops          AS degreesOfSeparation,
  projects      AS viaProjects
ORDER BY hops ASC, partner.name ASC;


// ---------------------------------------------------------------------------
// Q8 — All wells drilled by a given operator's JV cluster
//       (direct + one-hop JV partners)
// ---------------------------------------------------------------------------
// Business context: portfolio analysis — what is the combined drilling
// footprint of an operator network, including wells where a partner held
// working interest?  Demonstrates a traversal that a relational schema
// would need three joins to approximate.
//
// Complexity: two-hop traversal mixing JV_PARTNER_WITH and DRILLED_BY.
// ---------------------------------------------------------------------------

MATCH (anchor:Operator {operatorId: 'HARBOUR-ENERGY'})

// Option A: wells drilled directly by the anchor operator
OPTIONAL MATCH (anchor)<-[d1:DRILLED_BY]-(w1:Well)

// Option B: wells drilled by a JV partner of the anchor
OPTIONAL MATCH (anchor)-[:JV_PARTNER_WITH]-(partner:Operator)<-[d2:DRILLED_BY]-(w2:Well)

WITH
  anchor,
  collect(DISTINCT {
    well: w1.name, wellId: w1.wellId, type: w1.wellType,
    status: w1.status, drilledBy: anchor.name, via: 'direct'
  }) AS directWells,
  collect(DISTINCT {
    well: w2.name, wellId: w2.wellId, type: w2.wellType,
    status: w2.status, drilledBy: partner.name, via: 'JV partner'
  }) AS jvWells

RETURN
  anchor.name          AS operatorCluster,
  directWells          AS directDrilling,
  jvWells              AS jvPartnerDrilling,
  size(directWells)    AS directWellCount,
  size(jvWells)        AS jvWellCount;


// ---------------------------------------------------------------------------
// Q9 — Survey coverage by operator type across frontier basins
// ---------------------------------------------------------------------------
// Business context: which company types (IOC / NOC / Independent) are most
// active in frontier exploration?  Relevant for Viridien's business
// development and data licensing teams.
//
// Complexity: three-hop traversal with aggregation grouped by operator type.
// ---------------------------------------------------------------------------

MATCH (o:Operator)-[:ACQUIRED_BY]-(s:Survey)-[:COVERS]->(b:Basin)
WHERE b.maturityStatus IN ['frontier', 'emerging']
WITH
  o.type       AS operatorType,
  b.name       AS basin,
  s.type       AS surveyType,
  s.areaKm2    AS areaKm2
RETURN
  operatorType,
  basin,
  count(s)              AS surveyCount,
  sum(areaKm2)          AS totalSurveyAreaKm2,
  collect(surveyType)   AS surveyTypes
ORDER BY totalSurveyAreaKm2 DESC;


// =============================================================================
// D — PORTFOLIO AND BASIN-LEVEL AGGREGATION
// =============================================================================

// ---------------------------------------------------------------------------
// Q10 — Basin scorecard: wells, surveys, operators, and average pay per basin
// ---------------------------------------------------------------------------
// Business context: executive-level portfolio dashboard — summarises each
// basin's activity level and reservoir quality in a single result set.
//
// Complexity: four-way aggregation fan-out; uses OPTIONAL MATCH to avoid
// excluding basins with no wells or surveys.
// ---------------------------------------------------------------------------

MATCH (b:Basin)
OPTIONAL MATCH (lb:LicenceBlock)-[:CONTAINS]->(w:Well)-[:PENETRATES]->(f:Formation)
  WHERE lb.basinId = b.basinId
OPTIONAL MATCH (s:Survey)-[:COVERS]->(b)
OPTIONAL MATCH (o:Operator)-[:OPERATES_IN]->(b)
WITH
  b.name            AS basin,
  b.maturityStatus  AS maturity,
  b.country         AS country,
  count(DISTINCT w) AS wellCount,
  count(DISTINCT s) AS surveyCount,
  count(DISTINCT o) AS operatorCount,
  avg(CASE WHEN f.isReservoir THEN
    [(w2:Well)-[p:PENETRATES]->(f2:Formation)
     WHERE w2.wellId = w.wellId AND f2.formationId = f.formationId
     | p.netPayM][0]
  ELSE null END)    AS avgNetPayM
RETURN
  basin,
  country,
  maturity,
  wellCount,
  surveyCount,
  operatorCount,
  round(coalesce(avgNetPayM, 0.0), 1) AS avgNetPayM_m
ORDER BY wellCount DESC, surveyCount DESC;


// ---------------------------------------------------------------------------
// Q11 — Data provenance audit: which nodes were loaded from each source?
// ---------------------------------------------------------------------------
// Business context: data lineage and quality assurance.  In a metadata-driven
// pipeline, the ability to trace every node back to its source feed is a
// mandatory audit requirement.
//
// Complexity: polymorphic query across four node types filtered by sourceId.
// ---------------------------------------------------------------------------

WITH ['NSTA-OPENDATA', 'NPD-FACTPAGES', 'SYNTHETIC-V1'] AS sources
UNWIND sources AS sourceId

OPTIONAL MATCH (w:Well      {sourceId: sourceId})
OPTIONAL MATCH (s:Survey    {sourceId: sourceId})
OPTIONAL MATCH (b:Basin     {sourceId: sourceId})
OPTIONAL MATCH (o:Operator  {sourceId: sourceId})
OPTIONAL MATCH (f:Formation {sourceId: sourceId})
OPTIONAL MATCH (lb:LicenceBlock {sourceId: sourceId})

RETURN
  sourceId,
  count(DISTINCT w)  AS wellsLoaded,
  count(DISTINCT s)  AS surveysLoaded,
  count(DISTINCT b)  AS basinsLoaded,
  count(DISTINCT o)  AS operatorsLoaded,
  count(DISTINCT f)  AS formationsLoaded,
  count(DISTINCT lb) AS blocksLoaded;


// =============================================================================
// E — GRAPH PATH-FINDING QUERIES
// =============================================================================
// These queries exploit the graph's ability to find indirect connections
// across multiple relationship types — this is where a graph database
// outperforms a relational schema decisively.
// =============================================================================

// ---------------------------------------------------------------------------
// Q12 — Shortest connection between two operators via any shared activity
// ---------------------------------------------------------------------------
// Business context: competitive intelligence — how closely connected are two
// operators via their basin activity and JV relationships?  The answer may
// be a direct JV, a shared basin, or a chain through a third operator.
//
// Uses the built-in shortestPath() algorithm.
// Traversal is over JV_PARTNER_WITH and OPERATES_IN edges in both directions.
//
// Complexity: shortestPath with multi-type relationship filter.
// Note: for large graphs use Neo4j GDS dijkstra or bfs instead.
// ---------------------------------------------------------------------------

MATCH
  (start:Operator {operatorId: 'SHELL'}),
  (end:Operator   {operatorId: 'NAMCOR'}),
  path = shortestPath(
    (start)-[:JV_PARTNER_WITH|OPERATES_IN*1..6]-(end)
  )
RETURN
  [node IN nodes(path) | coalesce(node.name, node.basinId, node.name)] AS pathNodes,
  [rel  IN relationships(path) | type(rel)]                             AS pathRelTypes,
  length(path)                                                           AS hops;


// ---------------------------------------------------------------------------
// Q12b — All paths between two operators (up to 4 hops) for network analysis
// ---------------------------------------------------------------------------
// Business context: understand ALL indirect connections between operators,
// not just the shortest.  Used to assess information flow and influence in
// a basin partnership network.
//
// WARNING: allShortestPaths is safe; ALL paths on a dense graph can be
// expensive.  Always bound with a max hop count [*1..N].
// ---------------------------------------------------------------------------

MATCH
  (start:Operator {operatorId: 'HARBOUR-ENERGY'}),
  (end:Operator   {operatorId: 'TOTALENERGIES'}),
  path = allShortestPaths(
    (start)-[:JV_PARTNER_WITH*1..4]-(end)
  )
RETURN
  [node IN nodes(path) | node.name]          AS pathNodes,
  [rel  IN relationships(path) | r.project]  AS viaProjects,
  length(path)                                AS hops
ORDER BY hops ASC
LIMIT 10;
