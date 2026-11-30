# GeoKnowledgeGraph

[![CI](https://github.com/nse4real/GeoKnowledgeGraph/actions/workflows/ci.yml/badge.svg)](https://github.com/nse4real/GeoKnowledgeGraph/actions/workflows/ci.yml)

> Plain-English version for non-technical readers: [docs/plain/README.md](docs/plain/README.md)

A knowledge graph of real open geoscience data for one jurisdiction, the Norwegian Continental Shelf (NCS), published by the Norwegian Offshore Directorate. It models the three NCS main areas as `:Basin` nodes and production licences as `:LicenceBlock` nodes, alongside exploration wellbores, official discovery register entries, fields with current operators, formation tops, companies, licence operatorship and licensee histories with equity percentages, and seismic surveys.

See [five reproducible findings](docs/FINDINGS.md) for snapshot-backed exploration and seismic results.
Small [OSDU export](exports/osdu/README.md) of wellbores, drilling operators and formation tops, validated against pinned OSDU schemas v0.30.1.

![Dragging the Gullfaks Sør field graph in Neo4j Browser](docs/img/graph-explore.gif)

Built to demonstrate graph data modelling, metadata-driven ETL pipeline design, and domain knowledge in oil &amp; gas and frontier exploration data workflows.

## Quickstart

From a checkout, with Docker running, Docker Compose and Python 3.12 on PATH:

```powershell
# Windows PowerShell 5.1 (run in your current shell)
.\quickstart.ps1
```

```bash
# Linux/macOS with PowerShell 7 installed
pwsh ./quickstart.ps1
```

The script **resets the `geokg-quickstart` project's containers and data volume on every run**, starts Neo4j 5.26 with APOC, creates `.venv` if needed, installs `pipeline/requirements.txt`, runs unit tests, loads the committed NCS data, and compares the analytical queries with `cypher/expected_results.json`. Ports 7474 and 7687 must be free; stop any other Neo4j using them first. Airflow is optional and its parse test skips locally when it is not installed; CI runs it separately with Airflow 2.10.5.

All 20 queries were verified on Neo4j 5.26 with the committed data in two fresh Quickstart runs (20/20 PASS each). See [data/README.md](data/README.md) for the refreshed snapshot counts.

Open [Neo4j Browser](http://localhost:7474) and sign in as `neo4j`. The script generates a password only when `NEO4J_PASSWORD` is unset. It keeps the password in `$env:NEO4J_PASSWORD` in the running shell, without printing it or writing a password file. You can set that environment variable beforehand to choose your own. On Linux/macOS, `pwsh ./quickstart.ps1` exits its child shell at completion; preset `NEO4J_PASSWORD` in the parent shell if you need to sign in afterwards.

To stop Neo4j and remove the Quickstart data volume:

```powershell
.\quickstart.ps1 -Down          # Windows
pwsh ./quickstart.ps1 -Down     # Linux/macOS
```

To deliberately refresh the query snapshot after loading the real data, run `.venv/Scripts/python pipeline/verify_queries.py --write` in the same Windows shell (use `.venv/bin/python` on Linux/macOS). Then run `.venv/Scripts/python pipeline/render_findings.py` to regenerate `docs/FINDINGS.md`. Review both diffs, then rerun Quickstart to verify it. Q11 compares route length, endpoints, and hop count because several shortest paths can exist.

---

## Why a graph?

Upstream geoscience data is inherently relational in ways that a tabular schema struggles with. A well does not simply exist in an NCS main area — it was drilled by a company within a production licence and penetrated a sequence of formations at reported measured depths. Wells can be compared by their surface coordinates, while seismic surveys connect separately to their NCS main area and reporting company. A knowledge graph encodes these relationships as first-class citizens, enabling traversal queries that would require four or five joins in a relational schema to express as natural, readable Cypher.

This project demonstrates that capability applied to real open NCS data.

---

## Stack

| Layer | Technology |
|---|---|
| Graph database | Neo4j 5.x |
| Query language | Cypher |
| Ingestion | Python 3.12, `neo4j` driver |
| Orchestration | Apache Airflow 2.10.5 (optional) |
| Environment | Docker Compose |
| Version control | Git |
| Domain | Oil &amp; gas, geoscience, deepwater exploration |

---

## Schema

Nine node types and thirteen relationship types, including `WITHIN_SURVEY_OUTLINE` (13,173 relationships). Existing counts below are verified loads on Neo4j 5.26: 587 register entries whose discovery wellbore is loaded, 134 referenced fields and 358 companies total. Full property tables, constraints and design decisions: [`schema/graph_schema.md`](schema/graph_schema.md). Source: [FactPages discovery and field tables](https://factpages.sodir.no).

```mermaid
graph LR
    Basin["Basin<br/>3"] -- "CONTAINS" --> LicenceBlock["LicenceBlock<br/>598"]
    LicenceBlock -- "CONTAINS" --> Well["Well<br/>2,015"]
    Well -- "DRILLED_BY" --> Operator["Operator (company)<br/>358"]
    Well -- "DISCOVERED (587)" --> Discovery["Discovery<br/>587"]
    Discovery -- "PART_OF (319)" --> Field["Field<br/>134"]
    Field -- "OPERATED_BY (123, current)" --> Operator
    Well -- "PENETRATES (25,347)<br/>top, base, fluid" --> Formation["Formation<br/>137"]
    Survey["Survey<br/>3,179"] -- "COVERS" --> Basin
    Survey -- "ACQUIRED_BY" --> Operator
    Well -- "WITHIN_SURVEY_OUTLINE (13,173)" --> Survey
    Operator -- "OPERATES_IN" --> Basin
    Operator -- "OPERATOR_OF (1,731)<br/>validFrom, validTo" --> LicenceBlock
    Operator -- "LICENSEE_OF (18,522)<br/>validFrom, validTo, interestPct" --> LicenceBlock
```

Key decisions:

- **Formation depths live on `PENETRATES`.** A formation's depth differs in every well, so the FactPages-reported measured top and base are properties of the well–formation intersection.
- **`Basin → LicenceBlock → Well` hierarchy.** Regulators award acreage as licences, so queries can roll wells up by licence and area.
- **Distances and drilled formation order are computed in queries**, from coordinates and tops, so they never go stale.
- **Provenance.** Every node carries a `sourceId`, and each domain-node ID embeds its FactPages NPDID. `data/sodir_manifest.json` records URLs, retrieval time and SHA-256 checksums of the upstream FactPages downloads.
- **`uwi` on `Well`** holds the Norwegian NPDID, because Norway does not use UWIs.
- **`:Operator` means company.** `DRILLED_BY` identifies a well's drilling company; `OPERATOR_OF` records licence operatorship periods and `LICENSEE_OF` records licensee periods with equity %. Period ends are inclusive; an absent `validTo` means current. Companies appearing only in licence history need no drilling or survey links.
- **Official register entries are `:Discovery` nodes.** `DISCOVERED` links the discovery wellbore; several entries can share one well. `PART_OF` links an entry to its FactPages `:Field` when supplied. `OPERATED_BY` is the field's current operator only, with no history. Status (including "Included in other discovery") stays a property. Refreshes require a fresh database because changed `PART_OF` and `OPERATED_BY` edges are not reconciled.

The synthetic demo (`cypher/02`, `03`) uses the same labels plus illustrative `NEAR_WELL`, `OVERLIES` and `JV_PARTNER_WITH` edges.

`WITHIN_SURVEY_OUTLINE` means the well's surface location lies within a survey's net acquisition outline, excluding the turning area. Outer and hole boundaries count as inside; hole interiors count as outside. The [outline source](https://factpages.sodir.no/downloads/csv/seaArea.zip) has net outlines for 654 of the 3,179 loaded surveys; 508 contain at least one loaded well, and 1,967 of 2,015 wells lie inside at least one outline. **No link does not mean no seismic coverage.** Outlines and raw well coordinates are both ED50 ([FactMaps layer 4008, wkid 4230](https://factmaps.sodir.no/api/rest/services/DataService/Data/MapServer/4008)), so `WITHIN_SURVEY_OUTLINE` stays on ED50. Geometry stays in ignored raw downloads; only computed pairs enter the graph. Refreshes require a fresh database because old overlap edges are not removed.

---

## Analytical queries

`cypher/04_analytical_queries.cypher` holds 20 queries over the real NCS graph. All 20 were verified on Neo4j 5.26 with the committed data in two fresh Quickstart runs (20/20 PASS each). Q1–Q16 run in about 3 s in total; Q1–Q14 each return in under 350 ms on a laptop. Their sample findings below come from those runs. Q17 compares discovery definitions; Q18 ranks fields by loaded register entries.

See [docs/FINDINGS.md](docs/FINDINGS.md) for five reproducible findings with denominators and caveats.

In Q1/Q3/Q9 (and the spatial comparison in Q8), a discovery remains a wellbore whose FactPages-reported result (content) is OIL, GAS, OIL/GAS, GAS/CONDENSATE or OIL/GAS/CONDENSATE. A `:Discovery` instead represents an official FactPages discovery register entry. Q17 counts distinct wells in both definitions, well result only, or register only; Q18 counts only loaded register entries and their earliest discovery year, not the entire register.

| # | Question | Cypher feature | Sample finding |
|---|---|---|---|
| Q1 | Wildcat discovery rate by area and decade — share of wildcats that are discoveries under the repository definition, not a formal discovery count | Basin→licence→well path, conditional aggregation | Barents Sea: 39% in the 1980s, 52% in the 2010s |
| Q2 | Top hydrocarbon-bearing formations per area — formation-level only; group-level hydrocarbon reports are not counted | Ordered `collect()[0..5]` top-N | North Sea: Tarbert Fm (76 wells); Norwegian Sea: Garn Fm; Barents Sea: Stø Fm |
| Q3 | Company exploration league table — companies are drilling operators (legal entities), not equity holders; discovery uses the repository definition | `WITH ... WHERE` after aggregation | Den norske stats oljeselskap: 268 wells, 63% success |
| Q4 | Stratigraphic column of one well | Relationship properties | 7120/8-1: Torsk → Kveite → Kolmule → … |
| Q5 | Formation depth window per area | `percentileCont` | Kolmule Fm, Barents Sea: median top 676 m (141 wells) |
| Q6 | Most common drilled succession — formation B directly below formation A in the drilled order; not proof of stratigraphic superposition (deviation, faults, repeats); tied tops are ordered by name, an approximation | Ordered `collect` + index pairs | Balder directly above Sele in the drilled order in 1,099 wells |
| Q7 | Offset wells within 25 km — distance on approximate WGS 84 surface coordinates converted from ED50 (see datum note below), not seismic coverage or reservoir connectivity | `point.distance()` computed at query time | 12 offsets around 7120/8-1 |
| Q8 | Dry Barents Sea wildcats closest to a discovery under the repository definition — distance on approximate WGS 84 surface coordinates converted from ED50 (see datum note below), not seismic coverage or reservoir connectivity | Spatial nearest neighbour | 7122/7-5 (dry) is 1.6 km from 7122/7-6 (oil/gas) |
| Q9 | Licence scorecard — discoveries use the repository definition | Hierarchy aggregation | PL 050: 61 wells, 49 discoveries |
| Q10 | Companies that drilled on the same licence | Symmetric pattern, de-duplicated | Statoil entities share up to 17 licences |
| Q11 | Shortest company-to-company route | Bounded `shortestPath()` with path predicate | Lundin → Norsk Hydro in 8 hops |
| Q12 | Seismic acquisition by area, type, decade | Grouped aggregation | 2D dominates the Barents Sea until the 1990s |
| Q13 | Which companies report 4D seismic, and did they operate exploration drilling? | `COUNT {}` subquery | Equinor Energy AS: 74 4D surveys |
| Q14 | Data quality gate (eight report-only checks) | `COUNT {}` checks unwound to rows | 5 formation bases below TD; 1 inverted interval (source data) |
| Q15 | Operatorship timeline of one licence | Temporal relationship properties | PL 001: five operatorship periods, from Esso Exploration and Production Norway A/S (1965-09-01) to Vår Energi ASA (current, since 2022-01-28) |
| Q16 | Partner network of overlapping licensee periods | Inclusive interval overlap, distinct licence count | Norsk Hydro Produksjon AS and Den norske stats oljeselskap a.s: 129 shared licences with overlapping licensee periods |
| Q17 | Discovery definition check across loaded wells | `EXISTS {}`, distinct wells, zero-count categories | 583 wells under both definitions; 593 well-result only; 1 register only |
| Q18 | Fields ranked by loaded discovery register entries, with current operator and earliest loaded discovery year | Distinct aggregation, optional operator, deterministic top 15 | Gullfaks Sør: 15 entries (earliest 1978), Oseberg Sør: 13, Oseberg: 12; all operated by Equinor Energy AS |
| Q19 | Survey outlines at one well location over time; survey year may come from planned dates, so timing is year-level only | Outline relationship, before/same/after spud year or unknown | 31/2-1: 8 outlines, all after the spud year, from ST09251 (4D, 2009) to CGG21001 (3D, 2021) |
| Q20 | Well locations with most distinct 4D recorded outline overlap, not complete coverage | Distinct aggregation, first/last year, deterministic top 15 | Block 25/11 leads: 25/11-27 and 25/11-3 each lie within 31 distinct 4D outlines (2009–2026) |

**Datum note (Q7/Q8).** The real-data loader retains ED50 `latitude`/`longitude` and derives `latitudeWgs84`/`longitudeWgs84`: approximate WGS 84 coordinates converted from ED50 with [EPSG:1612](https://epsg.io/1612) (north of 62°N) / [EPSG:1613](https://epsg.io/1613) (south), operation accuracy about 1 m; distances use [Neo4j's spherical point.distance](https://neo4j.com/docs/cypher-manual/5/functions/spatial/). The switch uses ED50 latitude, with exact 62.0 assigned to EPSG:1612. Operation accuracy does not establish source-position accuracy. Synthetic data gets no WGS 84 properties. The transform accepts the two blank source datums `30/9-19 A` and `34/7-29 SR` only while their coordinates equal their ED50 parents `30/9-19` and `34/7-29 S`; other unexpected or missing datums fail.

---

## Ask the graph (MCP)

The repository ships a stdio [MCP](https://modelcontextprotocol.io) server, `pipeline/mcp_server.py`, that lets any MCP client (Claude Code, Kimi, or another agent) answer natural-language questions against the live graph. There is no LLM and no API key in the repository: the agent in your client reads the schema, picks one of the 20 curated catalogue queries or writes its own Cypher, and the server executes it under guard. Every result includes the exact Cypher text and parameters that ran, so answers stay auditable.

The server exposes four tools:

| Tool | What it does |
|---|---|
| `get_schema` | Returns `schema/graph_schema.md` plus the query-file header notes and [repository glossary](schema/glossary.md) (business meanings, graph patterns and catalogue links). |
| `list_queries` | Lists the 20 curated queries with titles and parameter defaults. |
| `run_query` | Runs one catalogue query by id, with optional parameter overrides validated against the defaults. |
| `run_cypher` | Runs free-form read-only Cypher under the guard. |

**Read-only enforcement.** Neo4j Community Edition has no role-based access control, so a read-only database user cannot be created; the server enforces read-only in code instead. Text-level checks reject empty or oversized queries, `EXPLAIN`/`PROFILE`, and any `apoc.` reference (APOC functions can run Cypher from a string, which would hide `LOAD CSV` from the planner). An `EXPLAIN` probe then rejects anything whose plan is not a pure read or contains a procedure call or `LOAD CSV` — procedure calls are refused with a pointer to `get_schema`/`list_queries`. Execution happens on a `READ_ACCESS` session inside a single unmanaged transaction with a server-side 10-second timeout, so Neo4j itself refuses writes and runaway queries. Results are capped at 200 rows with a `truncated` flag, and driver errors are reported by exception type and Neo4j error code only, never full connection details.

**Unknown-name diagnostics.** Results include `warnings` with Neo4j's unknown label, relationship type and property key diagnostics (`code`, `description`, `position`), captured from the existing EXPLAIN probe; the query still runs. Positions refer to the EXPLAIN text, including its prefix. This surfaces Neo4j's diagnostics, which do not validate business meanings or label-specific property usage. See [Neo4j notifications](https://neo4j.com/docs/status-codes/current/notifications/all-notifications/).

**Limits.** 10 s per query, 200 rows per result, 5,000 characters of Cypher text.

**Claude Code setup.** Run from the Quickstart PowerShell shell, which already holds the random password in `$env:NEO4J_PASSWORD`:

```powershell
claude mcp add geokg --env NEO4J_URI=bolt://localhost:7687 --env NEO4J_USER=neo4j --env "NEO4J_PASSWORD=$env:NEO4J_PASSWORD" -- "$PWD\.venv\Scripts\python.exe" "$PWD\pipeline\mcp_server.py"
```

On Linux/macOS use `.venv/bin/python`; the client stores the password in its own local configuration, so never commit or share that file.

**Evaluation.** `eval/qa_pairs.json` holds 52 question/answer pairs over the pinned snapshot (every query except Q11, ten with non-default parameters). `pipeline/verify_qa.py` re-runs every pair against the live graph and must pass 100%; it also re-scores recorded model-written Cypher when present. All 52 catalogue answers pass. Model-written Cypher (GPT-6.1 Sol via the Codex CLI, 2026-11-30, one shot per question with no retries, given only the `get_schema` text and the question) scores **50/52**. The first scoring was 43/52; ten pairs were then corrected for answer shape only (extra expected columns, one row versus five rows, and tie order on rounded distances), without changing any model Cypher, as recorded in the file's `scoring_note`. The two misses are E23 (a tie at the 15-row cutoff) and E34 (at that time, the data-quality checks were defined only in the catalogue). This historical v1.0.0 run predates the glossary and derived WGS 84 properties; later executions against v1.1 data are replays, not a new blind evaluation. This is one model in one run, so treat the score as a smoke signal, not a benchmark.

---

## Project structure

```
GeoKnowledgeGraph/
├── cypher/
│   ├── 01_create_constraints.cypher   # Constraints, range indexes, full-text indexes
│   ├── 02_load_nodes.cypher           # MERGE statements for all 7 node types
│   ├── 03_load_relationships.cypher   # MATCH + MERGE for all 9 relationship types
│   └── 04_analytical_queries.cypher   # 20 analytical queries over the real NCS graph
├── data/
│   ├── data_sources.csv
│   ├── basins.csv
│   ├── licence_blocks.csv
│   ├── operators.csv
│   ├── formations.csv
│   ├── surveys.csv
│   ├── wells.csv
│   ├── well_operators.csv
│   ├── well_formations.csv
│   ├── discoveries.csv                # 587 loaded-well register entries
│   ├── fields.csv                     # 134 referenced fields, current operator only
│   ├── licence_operators.csv          # 1,731 operatorship periods
│   └── licence_licensees.csv          # 18,522 licensee periods
├── eval/
│   └── qa_pairs.json                  # 52 Q&A pairs; model Cypher filled by the reviewer
├── exports/                            # Small OSDU sample and mapping notes
├── pipeline/
│   ├── generate_synthetic_data.py     # Deterministic CSV generator (stdlib only)
│   ├── neo4j_loader.py                # Class-based Python Neo4j ingestion utility
│   ├── geokg_qa.py                    # Query catalogue, read-only guard, answer scoring
│   ├── mcp_server.py                  # stdio MCP server: get_schema, list_queries, run_query, run_cypher
│   ├── verify_qa.py                   # Live guard checks and eval-set verification (--write to regenerate)
│   ├── test_geokg_qa.py               # Offline unit tests for the above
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
git clone https://github.com/nse4real/GeoKnowledgeGraph.git
cd GeoKnowledgeGraph
```

### 2. Start Neo4j

```powershell
$env:NEO4J_PASSWORD = "<choose a password>"
docker compose up -d --wait
```

This starts **Neo4j 5** on `http://localhost:7474` (browser) and `bolt://localhost:7687` (user `neo4j`). Airflow is not in the Compose file; the optional DAG is tested with Airflow 2.10.5.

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

The loader applies constraints, loads nodes and relationships with idempotent `MERGE`, and fails if any well is missing its licence, operator or formation links. Licence-history CSVs are loaded when supplied (the synthetic demo has none); missing relationship endpoints fail the load. Load one dataset per database. Refreshes require a fresh database because the loader does not reconcile removed records or periods.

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

**Real data (default, `data/`).** Exploration wellbores, formation tops, production licences, companies and completed seismic surveys from the [Norwegian Offshore Directorate FactPages](https://factpages.sodir.no), used under the [Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/en/2.0). Retrieval time, source URLs and SHA-256 checksums of the upstream FactPages downloads are in `data/sodir_manifest.json`. In this dataset a `Basin` is one of the three NCS main areas (North Sea, Norwegian Sea, Barents Sea) and a `LicenceBlock` is a production licence.

**Synthetic data (`data/synthetic/`, and `cypher/02`/`03`).** Hand-written demo nodes plus generated `SYN-` wells. The hand-written records reuse real basin, field and company names with invented geology and ownership; treat them as illustrative only, not as facts about those fields.

---

## Design notes for engineers

**Why MERGE everywhere?** MERGE makes every load operation idempotent. Rerunning the pipeline after a failure or a data correction does not produce duplicate nodes or edges. This is a non-negotiable requirement for any production ETL that operates on a shared graph.

**Why separate the constraint script from the node load script?** Constraints must exist before MERGE writes happen, otherwise uniqueness is not enforced on the first write. Keeping `01_create_constraints.cypher` as a standalone, always-first script makes the execution order explicit and avoids the class of bugs where a constraint is created after some data has already been written without it.

**Why UNWIND for batch loading in Python?** Sending 500 rows in a single parameterised `UNWIND $rows AS row MERGE ...` statement is roughly 50x faster than 500 individual `session.run()` calls, because it reduces driver round-trips and gives the Neo4j query planner a single execution plan to optimise. The `DEFAULT_BATCH_SIZE` of 500 is a tunable default, not a hard limit.

**Why distances are computed at query time.** Q7/Q8 build `point()` values from the loader-derived `Well.latitudeWgs84`/`longitudeWgs84`: approximate WGS 84 coordinates converted from ED50 with EPSG:1612 (north of 62°N) / EPSG:1613 (south), operation accuracy about 1 m; distances use Neo4j's spherical point.distance. See the datum note above for sources and boundary policy. The synthetic demo's `NEAR_WELL` edges in `03_load_relationships.cypher` are illustrative only.

**Why `shortestPath` is bounded.** Unbounded path traversal on a dense graph is a known performance hazard in Neo4j. The variable-length pattern in Q11 carries an explicit upper bound and excludes `Basin` nodes, which would otherwise connect everything in two hops.

---

## Extending the graph

The modular schema makes extensions straightforward:

- **Add a `:ReservoirFluid` node** (oil / gas / condensate / brine) and connect via `(w:Well)-[:PRODUCED {rateBoepd, waterCut}]->(rf:ReservoirFluid)`.
- **Connect to Elasticsearch** by indexing the `name` and `domainTags` properties of Survey and Formation nodes for full-text catalogue search — mirroring a real Viridien data platform architecture.
- **Ingest NSTA open data** by pointing the CSVs at the NSTA Data Centre exports and adjusting column mappings in `neo4j_loader.py`.

---

## Requirements

```
neo4j>=5.20,<6
```

Install these from `pipeline/requirements.txt`. The optional DAG uses the Neo4j driver directly and needs Airflow separately on Linux/macOS; CI installs `apache-airflow==2.10.5` with its [Python 3.12 constraints](https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.12.txt). Configure `GEO_KG_PROJECT_ROOT` and `NEO4J_*` as Airflow Variables (or `AIRFLOW_VAR_*` environment variables). `NEO4J_PASSWORD` is required at task runtime; parsing the DAG needs no secrets or metadata database.

---

## Licence

- Code: [MIT](LICENSE).
- Real NCS data (`data/*.csv` and `data/sodir_manifest.json`): [NLOD 2.0](https://data.norge.no/nlod/en/2.0). The CSVs are a filtered, transformed extract of FactPages; changes are described in [data/README.md](data/README.md). Contains data under the Norwegian licence for Open Government data (NLOD) distributed by the Norwegian Offshore Directorate. Source: [FactPages](https://factpages.sodir.no).
- `data/synthetic/` is illustrative data authored and generated in this repository; MIT like the code.
