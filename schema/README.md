# schema/

> Plain-English version for non-technical readers: [docs/plain/schema-folder.md](../docs/plain/schema-folder.md)

| File | Description |
|---|---|
| [`graph_schema.md`](graph_schema.md) | Diagram (Mermaid, renders on GitHub), every node and relationship property, constraints, indexes and design decisions |

## Graph model overview

Seven node types, all checked against a live Neo4j 5.26 load of the real data:

- `:Basin`: in the real data, the three Norwegian Continental Shelf main areas
- `:LicenceBlock`: production licences
- `:Well`: drilled exploration wellbores, with result (oil, gas, dry...)
- `:Formation`: formation-level lithostratigraphic units
- `:Operator`: companies that drilled wells or acquired surveys
- `:Survey`: completed 2D/3D/4D seismic surveys
- `:DataSource`: where the data came from (Sodir FactPages, NLOD 2.0)

Six relationship types connect them: `CONTAINS` (used twice: area to licence, licence to well), `DRILLED_BY`, `PENETRATES` (with per-well formation depths), `COVERS`, `ACQUIRED_BY` and `OPERATES_IN`.
