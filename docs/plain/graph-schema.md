Technical version: [schema/graph_schema.md](../../schema/graph_schema.md)

# How the information connects

The schema (the plan for what a database stores) describes a knowledge graph (a database of things and their connections). This project uses Neo4j (graph database software). The counts below were checked in a fresh load of the real FactPages data using Neo4j 5.26.

## The things it stores

| Kind of record | Meaning here | Count |
|---|---|---:|
| Area | North Sea, Norwegian Sea or Barents Sea | 3 |
| Production licence | Permission covering oil and gas activity | 598 |
| Well | A wellbore (an individual drilled hole) used for exploration | 2,015 |
| Formation | A named rock unit | 137 |
| Company | A company under its recorded legal identity | 358 |
| Discovery | An official FactPages discovery register entry | 587 |
| Field | An oil or gas area referenced by a loaded discovery | 134 |
| Survey | A completed seismic study (a study using sound waves) | 3,179 |
| Source | The record describing where the data came from | 1 |

The database calls its three main areas “Basins”. They are not individual geological basins. Its company record is called “Operator”, but the name alone does not say what work that company did.

## The connections and their limits

Each licence belongs to an area. Each loaded well belongs to a licence and connects to the company that drilled it. That company may differ from the licence's current operator (company responsible for running its activity) or its licensees (companies holding shares).

The graph keeps 1,731 licence operatorship periods and 18,522 licensee periods, with ownership percentages. The dates include the final day; no end date means current. Field links identify only the current field operator. Eleven of the 134 fields have no operator recorded.

“Discovery” has two meanings. A discovery record is an official register entry whose discovery wellbore is loaded. Several entries can share one well. Other questions count well results of OIL, GAS, OIL/GAS, GAS/CONDENSATE or OIL/GAS/CONDENSATE instead. Condensate means a liquid associated with gas. Those definitions give different counts. Field totals and earliest discovery years cover loaded register entries, not the whole register.

A well connects to the formations it passes through. The graph stores 25,347 such connections. Depth belongs to each well–formation connection because the same formation can occur at different depths in different wells. Depths are measured along the drilled hole from the kelly bushing (a reference point on drilling equipment), not straight down from sea level. Water depth uses mean sea level to the sea floor.

Reported formation depths are interpretations and may change. If a formation repeats in one well, the project keeps its first occurrence. The order drilled does not necessarily prove the geological order: angled drilling, faults or repeated rocks can affect it. Oil or gas reported only for a larger rock group is not assigned to an individual formation.

## Locations and survey outlines

Original locations use ED50 (a coordinate system). Nearby-well questions use approximate locations converted to WGS 84 (another coordinate system). The conversion has a stated accuracy of about 1 m, which does not establish the accuracy of the source positions. Distances are between surface locations. The conversion uses different operations north and south of 62°N, with exactly 62.0 using the northern one. Unexpected or missing source coordinate systems stop the conversion, apart from two checked exceptions documented in the technical version. Demo wells receive no converted coordinates.

A well can connect to a survey when its surface location falls within the recorded net outline (the surveyed area excluding the turning area). This comparison uses the original ED50 locations. It treats boundaries as inside and the interiors of holes in an outline as outside. It tests straight segments between recorded points, which limits its use for outlines with long edges.

Only 654 of 3,179 surveys have net outlines; 508 contain loaded wells. Of 2,015 wells, 1,967 fall inside at least one outline, giving 13,173 connections. **No link does not mean no seismic coverage.** Survey years may come from planned dates, so comparisons with drilling starts show only the year order. Counts of 4D surveys (repeated seismic studies over time) measure recorded outline overlap, not complete coverage.

## Checks, sources and updates

Every record carries its source identifier and loading time. A separate download record keeps source addresses, retrieval time and checksums (values used to check file contents). Checks reject duplicate identifiers, missing required records, invalid dates and invalid ownership percentages. Search indexes (database lookup aids) help find records.

Reloading the same dataset does not create duplicates. Refreshing it requires a fresh database: removed records, changed licence periods, changed field links and removed survey overlaps are not reconciled automatically. Nearby-well distances and drilled rock order are calculated when asked. The separate demo includes invented connections and geology.

[Plain-English index](README.md)
