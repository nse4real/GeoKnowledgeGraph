# GeoKnowledgeGraph

A production-grade knowledge graph for geoscience data — modelling relationships between seismic surveys, wells, geological formations, operators, and sedimentary basins across five global exploration provinces.

Built to demonstrate graph data modelling, metadata-driven ETL pipeline design, and domain knowledge in oil &amp; gas and frontier exploration data workflows.

---

## Why a graph?

Upstream geoscience data is inherently relational in ways that a tabular schema struggles with. A well does not simply exist in a basin — it was drilled by an operator holding a licence in a specific block, penetrated a sequence of formations at specific depths, and sits within the footprint of a seismic survey acquired years earlier by a JV consortium. A knowledge graph encodes these relationships as first-class citizens, enabling traversal queries that would require four or five joins in a relational schema to express as natural, readable Cypher.

This project demonstrates that capability applied to realistic upstream data.

---

## Stack

| Layer | Technology |
|---|---|
| Graph database | Neo4j 5.x |
| Query language | Cypher |
| Ingestion | Python 3.11, `neo4j` driver |
| Orchestration | Apache Airflow 2.x |
| Environment | Docker Compose |
| Version control | Git |
| Domain | Oil &amp; gas, geoscience, deepwater exploration |

---

## Schema

Seven node types model the full upstream data hierarchy:

```
DataSource
    |
Basin --> LicenceBlock --> Well --> (DRILLED_BY) --> Operator
    |                                  |
Survey --> (COVERS) ----+              +--> (PENETRATES) --> Formation
    |                   |                                       |
    +--> (NEAR_WELL) ---+              Formation --> (OVERLIES) --> Formation
                                                                       |
Operator --> (OPERATES_IN) --> Basin        Operator --> (JV_PARTNER_WITH) --> Operator
```

### Nodes

| Label | Key properties | Count (synthetic dataset) |
|---|---|---|
| `:Basin` | `basinId`, `maturityStatus`, `primaryPlay` | 5 |
| `:LicenceBlock` | `blockId`, `jurisdiction`, `licenceRef` | 6 |
| `:Well` | `wellId`, `uwi`, `wellType`, `status`, `tdM` | 500 |
| `:Formation` | `formationId`, `geologicalAge`, `lithology`, `isReservoir` | 10 |
| `:Survey` | `surveyId`, `type`, `acquisitionMethod`, `areaKm2` | 6 |
| `:Operator` | `operatorId`, `type` (IOC/NOC/Independent) | 8 |
| `:DataSource` | `sourceId`, `url` | 3 |

### Relationships

| Type | Direction | Key properties |
|---|---|---|
| `CONTAINS` | Basin → LicenceBlock → Well | — |
| `DRILLED_BY` | Well → Operator | `role`, `stakePct` |
| `ACQUIRED_BY` | Survey → Operator | `role`, `stakePct` |
| `COVERS` | Survey → Basin | — |
| `NEAR_WELL` | Survey → Well, Well → Well | `distanceKm` |
| `PENETRATES` | Well → Formation | `topDepth_m`, `baseDepth_m`, `netPayM`, `shows`, `fluidType`, `swc` |
| `OVERLIES` | Formation → Formation | `basinContext` |
| `OPERATES_IN` | Operator → Basin | `since`, `acreageKm2` |
| `JV_PARTNER_WITH` | Operator → Operator | `project`, `stakePct`, `since` |

### Schema decisions

**`LicenceBlock` node.** Every real upstream data model has a Basin → Block → Well hierarchy because that is how regulatory bodies (NSTA, NPD, ANP) issue acreage. The draft schema skipped this layer; it has been reinstated.

**`DataSource` node.** Every node carries a `sourceId` property pointing to a `:DataSource` node. This supports provenance queries and mirrors the metadata-driven pipeline design that production ETL systems require.

**`uwi` on `:Well`.** The Universal Well Identifier is a mandatory field in any upstream data system. Its absence from a schema is a red flag to anyone who has worked with PPDM or OSDU data models.

**`acquisitionMethod` on `:Survey`.** Distinguishes towed-streamer, OBN (ocean bottom node) and land vibroseis acquisitions — a distinction that matters for seismic processing and that any geoscience data engineer should know to model.

**`confidential` flag on `:Well` and `:Survey`.** Real upstream data is subject to regulatory confidentiality periods. Modelling this is required for any access-control or data-release workflow.

**`PENETRATES` relationship properties.** `netPayM`, `shows`, `fluidType`, and `swc` (connate water saturation) are the petrophysical attributes that geoscientists need on every well-formation intersection. These live on the relationship, not on either endpoint node, because they are properties of the *intersection*, not of the well or the formation independently.

---

## Analytical queries

`cypher/04_analytical_queries.cypher` holds 14 queries over the real NCS graph. All 14 were run against Neo4j 5.26 with the committed data; each returns in under 350 ms on a laptop. Sample findings below come from those runs.

| # | Question | Cypher feature | Sample finding |
|---|---|---|---|
| Q1 | Wildcat discovery rate by area and decade | Basin→licence→well path, conditional aggregation | Barents Sea: 39% in the 1980s, 52% in the 2010s |
| Q2 | Top hydrocarbon-bearing formations per area | Ordered `collect()[0..5]` top-N | North Sea: Tarbert Fm (76 wells); Norwegian Sea: Garn Fm; Barents Sea: Stø Fm |
| Q3 | Company exploration league table | `WITH ... WHERE` after aggregation | Den norske stats oljeselskap: 268 wells, 63% success |
| Q4 | Stratigraphic column of one well | Relationship properties | 7120/8-1: Torsk → Kveite → Kolmule → … |
| Q5 | Formation depth window per area | `percentileCont` | Kolmule Fm, Barents Sea: median top 676 m (141 wells) |
| Q6 | Which formation sits on which, derived from wells | Ordered `collect` + index pairs | Balder over Sele in 1,099 wells |
| Q7 | Offset wells within 25 km | `point.distance()` computed at query time | 12 offsets around 7120/8-1 |
| Q8 | Dry wildcats closest to a discovery | Spatial nearest neighbour | 7122/7-5 (dry) is 1.6 km from 7122/7-6 (oil/gas) |
| Q9 | Licence scorecard | Hierarchy aggregation | PL 050: 61 wells, 49 discoveries |
| Q10 | Companies that drilled on the same licence | Symmetric pattern, de-duplicated | Statoil entities share up to 17 licences |
| Q11 | Shortest company-to-company route | Bounded `shortestPath()` with path predicate | Lundin → Norsk Hydro in 8 hops |
| Q12 | Seismic acquisition by area, type, decade | Grouped aggregation | 2D dominates the Barents Sea until the 1990s |
| Q13 | Who shoots 4D seismic, and do they drill? | `COUNT {}` subquery | Equinor Energy AS: 74 4D surveys |
| Q14 | Data quality gate | `COUNT {}` checks unwound to rows | 5 formation bases below TD; 1 inverted interval (source data) |

---

## Project structure

```
GeoKnowledgeGraph/
├── cypher/
│   ├── 01_create_constraints.cypher   # Constraints, range indexes, full-text indexes
│   ├── 02_load_nodes.cypher           # MERGE statements for all 7 node types
│   ├── 03_load_relationships.cypher   # MATCH + MERGE for all 9 relationship types
│   └── 04_analytical_queries.cypher   # 14 analytical queries over the real NCS graph
├── data/
│   ├── data_sources.csv
│   ├── basins.csv
│   ├── licence_blocks.csv
│   ├── operators.csv
│   ├── formations.csv
│   ├── surveys.csv
│   ├── wells.csv
│   ├── well_operators.csv
│   └── well_formations.csv
├── pipeline/
│   ├── generate_synthetic_data.py     # Deterministic CSV generator (stdlib only)
│   ├── neo4j_loader.py                # Class-based Python Neo4j ingestion utility
│   └── airflow_dag.py                 # Airflow DAG: validate → constrain → load → verify
├── docker-compose.yml                 # Neo4j + Airflow local environment
├── requirements.txt
└── README.md
```

---

## Getting started

### Prerequisites

- Docker and Docker Compose
- Git

### 1. Clone the repository

```bash
git clone https://github.com/your-username/GeoKnowledgeGraph.git
cd GeoKnowledgeGraph
```

### 2. Start Neo4j

```powershell
$env:NEO4J_PASSWORD = "<choose a password>"
docker compose up -d --wait
```

This starts **Neo4j 5** on `http://localhost:7474` (browser) and `bolt://localhost:7687` (user `neo4j`). Airflow is not in the Compose file; run the DAG on your own Airflow 2.7+ install.

### 3. Get the data

The real Norwegian Continental Shelf CSVs are committed in `data/`. To refresh them from the Norwegian Offshore Directorate FactPages:

```bash
python pipeline/fetch_sodir_data.py
```

A synthetic demo dataset (500 wells, clearly marked `SYN-`) lives in `data/synthetic/`; regenerate it with `python pipeline/generate_synthetic_data.py`.

### 4. Load via Python

```powershell
python -m venv .venv
.venv\Scripts\pip install -r pipeline/requirements.txt
$env:NEO4J_URI = "bolt://localhost:7687"; $env:NEO4J_USER = "neo4j"
.venv\Scripts\python pipeline/neo4j_loader.py                  # real NCS data
.venv\Scripts\python pipeline/neo4j_loader.py data/synthetic   # or the synthetic demo
```

The loader applies constraints, loads nodes and relationships with idempotent `MERGE`, and fails if any well is missing its licence, operator or formation links. Load one dataset per database.

### 5. Load via Airflow DAG

Point the `GEO_KG_PROJECT_ROOT` Airflow Variable at this repository, enable the `geo_knowledge_graph_ingest` DAG, and trigger a run.

### 6. Run analytical queries

Open Neo4j Browser and run any query from `cypher/04_analytical_queries.cypher`. Start with:

```cypher
// Stratigraphic column of a Barents Sea well
MATCH (w:Well {name: '7120/8-1'})-[p:PENETRATES]->(f:Formation)
RETURN f.name, p.topDepth_m, p.baseDepth_m, p.fluidType
ORDER BY p.topDepth_m;
```

---

## Data

**Real data (default, `data/`).** Exploration wellbores, formation tops, production licences, companies and completed seismic surveys from the [Norwegian Offshore Directorate FactPages](https://factpages.sodir.no), used under the [Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/en/2.0). Retrieval time, source URLs and SHA-256 checksums are in `data/sodir_manifest.json`. In this dataset a `Basin` is one of the three NCS main areas (North Sea, Norwegian Sea, Barents Sea) and a `LicenceBlock` is a production licence.

**Synthetic data (`data/synthetic/`, and `cypher/02`/`03`).** Hand-written demo nodes plus generated `SYN-` wells. The hand-written records reuse real basin, field and company names with invented geology and ownership; treat them as illustrative only, not as facts about those fields.

---

## Design notes for engineers

**Why MERGE everywhere?** MERGE makes every load operation idempotent. Rerunning the pipeline after a failure or a data correction does not produce duplicate nodes or edges. This is a non-negotiable requirement for any production ETL that operates on a shared graph.

**Why separate the constraint script from the node load script?** Constraints must exist before MERGE writes happen, otherwise uniqueness is not enforced on the first write. Keeping `01_create_constraints.cypher` as a standalone, always-first script makes the execution order explicit and avoids the class of bugs where a constraint is created after some data has already been written without it.

**Why UNWIND for batch loading in Python?** Sending 500 rows in a single parameterised `UNWIND $rows AS row MERGE ...` statement is roughly 50x faster than 500 individual `session.run()` calls, because it reduces driver round-trips and gives the Neo4j query planner a single execution plan to optimise. The `DEFAULT_BATCH_SIZE` of 500 is a tunable default, not a hard limit.

**Why distances are computed at query time.** The real-data queries (Q7, Q8) build `point()` values from WGS84 coordinates and call `point.distance()`, so no distance is ever typed in by hand. The synthetic demo's `NEAR_WELL` edges in `03_load_relationships.cypher` are illustrative only.

**Why `shortestPath` is bounded.** Unbounded path traversal on a dense graph is a known performance hazard in Neo4j. The variable-length pattern in Q11 carries an explicit upper bound and excludes `Basin` nodes, which would otherwise connect everything in two hops.

---

## Extending the graph

The modular schema makes extensions straightforward:

- **Add a `:Field` node** (named accumulation of wells sharing a trap) and wire `(w:Well)-[:BELONGS_TO]->(fd:Field)`.
- **Add a `:ReservoirFluid` node** (oil / gas / condensate / brine) and connect via `(w:Well)-[:PRODUCED {rateBoepd, waterCut}]->(rf:ReservoirFluid)`.
- **Connect to Elasticsearch** by indexing the `name` and `domainTags` properties of Survey and Formation nodes for full-text catalogue search — mirroring a real Viridien data platform architecture.
- **Ingest NSTA open data** by pointing the CSVs at the NSTA Data Centre exports and adjusting column mappings in `neo4j_loader.py`.

---

## Requirements

```
neo4j>=5.14.0
apache-airflow>=2.8.0
apache-airflow-providers-neo4j>=3.3.0
```

---

## Licence

MIT. All synthetic data is freely reusable.
