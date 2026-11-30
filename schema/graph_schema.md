# Graph schema

> Plain-English version for non-technical readers: [docs/plain/graph-schema.md](../docs/plain/graph-schema.md)

The property graph that `pipeline/neo4j_loader.py` builds. Counts are verified from a fresh real-data
load into Neo4j 5.26 (587 discoveries, 134 fields, 358 companies total). Source: [Norwegian Offshore Directorate FactPages](https://factpages.sodir.no).

## Diagram

```mermaid
graph LR
    Basin["Basin<br/>3"]
    LicenceBlock["LicenceBlock<br/>598"]
    Well["Well<br/>2,015"]
    Formation["Formation<br/>137"]
    Operator["Operator (company)<br/>358"]
    Discovery["Discovery<br/>587"]
    Field["Field<br/>134"]
    Survey["Survey<br/>3,179"]
    DataSource["DataSource<br/>1"]

    Basin -- "CONTAINS (598)" --> LicenceBlock
    LicenceBlock -- "CONTAINS (2,015)" --> Well
    Well -- "DRILLED_BY (2,015)" --> Operator
    Well -- "DISCOVERED (587)" --> Discovery
    Discovery -- "PART_OF (319)" --> Field
    Field -- "OPERATED_BY (123, current)" --> Operator
    Well -- "PENETRATES (25,347)<br/>topDepth_m, baseDepth_m, fluidType" --> Formation
    Survey -- "COVERS (3,179)" --> Basin
    Survey -- "ACQUIRED_BY (3,179)" --> Operator
    Well -- "WITHIN_SURVEY_OUTLINE (13,173)" --> Survey
    Operator -- "OPERATES_IN (176)" --> Basin
    Operator -- "OPERATOR_OF (1,731)<br/>validFrom, validTo" --> LicenceBlock
    Operator -- "LICENSEE_OF (18,522)<br/>validFrom, validTo, interestPct" --> LicenceBlock
```

`DataSource` has no relationships. Every node instead carries a `sourceId` that names its source
(`SODIR-FACTPAGES` for the real data), and `data/sodir_manifest.json` records the download URLs,
retrieval time and checksums.

## Nodes

"Real" means the property is filled from FactPages. "Synthetic only" means only the demo dataset
(`data/synthetic/`, `cypher/02`) fills it; in the real graph it is null. Every node also has
`sourceId` and `loadedAt` (the load timestamp).

### Basin

In the real data a Basin is one of the three NCS main areas, not a geological basin.

| Property | Type | Real | Notes |
|---|---|---|---|
| `basinId` | string, unique | yes | `NCS-NORTH-SEA`, `NCS-NORWEGIAN-SEA`, `NCS-BARENTS-SEA` |
| `name`, `country`, `regulatoryBody` | string | yes | |
| `type`, `maturityStatus`, `primaryPlay` | string | synthetic only | |
| `areaKm2`, `sedimentThicknessM` | float | synthetic only | |

### LicenceBlock

In the real data this is a production licence.

| Property | Type | Real | Notes |
|---|---|---|---|
| `blockId` | string, unique | yes | `PL` + licence name, e.g. `PL064` |
| `name` | string | yes | e.g. `PL 064` |
| `jurisdiction` | string | yes | `NCS` |
| `basinId` | string | yes | Key of the parent Basin |
| `licenceRef` | string | yes | FactPages licence NPDID |
| `awardYear` | integer | yes | Year granted |
| `quadrant`, `block`, `licenceRound` | integer | synthetic only | |

### Well

Exploration wellbores that were drilled, have a total depth, a known licence and at least one formation top.
`tdM` is the total measured length from the kelly bushing to total depth (driller's depth).
`waterDepthM` is the FactPages water depth from mean sea level to the sea floor. See the
[FactPages wellbore attributes](https://factpages.sodir.no/en/wellbore/Attributes).

| Property | Type | Real | Notes |
|---|---|---|---|
| `wellId` | string, unique | yes | `WLB-` + wellbore NPDID |
| `name` | string | yes | Official wellbore name, e.g. `7120/8-1` |
| `uwi` | string | yes | `NPDID-…`; Norway has no UWI, so the national ID stands in |
| `wellType` | string | yes | `wildcat` or `appraisal` (real) |
| `status` | string | yes | e.g. `P&A`, `SUSPENDED`, `JUNKED` |
| `content` | string | yes | Well result: `OIL`, `GAS`, `OIL/GAS`, `GAS/CONDENSATE`, `DRY`, `SHOWS`… |
| `spudDate`, `completionDate` | date | yes | |
| `tdM`, `waterDepthM` | float | yes | Total depth and water depth, metres |
| `latitude`, `longitude` | float | yes | Original ED50 geographic decimal degrees (FactPages wlbGeodeticDatum); retained for Q14, outline containment and OSDU export |
| `latitudeWgs84`, `longitudeWgs84` | float | real SODIR only | Loader-derived approximate WGS 84 decimal degrees for Q7/Q8; see coordinate datum below |
| `basin`, `blockId` | string | yes | Keys copied from the hierarchy, for fast filtering |
| `confidential` | boolean | yes | True when the release date is after the retrieval date |
| `hdp` | boolean | yes | Maximum inclination ≥ 60° |

### Discovery

An official FactPages discovery register entry, kept only when its discovery wellbore is a loaded
Well (587 entries). Multiple discoveries may share a well. Status, including "Included in other
discovery", stays a property; it does not imply additional relationships. This differs from the
well-result definition retained by Q1/Q3/Q9.

| Property | Type | Real | Notes |
|---|---|---|---|
| `discoveryId` | string, unique | yes | `DSC-` + discovery NPDID |
| `name`, `hcType`, `status` | string | yes | FactPages register attributes |
| `discoveryYear` | integer | yes | FactPages discovery year |

### Field

A FactPages field referenced by at least one loaded discovery (134 fields).

| Property | Type | Real | Notes |
|---|---|---|---|
| `fieldId` | string, unique | yes | `FLD-` + field NPDID |
| `name`, `status`, `hcType`, `mainArea` | string | yes | FactPages field attributes |

Both new node types carry `sourceId` and `loadedAt`, like the existing entities.

### Formation

Formation-level lithostratigraphic units.

| Property | Type | Real | Notes |
|---|---|---|---|
| `formationId` | string, unique | yes | `LSU-` + lithostratigraphy NPDID |
| `name` | string | yes | Official name, e.g. `STØ FM` |
| `domainTags` | list of strings | yes | Parent group or subgroup, e.g. `["REALGRUNNEN SUBGP"]`; absent on the 4 formations FactPages gives no parent |
| `geologicalAge`, `lithology` | string | synthetic only | |
| `topDepth_m`, `baseDepth_m` | float | synthetic only | Real depths vary by well, so they live on `PENETRATES` |
| `isReservoir`, `isSource`, `isSeal` | boolean | synthetic only | |
| `avgPorosityPct`, `avgPermMd` | float | synthetic only | |

### Operator

Companies as FactPages records them (legal entities, so Statoil, Equinor and earlier names are separate nodes).
An `:Operator` node is a company, including one appearing only in licence history. Its label alone
does not imply drilling: that role is represented by `DRILLED_BY`.

| Property | Type | Real | Notes |
|---|---|---|---|
| `operatorId` | string, unique | yes | `CMP-` + company NPDID |
| `name` | string | yes | |
| `country` | string | partly | Nation code, e.g. `NO`; absent if unavailable for a history company |
| `type`, `ticker`, `hqCity`, `employeeCount` | various | synthetic only | |

### Survey

Completed 2D, 3D and 4D seismic surveys.

| Property | Type | Real | Notes |
|---|---|---|---|
| `surveyId` | string, unique | yes | `SEA-` + survey NPDID |
| `name` | string | yes | |
| `type` | string | yes | `2D`, `3D`, `4D` |
| `year` | integer | yes | Start year (planned start if no actual start) |
| `basin` | string | yes | Key of the covered Basin |
| `country`, `status` | string | yes | `Norway`, `completed` |
| `acquisitionMethod` | string | yes | `conventional seismic` or `ocean-bottom seismic` |
| `areaKm2` | float | partly | 3D area where FactPages reports it |
| `processingStatus`, `inlineSpacingM`, `crosslineSpacingM`, `confidential` | various | synthetic only | |

### DataSource

| Property | Type | Real | Notes |
|---|---|---|---|
| `sourceId` | string, unique | yes | `SODIR-FACTPAGES` |
| `name`, `url`, `description` | string | yes | Licence: NLOD 2.0 |

## Coordinate datum

`Well.latitude`/`longitude` retain the source ED50 coordinates. Only the real SODIR
loader derives `Well.latitudeWgs84`/`longitudeWgs84`, without changing CSV columns:
approximate WGS 84 coordinates converted from ED50 with [EPSG:1612](https://epsg.io/1612)
(north of 62°N) / [EPSG:1613](https://epsg.io/1613) (south), operation accuracy about
1 m; distances use [Neo4j's spherical point.distance](https://neo4j.com/docs/cypher-manual/5/functions/spatial/).
The operation is selected by ED50 latitude; exact 62.0 uses EPSG:1612. The
conversion assumes zero ellipsoidal height and uses International 1924 geodetic
coordinates, ECEF, Position Vector Helmert and WGS 84 geodetic coordinates.
Nominal operation accuracy does not establish source-position accuracy.
Synthetic wells receive no derived WGS 84 properties. Q7/Q8 use the derived
properties; Q14 and OSDU export retain the originals.

The transform requires ED50 for loaded wells. Blank datums on `30/9-19 A` and
`34/7-29 SR` are inferred only when their coordinates exactly equal those of their
ED50 parents `30/9-19` and `34/7-29 S`, respectively; that evidence is checked on
refresh. Any other unexpected or missing datum fails.

## Relationships

| Relationship | Properties | Count (real) | Built from |
|---|---|---:|---|
| `(Basin)-[:CONTAINS]->(LicenceBlock)` | — | 598 | `LicenceBlock.basinId` |
| `(LicenceBlock)-[:CONTAINS]->(Well)` | — | 2,015 | `wells.csv` `block_id` |
| `(Well)-[:DRILLED_BY]->(Operator)` | `role` (`operator`), `stakePct` (null in real data) | 2,015 | `well_operators.csv` |
| `(Well)-[:PENETRATES]->(Formation)` | `topDepth_m`, `baseDepth_m`, `fluidType`; `netPayM`, `shows`, `swc` synthetic only | 25,347 | `well_formations.csv` |
| `(Survey)-[:COVERS]->(Basin)` | — | 3,179 | `surveys.csv` `basin` |
| `(Survey)-[:ACQUIRED_BY]->(Operator)` | `role` | 3,179 | `survey_operators.csv` |
| `(Operator)-[:OPERATES_IN]->(Basin)` | — | 176 | Derived: basins where the company drilled a well |
| `(Operator)-[:OPERATOR_OF]->(LicenceBlock)` | `validFrom` (date), `validTo` (nullable date) | 1,731 | `licence_operators.csv`: FactPages operatorship periods |
| `(Operator)-[:LICENSEE_OF]->(LicenceBlock)` | `validFrom` (date), `validTo` (nullable date), `interestPct` (float, 0–100) | 18,522 | `licence_licensees.csv`: FactPages licensee periods with equity % |
| `(Well)-[:DISCOVERED]->(Discovery)` | — | 587 | `discoveries.csv`: the register's discovery wellbore |
| `(Discovery)-[:PART_OF]->(Field)` | — | 319 | `discoveries.csv`: only non-empty `field_id` |
| `(Field)-[:OPERATED_BY]->(Operator)` | — | 123 | `fields.csv`: current operator only; 11 fields have no operator ID |
| `(Well)-[:WITHIN_SURVEY_OUTLINE]->(Survey)` | — | 13,173 | `well_survey_outlines.csv`: surface location within the net acquisition outline |

`DRILLED_BY` identifies the company that operated the drilling of that wellbore. It does not
represent equity, the licensee group or today's licence operator.

`OPERATOR_OF` and `LICENSEE_OF` model those licence roles separately, only for the existing
598 licences. Dates are inclusive; a null `validTo` means current. Each relationship is keyed by
company, licence and `validFrom`, with remaining properties updated on reload. The transform rejects
missing start dates, inverted periods, duplicate keys within either history and invalid equity values.
There is no derived current-operator property: query `OPERATOR_OF.validTo IS NULL`.
Refreshes require a fresh database because removed records and period keys are not reconciled.

`OPERATED_BY` represents the current field operator only, with no field operatorship history.
Empty field or operator IDs emit no optional edge. Discovery and field IDs must be non-blank and
unique; discovery wellbore IDs must be non-blank, discovery years integers, and referenced fields
must exist in the source field table. The loader rejects missing relationship endpoints.
Refreshes require a fresh database: changed `PART_OF` and `OPERATED_BY` edges are not reconciled.
Q18's discovery count and earliest year cover loaded register entries only.

`WITHIN_SURVEY_OUTLINE` links a well's surface longitude/latitude to a survey's net acquisition
area, excluding turning area. Outlines and raw well coordinates are both ED50
([FactMaps layer 4008, wkid 4230](https://factmaps.sodir.no/api/rest/services/DataService/Data/MapServer/4008)),
so `WITHIN_SURVEY_OUTLINE` stays on ED50. The transform uses a planar test on lon/lat with straight segments
between FactPages vertices; switch to a geodesic library if outlines with long edges appear.
Outer edges/vertices and hole boundaries count as inside; strict hole interiors count as outside.
No geometry or timing properties are stored in Neo4j. Q19 computes before/same/after spud year
or unknown; survey years may derive from planned dates, so only year-level ordering is known.
Q20 counts distinct 4D recorded outline overlap, not complete coverage.

The [seaArea.zip](https://factpages.sodir.no/downloads/csv/seaArea.zip) net outlines cover
654 of 3,179 loaded surveys (2,525 empty); 508 contain at least one loaded well.
In total, 1,967 of 2,015 wells lie inside at least one outline, producing 13,173 verified
`WITHIN_SURVEY_OUTLINE` relationships. **No link does not mean no seismic coverage.**
The transform rejects missing/duplicate net rows for loaded surveys, malformed non-empty WKT,
and blank, non-numeric or non-finite loaded well coordinates. Empty geometry produces no links.
The loader rejects missing endpoints. Refreshes require a fresh database because changed
coordinates/outlines and removed overlap pairs are not reconciled.

`PENETRATES.topDepth_m` and `baseDepth_m` copy FactPages `lsuTopDepth` and `lsuBottomDepth`:
measured depth along the wellbore from the kelly bushing (mMD RKB). These are FactPages
interpretations and may change. `Well.tdM` has the same kelly-bushing reference, so
`baseDepth_m <= tdM` is a valid check. In deviated wells, faults or salt, a top might not be a true
stratigraphic top. A formation can have several tops in one well; the transform keeps the first one.
`fluidType` holds the well result on the 1,311 formations FactPages names as hydrocarbon-bearing.
Hydrocarbons reported only at group level (e.g. `BRENT GP`) are not pushed down to a single formation.

The synthetic demo (`cypher/03`) also creates `NEAR_WELL`, `OVERLIES` and `JV_PARTNER_WITH`. The real
graph does not store these: distances and drilled formation order are computed at query time instead
(queries Q6–Q8 in `cypher/04_analytical_queries.cypher`).

## Constraints and indexes

From `cypher/01_create_constraints.cypher`:

- **9 uniqueness constraints**, one per node key: `basinId`, `blockId`, `wellId`, `formationId`,
  `operatorId`, `surveyId`, `sourceId`, `discoveryId`, `fieldId`. `MERGE` relies on them to stay idempotent and fast.
- **17 range indexes** on filter properties, for example `Well.basin`, `Well.status`,
  `Well.wellType`, `Survey.type` and `Survey.year`.
- **3 full-text indexes** for fuzzy name search; query them with `db.index.fulltext.queryNodes`.

Known gap: queries look wells up by exact `name` (Q4, Q7), which no range index covers. At 2,015 wells
this costs nothing measurable; at national scale add `CREATE INDEX FOR (w:Well) ON (w.name)`.

## Design decisions

- **Depths on the relationship, not the formation.** A formation's depth differs in every well, so
  the FactPages-reported measured top and base sit on `PENETRATES`.
- **Hierarchy as edges, keys as properties.** `Basin → LicenceBlock → Well` is modelled as edges for
  traversal. `Well.basin` and `Well.blockId` are kept as indexed properties for cheap filters.
- **Derived edges only where they are cheap and exact.** `OPERATES_IN` and `Basin-CONTAINS` are
  derived on load. Distances and drilled formation order are computed in queries, so they can never
  go stale.
- **Source IDs kept.** Every ID embeds the FactPages NPDID, so any node can be traced back to its
  FactPages record.
