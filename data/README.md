# data/

## Real data (default): Norwegian Continental Shelf

Source: [Norwegian Offshore Directorate FactPages](https://factpages.sodir.no), published under the
[Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/en/2.0).
Contains data under the Norwegian licence for Open Government data (NLOD) distributed by the Norwegian Offshore Directorate.
Retrieved 2026-11-29T19:16:47+00:00. Source URLs, SHA-256 checksums of the upstream FactPages downloads and row counts are in `sodir_manifest.json`.

Refresh (downloads to `data/raw/sodir/`, which is git-ignored, then rewrites the CSVs):

```bash
python pipeline/fetch_sodir_data.py            # download + transform
python pipeline/fetch_sodir_data.py --offline  # re-transform existing raw files
```

| File | Rows |
|---|---:|
| `data_sources.csv` | 1 |
| `basins.csv` | 3 |
| `licence_blocks.csv` | 598 |
| `operators.csv` | 198 |
| `formations.csv` | 137 |
| `surveys.csv` | 3,179 |
| `wells.csv` | 2,015 |
| `well_operators.csv` | 2,015 |
| `well_formations.csv` | 25,347 |
| `survey_operators.csv` | 3,179 |

What is kept and how it maps to the graph:

- **Well**: drilled exploration wellbores with a total depth, a known production licence and at least one formation top. `uwi` holds the Norwegian NPDID (Norway has no UWI). `Well.tdM` is the total measured length from the kelly bushing to total depth (driller's depth); `Well.waterDepthM` is the FactPages water depth from mean sea level to the sea floor.
- **Formation**: formation-level lithostratigraphic units; `domain_tags` holds the parent group.
- **Well.content**: the well result FactPages reports (OIL, GAS, OIL/GAS, DRY, SHOWS...).
- **PENETRATES**: `topDepth_m` and `baseDepth_m` (`top_depth_m` and `base_depth_m` in the CSV) copy FactPages `lsuTopDepth` and `lsuBottomDepth`: measured depth along the wellbore from the kelly bushing (mMD RKB). These are FactPages interpretations and may change. `Well.tdM` has the same kelly-bushing reference, so `baseDepth_m <= tdM` is a valid check. In deviated wells, faults or salt, a top might not be a true stratigraphic top. A formation can have several tops in one well; the transform keeps the first one. See the [FactPages wellbore attributes](https://factpages.sodir.no/en/wellbore/Attributes). `fluid_type` is set to the well result when FactPages names that formation as hydrocarbon-bearing (1,311 intervals). Hydrocarbons reported only at group level (e.g. BRENT GP) are not assigned to a formation.
- **LicenceBlock**: production licences (`PL064` etc.). **Basin**: the three NCS main areas.
- **Operator**: drilling operators and survey companies. `DRILLED_BY.stake_pct` is empty: FactPages gives the drilling operator, not equity.
- **Survey**: completed 2D/3D/4D conventional and ocean-bottom seismic surveys, linked to their area and reporting company.

## Synthetic data: `synthetic/`

Hand-written demo nodes from `cypher/02_load_nodes.cypher` plus generated wells, 500 in total.
Generated wells and UWIs start with `SYN-`. Regenerate deterministically with:

```bash
python pipeline/generate_synthetic_data.py   # --wells N (>15), --seed N, --out PATH
```

The hand-written records reuse real basin, field and company names with invented geology; treat them as illustrative only.

Load one dataset per database: `python pipeline/neo4j_loader.py` (real) or `python pipeline/neo4j_loader.py data/synthetic`.
The loader does not delete nodes from a previous dataset.
