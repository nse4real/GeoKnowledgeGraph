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

The graph answers questions that are expensive or awkward in a relational schema:

| Query | Type | Cypher feature |
|---|---|---|
| Wells within 50 km of a given survey with confirmed shows | Proximity + filter | Relationship property filter |
| Well clusters within 10 km of an anchor well | Spatial proximity | Undirected traversal |
| Formations penetrated by 2+ wells, ranked by average net pay | Aggregation | `WITH ... WHERE` (HAVING equivalent) |
| Full stratigraphic column, top to base | Recursive | Variable-length `[:OVERLIES*0..10]` |
| Active production wells in reservoir-quality formations | Multi-filter join | Two-node + relationship property filter |
| Operator JV network — direct and second-degree partners | Network | `[:JV_PARTNER_WITH*1..2]` |
| All wells drilled by an operator's JV cluster | Multi-hop | Mixed relationship types |
| Survey coverage by operator type across frontier basins | Aggregation | Three-hop + GROUP BY |
| Basin scorecard — wells, surveys, operators, avg pay | Portfolio summary | Four-way `OPTIONAL MATCH` |
| Data provenance audit by source feed | Lineage | Polymorphic cross-label count |
| Shortest connection between two operators | Path-finding | `shortestPath()` |
| All JV paths between two operators | Network analysis | `allShortestPaths()` |

---

## Project structure

```
GeoKnowledgeGraph/
├── cypher/
│   ├── 01_create_constraints.cypher   # Constraints, range indexes, full-text indexes
│   ├── 02_load_nodes.cypher           # MERGE statements for all 7 node types
│   ├── 03_load_relationships.cypher   # MATCH + MERGE for all 9 relationship types
│   └── 04_analytical_queries.cypher   # 12 annotated analytical Cypher queries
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
// Which formations does each active producer penetrate?
MATCH (w:Well)-[p:PENETRATES]->(f:Formation)
WHERE w.status = 'active' AND f.isReservoir = true AND p.netPayM > 0.0
RETURN w.name, f.name, p.netPayM, p.fluidType
ORDER BY p.netPayM DESC;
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

**Why `NEAR_WELL` stored as pre-computed distances rather than computed at query time?** For this portfolio graph the data volume is small enough that either approach works. The comment in `03_load_relationships.cypher` shows the production `point.distance()` query that would replace the static edges in a larger deployment where coordinates are stored as Neo4j `point()` types.

**Why `allShortestPaths` is bounded.** Unbounded path traversal on a dense graph is a known performance hazard in Neo4j. All variable-length patterns in `04_analytical_queries.cypher` carry explicit upper bounds `[*1..N]` to prevent runaway query plans.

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
