# cypher/

> Plain-English version for non-technical readers: [docs/plain/queries.md](../docs/plain/queries.md)

This directory contains all Cypher query scripts for the GeoKnowledgeGraph project.

## Files

| File | Description |
|---|---|
| `01_create_constraints.cypher` | Uniqueness constraints and indexes for all node labels |
| `02_load_nodes.cypher` | Synthetic demo nodes (illustrative; not used by the real-data load) |
| `03_load_relationships.cypher` | Synthetic demo relationships (no-op on the real data) |
| `04_analytical_queries.cypher` | 20 analytical queries over the real NCS graph; all verified on Neo4j 5.26 with the committed data in two fresh Quickstart runs (20/20 PASS each); Q1–Q16 take about 3 s total |

## Running the Scripts

Load the real data with `python pipeline/neo4j_loader.py` (it runs 01 and 03 for you), then run any query from `04_analytical_queries.cypher` in Neo4j Browser at http://localhost:7474.

To load only the synthetic demo by hand: run 01, 02, then 03 in Neo4j Browser.
