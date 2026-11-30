// =============================================================================
// GeoKnowledgeGraph — 04_analytical_queries.cypher
// =============================================================================
// Purpose  : Analytical queries over the REAL Norwegian Continental Shelf graph
//            (Norwegian Offshore Directorate FactPages, NLOD 2.0), loaded with
//            `python pipeline/neo4j_loader.py`.
//
// Themes   : A. Exploration performance      D. Licences and company network
//            B. Stratigraphy                 E. Seismic coverage
//            C. Spatial (computed distances) F. Data quality gate
//
// Notes    : - In this repository a discovery is a wellbore whose
//              FactPages-reported result (content) is OIL, GAS, OIL/GAS,
//              GAS/CONDENSATE or OIL/GAS/CONDENSATE; it is not the regulator's
//              formal discovery register.
//            - Companies are legal entities as FactPages records them, so
//              historical names (e.g. 'Den norske stats oljeselskap a.s',
//              Statoil, Equinor) appear separately.
//            - Every query is read-only. Edit the literals in the first WITH
//              line to ask about another well, area or company.
//
// Depths   : PENETRATES.topDepth_m/baseDepth_m copy FactPages
//            lsuTopDepth/lsuBottomDepth: measured depth along the wellbore from
//            the kelly bushing (mMD RKB). They are FactPages interpretations and
//            may change. In deviated wells, faults or salt, a top might not be a
//            true stratigraphic top. A formation can have several tops in one
//            well; the transform keeps the first one. Well.tdM is total measured
//            length from the kelly bushing to total depth (driller's depth), with
//            the same reference, so base <= TD is a valid check.
//            Well.waterDepthM is FactPages water depth from mean sea level to
//            sea floor. Source: https://factpages.sodir.no/en/wellbore/Attributes
// =============================================================================


// =============================================================================
// A — EXPLORATION PERFORMANCE
// =============================================================================

// ---------------------------------------------------------------------------
// Q1 — Wildcat discovery rate by area and decade
// ---------------------------------------------------------------------------
// Business context: share of wildcats that are discoveries under the repository
// definition, not a formal discovery count; shows how that share changes over
// time per area.
// Cypher features : path from Basin through licences to wells, temporal
//                   accessors, conditional aggregation.
// ---------------------------------------------------------------------------
MATCH (b:Basin)-[:CONTAINS]->(:LicenceBlock)-[:CONTAINS]->(w:Well {wellType: 'wildcat'})
WHERE w.spudDate IS NOT NULL AND w.content IS NOT NULL AND w.content <> 'NOT APPLICABLE'
WITH b.name AS area, (w.spudDate.year / 10) * 10 AS decade,
     w.content IN ['OIL', 'GAS', 'OIL/GAS', 'GAS/CONDENSATE', 'OIL/GAS/CONDENSATE'] AS discovery
RETURN area, decade,
       count(*) AS wildcats,
       sum(CASE WHEN discovery THEN 1 ELSE 0 END) AS discoveries,
       round(100.0 * sum(CASE WHEN discovery THEN 1 ELSE 0 END) / count(*), 1) AS successPct
ORDER BY area, decade;


// ---------------------------------------------------------------------------
// Q2 — Top hydrocarbon-bearing formations per area
// ---------------------------------------------------------------------------
// Business context: formation-level only; group-level hydrocarbon reports are
// not counted. A formation counts when FactPages names it as hydrocarbon-bearing
// in that well (PENETRATES.fluidType).
// Cypher features : relationship-property filter, ordered collect + slice
//                   for top-N per group.
// ---------------------------------------------------------------------------
MATCH (b:Basin)-[:CONTAINS]->(:LicenceBlock)-[:CONTAINS]->(w:Well)-[p:PENETRATES]->(f:Formation)
WHERE p.fluidType IS NOT NULL
WITH b.name AS area, f, w, p.fluidType AS fluid
ORDER BY area, f.name, f.formationId, fluid, w.wellId
WITH area, f, count(DISTINCT w) AS hcWells, collect(DISTINCT fluid) AS fluids
ORDER BY area, hcWells DESC, f.name, f.formationId
WITH area, collect({formation: f.name, group: f.domainTags[0], wells: hcWells, fluids: fluids})[0..5] AS top5
RETURN area, top5
ORDER BY area;


// ---------------------------------------------------------------------------
// Q3 — Company exploration league table
// ---------------------------------------------------------------------------
// Business context: companies are drilling operators (legal entities), not
// equity holders. The table ranks those with at least 25 wells using the
// repository definition of discovery.
// Cypher features : aggregation with post-aggregation filter (WITH ... WHERE).
// ---------------------------------------------------------------------------
MATCH (w:Well)-[:DRILLED_BY]->(o:Operator)
WITH o,
     count(w) AS wells,
     sum(CASE WHEN w.content IN ['OIL', 'GAS', 'OIL/GAS', 'GAS/CONDENSATE', 'OIL/GAS/CONDENSATE']
              THEN 1 ELSE 0 END) AS discoveries,
     min(w.spudDate.year) AS firstYear,
     max(w.spudDate.year) AS lastYear
WHERE wells >= 25
RETURN o.name AS company, wells, discoveries,
       round(100.0 * discoveries / wells, 1) AS successPct, firstYear, lastYear
ORDER BY wells DESC, company, o.operatorId
LIMIT 15;


// =============================================================================
// B — STRATIGRAPHY
// =============================================================================

// ---------------------------------------------------------------------------
// Q4 — Stratigraphic column of one well
// ---------------------------------------------------------------------------
// Business context: the first thing a geologist looks at for any well.
// 7120/8-1 is an early Barents Sea well in the Snøhvit area.
// Cypher features : anchored lookup, relationship properties, ordering.
// ---------------------------------------------------------------------------
WITH '7120/8-1' AS wellName
MATCH (w:Well {name: wellName})-[p:PENETRATES]->(f:Formation)
RETURN f.name AS formation, f.domainTags[0] AS groupName,
       p.topDepth_m AS top_m, p.baseDepth_m AS base_m,
       p.baseDepth_m - p.topDepth_m AS thickness_m,
       p.fluidType AS hydrocarbons
ORDER BY top_m, formation, f.formationId;


// ---------------------------------------------------------------------------
// Q5 — Depth of each formation by area (formations seen in 20+ wells)
// ---------------------------------------------------------------------------
// Business context: expected depth window for a target formation before
// drilling, using every penetration on record.
// Cypher features : percentileCont, grouped statistics.
// ---------------------------------------------------------------------------
MATCH (w:Well)-[p:PENETRATES]->(f:Formation)
WITH w.basin AS basinId, f.name AS formation,
     count(*) AS wells,
     min(p.topDepth_m) AS shallowest,
     percentileCont(p.topDepth_m, 0.5) AS medianTop,
     max(p.topDepth_m) AS deepest,
     avg(p.baseDepth_m - p.topDepth_m) AS avgThickness
WHERE wells >= 20
OPTIONAL MATCH (b:Basin {basinId: basinId})
RETURN coalesce(b.name, basinId) AS area, formation, wells, shallowest, round(medianTop) AS medianTop_m, deepest,
       round(avgThickness) AS avgThickness_m
ORDER BY area, medianTop_m, formation;


// ---------------------------------------------------------------------------
// Q6 — Most common drilled succession
// ---------------------------------------------------------------------------
// Business context: formation B directly below formation A in the drilled order;
// not proof of stratigraphic superposition (deviation, faults, repeats). Tied
// tops are ordered by name, an approximation.
// Cypher features : ordered collect per well, UNWIND over index pairs.
// ---------------------------------------------------------------------------
MATCH (w:Well)-[p:PENETRATES]->(f:Formation)
WITH w, f ORDER BY w.wellId, p.topDepth_m, f.name, f.formationId
WITH w, collect(f.name) AS column
UNWIND range(0, size(column) - 2) AS i
RETURN column[i] AS upper, column[i + 1] AS lower, count(*) AS wells
ORDER BY wells DESC, upper, lower
LIMIT 20;


// =============================================================================
// C — SPATIAL (distances computed from coordinates, never stored by hand)
// =============================================================================

// ---------------------------------------------------------------------------
// Q7 — Offset wells within 25 km of a target well
// ---------------------------------------------------------------------------
// Business context: approximate WGS 84 coordinates converted from ED50 with
// EPSG:1612 (north of 62 degrees N) / EPSG:1613 (south), operation accuracy
// about 1 m; distances use Neo4j's spherical point.distance. Exact ED50
// latitude 62.0 uses EPSG:1612. Surface locations, not reservoir connectivity.
// Cypher features : point() from WGS 84 properties, point.distance (metres).
// ---------------------------------------------------------------------------
WITH '7120/8-1' AS wellName, 25.0 AS radiusKm
MATCH (t:Well {name: wellName})
WITH t, radiusKm, point({latitude: t.latitudeWgs84, longitude: t.longitudeWgs84}) AS here
MATCH (o:Well {basin: t.basin})
WHERE o <> t
WITH o, radiusKm,
     point.distance(here, point({latitude: o.latitudeWgs84, longitude: o.longitudeWgs84})) / 1000.0 AS km
WHERE km <= radiusKm
RETURN o.name AS offsetWell, o.content AS result, o.spudDate.year AS spudYear,
       round(km, 1) AS distanceKm
ORDER BY distanceKm, offsetWell, o.wellId;


// ---------------------------------------------------------------------------
// Q8 — Dry Barents Sea wildcats closest to a discovery
// ---------------------------------------------------------------------------
// Business context: discovery uses the repository definition above. Uses the
// same approximate WGS 84 conversion and spherical point.distance as Q7,
// between surface locations, not seismic coverage or reservoir connectivity.
// Cypher features : spatial join, per-row nearest neighbour via ordered collect.
// ---------------------------------------------------------------------------
WITH 'NCS-BARENTS-SEA' AS area
MATCH (d:Well {basin: area, wellType: 'wildcat', content: 'DRY'})
MATCH (h:Well {basin: area})
WHERE h.content IN ['OIL', 'GAS', 'OIL/GAS', 'GAS/CONDENSATE', 'OIL/GAS/CONDENSATE']
  // skip sidetracks of the same well: '7122/7-5' vs '7122/7-5 A'
  AND split(h.name, ' ')[0] <> split(d.name, ' ')[0]
WITH d, h,
     point.distance(point({latitude: d.latitudeWgs84, longitude: d.longitudeWgs84}),
                    point({latitude: h.latitudeWgs84, longitude: h.longitudeWgs84})) / 1000.0 AS km
ORDER BY d.wellId, km, h.name, h.wellId
WITH d, collect({well: h.name, result: h.content, km: round(km, 1)})[0] AS nearest
RETURN d.name AS dryWell, d.spudDate.year AS spudYear,
       nearest.well AS nearestDiscovery, nearest.result AS result, nearest.km AS distanceKm
ORDER BY distanceKm, dryWell, d.wellId
LIMIT 15;


// =============================================================================
// D — LICENCES AND COMPANY NETWORK
// =============================================================================

// ---------------------------------------------------------------------------
// Q9 — Licence scorecard
// ---------------------------------------------------------------------------
// Business context: the most explored production licences and their discoveries
// under the repository definition above.
// Cypher features : one-hop aggregation over the licence hierarchy.
// ---------------------------------------------------------------------------
MATCH (b:Basin)-[:CONTAINS]->(lb:LicenceBlock)-[:CONTAINS]->(w:Well)
WITH b, lb,
     count(w) AS wells,
     sum(CASE WHEN w.content IN ['OIL', 'GAS', 'OIL/GAS', 'GAS/CONDENSATE', 'OIL/GAS/CONDENSATE']
              THEN 1 ELSE 0 END) AS discoveries
RETURN lb.name AS licence, b.name AS area, lb.awardYear AS awarded, wells, discoveries
ORDER BY discoveries DESC, wells DESC, licence, area, lb.blockId
LIMIT 15;


// ---------------------------------------------------------------------------
// Q10 — Company network: companies that drilled on the same licence
// ---------------------------------------------------------------------------
// Business context: shared licences connect legal entities that operated
// drilling in the same acreage, possibly at different times; no equity
// relationship is implied.
// Cypher features : symmetric pattern with a.name < b.name to avoid duplicates.
// ---------------------------------------------------------------------------
MATCH (a:Operator)<-[:DRILLED_BY]-(:Well)<-[:CONTAINS]-(lb:LicenceBlock)
      -[:CONTAINS]->(:Well)-[:DRILLED_BY]->(b:Operator)
WHERE a.name < b.name
WITH a, b, lb
ORDER BY a.name, b.name, lb.name, lb.blockId, a.operatorId, b.operatorId
RETURN a.name AS companyA, b.name AS companyB, count(DISTINCT lb) AS sharedLicences,
       collect(DISTINCT lb.name)[0..5] AS exampleLicences
ORDER BY sharedLicences DESC, companyA, companyB
LIMIT 15;


// ---------------------------------------------------------------------------
// Q11 — Shortest connection between two companies
// ---------------------------------------------------------------------------
// Business context: how a Barents Sea explorer connects to a historic North Sea
// operator through licences and wells.
// Cypher features : shortestPath with a bounded, typed variable-length pattern
//                   and a path predicate. Basin nodes are excluded: every
//                   licence hangs off one, so routing through them is trivial.
// Keep the upper bound: an unbounded search can explore the whole graph.
// ---------------------------------------------------------------------------
WITH 'Lundin Norway AS' AS fromCompany, 'Norsk Hydro Produksjon AS' AS toCompany
MATCH (a:Operator {name: fromCompany})
MATCH (b:Operator {name: toCompany})
MATCH path = shortestPath((a)-[:DRILLED_BY|CONTAINS*..12]-(b))
WHERE none(n IN nodes(path) WHERE n:Basin)
RETURN [n IN nodes(path) | coalesce(n.name, n.blockId)] AS route, length(path) AS hops;


// =============================================================================
// E — SEISMIC COVERAGE
// =============================================================================

// ---------------------------------------------------------------------------
// Q12 — Seismic acquisition by area, type and decade
// ---------------------------------------------------------------------------
// Business context: where and when 2D, 3D and 4D data was shot.
// Cypher features : grouped aggregation over a relationship to Basin.
// ---------------------------------------------------------------------------
MATCH (s:Survey)-[:COVERS]->(b:Basin)
WHERE s.year IS NOT NULL
RETURN b.name AS area, s.type AS surveyType, (s.year / 10) * 10 AS decade,
       count(*) AS surveys, round(sum(coalesce(s.areaKm2, 0.0))) AS reportedAreaKm2
ORDER BY area, decade, surveyType;


// ---------------------------------------------------------------------------
// Q13 — Which companies report 4D seismic, and did they operate exploration drilling?
// ---------------------------------------------------------------------------
// Business context: 4D monitors producing reservoirs. FactPages reporting
// companies with surveys but no exploration wells here may be seismic
// contractors or production-focused operators.
// Cypher features : aggregation then COUNT subquery.
// ---------------------------------------------------------------------------
MATCH (s:Survey {type: '4D'})-[:ACQUIRED_BY]->(o:Operator)
WITH o, count(s) AS surveys4d
ORDER BY surveys4d DESC, o.name, o.operatorId
LIMIT 10
RETURN o.name AS company, surveys4d,
       COUNT { (o)<-[:DRILLED_BY]-(:Well) } AS explorationWells
ORDER BY surveys4d DESC, company, o.operatorId;


// =============================================================================
// F — DATA QUALITY GATE
// =============================================================================

// ---------------------------------------------------------------------------
// Q14 — Data quality checks (each row should be 0, or explained)
// ---------------------------------------------------------------------------
// Business context: report bad source data before analysts trust a query; never
// fix or alter values.
// Cypher features : COUNT subqueries in a list, CALL subquery for aggregation,
//                   UNWIND to one row per check (always one row per check,
//                   even when the count is 0).
// ---------------------------------------------------------------------------
CALL () {
  MATCH (w:Well)
  WITH w.name AS name, count(*) AS wells
  WHERE wells > 1
  RETURN count(*) AS duplicateNames
}
WITH [
  {check: 'formation base below well TD',
   rows: COUNT { MATCH (w:Well)-[p:PENETRATES]->() WHERE p.baseDepth_m > w.tdM }},
  {check: 'formation top not above base',
   rows: COUNT { MATCH ()-[p:PENETRATES]->() WHERE p.topDepth_m >= p.baseDepth_m }},
  {check: 'well without spud date',
   rows: COUNT { MATCH (w:Well) WHERE w.spudDate IS NULL }},
  {check: 'well without formation tops',
   rows: COUNT { MATCH (w:Well) WHERE NOT EXISTS { (w)-[:PENETRATES]->(:Formation) } }},
  {check: 'survey without year',
   rows: COUNT { MATCH (s:Survey) WHERE s.year IS NULL }},
  {check: 'well location outside NCS bounding box',
   rows: COUNT { MATCH (w:Well) WHERE w.latitude < 56 OR w.latitude > 75 OR w.longitude < -3 OR w.longitude > 38 }},
  {check: 'spud date after completion date',
   rows: COUNT { MATCH (w:Well) WHERE w.spudDate > w.completionDate }},
  {check: 'duplicate wellbore names',
   rows: duplicateNames}
] AS checks
UNWIND range(0, size(checks) - 1) AS i
WITH i, checks[i] AS c
RETURN c.check AS check, c.rows AS rows
ORDER BY i;


// =============================================================================
// G — LICENCE HISTORY
// =============================================================================

// ---------------------------------------------------------------------------
// Q15 — Operatorship timeline of one licence
// ---------------------------------------------------------------------------
// Business context: FactPages operatorship periods for a production licence;
// dates are inclusive and a null end date denotes the current period.
// Cypher features : anchored lookup, temporal relationship properties.
// ---------------------------------------------------------------------------
WITH 'PL 001' AS licenceName
MATCH (o:Operator)-[p:OPERATOR_OF]->(lb:LicenceBlock {name: licenceName})
RETURN o.name AS company, p.validFrom AS validFrom, p.validTo AS validTo
ORDER BY validFrom, company, o.operatorId, validTo, lb.blockId;


// ---------------------------------------------------------------------------
// Q16 — Partner network: companies with overlapping licensee periods
// ---------------------------------------------------------------------------
// Business context: count distinct licences shared at overlapping times.
// FactPages end dates are inclusive; an open end extends indefinitely.
// Cypher features : symmetric pattern, interval overlap, distinct aggregation.
// ---------------------------------------------------------------------------
MATCH (a:Operator)-[pa:LICENSEE_OF]->(lb:LicenceBlock)<-[pb:LICENSEE_OF]-(b:Operator)
WHERE a.operatorId < b.operatorId
  AND pa.validFrom <= coalesce(pb.validTo, date('9999-12-31'))
  AND pb.validFrom <= coalesce(pa.validTo, date('9999-12-31'))
RETURN a.name AS companyA, b.name AS companyB,
       a.operatorId AS companyAId, b.operatorId AS companyBId,
       count(DISTINCT lb) AS sharedLicences
ORDER BY sharedLicences DESC, companyA, companyB, companyAId, companyBId
LIMIT 15;


// =============================================================================
// H — DISCOVERY REGISTER AND FIELDS
// =============================================================================

// ---------------------------------------------------------------------------
// Q17 — Discovery definition check: distinct loaded wells in each category
// ---------------------------------------------------------------------------
// The repository's well-result definition is unchanged. The register definition
// means a well has at least one DISCOVERED edge. Null content is not a repository
// discovery; OPTIONAL MATCH retains categories with zero matching wells.
// ---------------------------------------------------------------------------
WITH [
  {category: 'both', repo: true, register: true},
  {category: 'well result only', repo: true, register: false},
  {category: 'register only', repo: false, register: true}
] AS categories
UNWIND range(0, size(categories) - 1) AS i
WITH i, categories[i] AS c
OPTIONAL MATCH (w:Well)
WHERE coalesce(w.content IN ['OIL', 'GAS', 'OIL/GAS', 'GAS/CONDENSATE', 'OIL/GAS/CONDENSATE'], false) = c.repo
  AND EXISTS { (w)-[:DISCOVERED]->(:Discovery) } = c.register
WITH i, c.category AS category, count(DISTINCT w) AS wells
RETURN category, wells
ORDER BY i;


// ---------------------------------------------------------------------------
// Q18 — Fields ranked by loaded discovery register entries
// ---------------------------------------------------------------------------
// Counts and earliest year cover only entries linked to loaded discovery wells,
// not the entire register. OPERATED_BY represents the current field operator.
// ---------------------------------------------------------------------------
MATCH (d:Discovery)-[:PART_OF]->(f:Field)
WITH f, count(DISTINCT d) AS loadedDiscoveries, min(d.discoveryYear) AS earliestDiscoveryYear
OPTIONAL MATCH (f)-[:OPERATED_BY]->(o:Operator)
RETURN f.name AS field, o.name AS operator, f.status AS status,
       loadedDiscoveries, earliestDiscoveryYear
ORDER BY loadedDiscoveries DESC, field, f.fieldId, o.operatorId
LIMIT 15;


// =============================================================================
// I — RECORDED SURVEY OUTLINE OVERLAP
// =============================================================================

// ---------------------------------------------------------------------------
// Q19 — Seismic outlines at one well location over time
// ---------------------------------------------------------------------------
// Net acquisition outlines contain the well's surface location. No link does
// not mean no seismic coverage: many surveys have no recorded outline.
// Survey year may come from planned dates; only year-level ordering is known.
// ---------------------------------------------------------------------------
WITH '31/2-1' AS wellName
MATCH (w:Well {name: wellName})-[:WITHIN_SURVEY_OUTLINE]->(s:Survey)
RETURN s.name AS survey, s.type AS surveyType, s.year AS year,
       CASE WHEN s.year IS NULL OR w.spudDate IS NULL THEN 'unknown'
            WHEN s.year < w.spudDate.year THEN 'before spud year'
            WHEN s.year = w.spudDate.year THEN 'same year'
            ELSE 'after spud year' END AS timing
ORDER BY year, survey, s.surveyId;


// ---------------------------------------------------------------------------
// Q20 — Well locations with most distinct 4D recorded outline overlap
// ---------------------------------------------------------------------------
// Counts recorded net outline overlap, not complete seismic coverage.
// First/last years omit missing years and may derive from planned dates.
// ---------------------------------------------------------------------------
MATCH (w:Well)-[:WITHIN_SURVEY_OUTLINE]->(s:Survey {type: '4D'})
WITH w, count(DISTINCT s) AS outlines4d,
     min(s.year) AS first4dYear, max(s.year) AS last4dYear
OPTIONAL MATCH (b:Basin {basinId: w.basin})
RETURN w.name AS well, coalesce(b.name, w.basin) AS area, outlines4d, first4dYear, last4dYear
ORDER BY outlines4d DESC, well, area, w.wellId
LIMIT 15;
