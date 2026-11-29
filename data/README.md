# data/

Synthetic geoscience data for the CSV-to-Neo4j load path. The 53 curated nodes come from `cypher/02_load_nodes.cypher`; the generator adds 485 wells for a default total of 500. All well names and UWIs beginning with `SYN-` are unmistakably synthetic. No proprietary data is included.

Regenerate all files deterministically with the defaults (`--wells 500 --seed 42`):

```bash
python pipeline/generate_synthetic_data.py
```

Use `--wells N` (must be greater than 15), `--seed N`, or `--out PATH` to override the defaults. Generated well IDs are stable across seeds.

## Files

| File | Default data rows | Description |
|---|---:|---|
| `data_sources.csv` | 3 | Provenance records |
| `basins.csv` | 5 | Sedimentary basins |
| `licence_blocks.csv` | 6 | Licence blocks and their basin keys |
| `operators.csv` | 8 | Operators and partners |
| `formations.csv` | 10 | Geological formations |
| `surveys.csv` | 6 | Seismic surveys |
| `wells.csv` | 500 | 15 curated wells plus 485 generated wells |
| `well_operators.csv` | 970 | Generated-well `DRILLED_BY` inputs; stakes sum to 100 per well |
| `well_formations.csv` | 1,132 | Generated-well `PENETRATES` inputs with ordered intervals |

Curated-well relationships remain in `cypher/03_load_relationships.cypher`. The two relationship CSVs cover generated wells only; block-to-well `CONTAINS` relationships are derived from `wells.csv`.

Changing `--wells` or `--seed` requires a fresh database before reloading. The loader updates generated relationships but does not delete stale nodes or relationships from a previous dataset.
