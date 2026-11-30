# Repository glossary

> Plain-English version for non-technical readers: [docs/plain/glossary.md](../docs/plain/glossary.md)

These mappings describe this repository's loaded graph. Query links point to the
[analytical catalogue](../cypher/04_analytical_queries.cypher); the definitions and
caveats come from that catalogue and the [graph schema](graph_schema.md).

## Well and wellbore names

Meaning: a `Well` node represents a FactPages wellbore, including sidetracks.
Graph pattern: `(Well)` with `wellId` and `name`.
Caveat: exact names distinguish bores; Q8 excludes names sharing the part before
the first space, such as `7122/7-5` and `7122/7-5 A`, when finding nearby discoveries.
Queries: [Q4](../cypher/04_analytical_queries.cypher), [Q8](../cypher/04_analytical_queries.cypher).

## Discovery: well result versus register entry

Meaning: the repository's well-result discovery definition is `Well.content` in
OIL, GAS, OIL/GAS, GAS/CONDENSATE or OIL/GAS/CONDENSATE. A `Discovery` node is an
official discovery register entry.
Graph pattern: `(Well)-[:DISCOVERED]->(Discovery)-[:PART_OF]->(Field)`.
Caveat: these definitions differ; Q17 counts distinct loaded wellbores in each,
while Q18 counts loaded register entries, not the entire register.
Queries: [Q1](../cypher/04_analytical_queries.cypher), [Q3](../cypher/04_analytical_queries.cypher),
[Q8](../cypher/04_analytical_queries.cypher), [Q9](../cypher/04_analytical_queries.cypher),
[Q17](../cypher/04_analytical_queries.cypher), [Q18](../cypher/04_analytical_queries.cypher).

## Company roles

Meaning and graph patterns: `(Well)-[:DRILLED_BY]->(Operator)` is the drilling
operator; `(Operator)-[:OPERATOR_OF]->(LicenceBlock)` is the licence operator;
`(Operator)-[:LICENSEE_OF]->(LicenceBlock)` is a licensee, with equity in
`interestPct`; `(Field)-[:OPERATED_BY]->(Operator)` is the current field operator.
Caveat: companies are legal entities under their recorded names. Drilling does
not imply equity or current operatorship. Licence periods have inclusive dates
and null `validTo` means current; field operator history is not modelled.
Queries: [Q3](../cypher/04_analytical_queries.cypher), [Q10](../cypher/04_analytical_queries.cypher),
[Q15](../cypher/04_analytical_queries.cypher), [Q16](../cypher/04_analytical_queries.cypher),
[Q18](../cypher/04_analytical_queries.cypher).

## Area and Basin IDs

Meaning: `Basin` represents the three NCS main areas: North Sea
(`NCS-NORTH-SEA`), Norwegian Sea (`NCS-NORWEGIAN-SEA`), and Barents Sea
(`NCS-BARENTS-SEA`).
Graph pattern: `(Basin)-[:CONTAINS]->(LicenceBlock)-[:CONTAINS]->(Well)`;
`Well.basin` stores the area ID.
Caveat: these are main areas, not individual geological basins.
Queries: [Q1](../cypher/04_analytical_queries.cypher), [Q5](../cypher/04_analytical_queries.cypher),
[Q8](../cypher/04_analytical_queries.cypher).

## Formation depths and hydrocarbons

Meaning: `topDepth_m` and `baseDepth_m` on `(Well)-[:PENETRATES]->(Formation)`
are measured depth along the wellbore from the kelly bushing (mMD RKB).
`PENETRATES.fluidType` records the well result for formations FactPages names as
hydrocarbon-bearing.
Caveat: depths are interpretations and the first occurrence is retained when a
formation repeats. Drilled order need not be stratigraphic superposition.
Hydrocarbons named only at group level are not assigned to a formation.
Queries: [Q2](../cypher/04_analytical_queries.cypher), [Q4](../cypher/04_analytical_queries.cypher),
[Q5](../cypher/04_analytical_queries.cypher), [Q6](../cypher/04_analytical_queries.cypher),
[Q14](../cypher/04_analytical_queries.cypher).

## Survey outlines

Meaning and graph pattern: `(Well)-[:WITHIN_SURVEY_OUTLINE]->(Survey)` links the
surface location to a recorded net acquisition outline, excluding turning area.
Both raw well coordinates and outlines are ED50, so containment stays on ED50.
Caveat: absence of a link does not mean no coverage. Boundaries count as inside,
hole interiors as outside; geometry is tested with straight lon/lat segments.
Survey year may come from planned dates, so ordering relative to spud is year-level.
Queries: [Q19](../cypher/04_analytical_queries.cypher), [Q20](../cypher/04_analytical_queries.cypher).

## Coordinates and distances

Meaning and graph pattern: `(Well)` retains ED50 `latitude`/`longitude` and the
real-data loader derives `latitudeWgs84`/`longitudeWgs84` for Q7/Q8. These are
approximate WGS 84 coordinates converted from ED50 with EPSG:1612 (north of 62°N)
/ EPSG:1613 (south), operation accuracy about 1 m; distances use Neo4j's spherical
point.distance. Exact ED50 latitude 62.0 uses EPSG:1612.
Caveat: operation accuracy does not establish source-position accuracy; these
are surface distances. Synthetic data has no derived WGS 84 properties.
Queries: [Q7](../cypher/04_analytical_queries.cypher), [Q8](../cypher/04_analytical_queries.cypher),
[Q14](../cypher/04_analytical_queries.cypher).

## Data-quality checks

Meaning: “data-quality checks” means this repository's eight Q14 checks, in order:

1. `formation base below well TD`
2. `formation top not above base`
3. `well without spud date`
4. `well without formation tops`
5. `survey without year`
6. `well location outside NCS bounding box`
7. `spud date after completion date`
8. `duplicate wellbore names`

Graph patterns: `(Well)-[:PENETRATES]->(Formation)`, `(Well)` and `(Survey)`.
Caveat: each row should be zero or explained; these checks report source values
and do not repair them. The bounding box uses the original ED50 properties.
Query: [Q14](../cypher/04_analytical_queries.cypher).
