# data/

## Real data (default): Norwegian Continental Shelf

Source: [Norwegian Offshore Directorate FactPages](https://factpages.sodir.no), published under the
[Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/en/2.0).
Contains data under the Norwegian licence for Open Government data (NLOD) distributed by the Norwegian Offshore Directorate.
Retrieved 2026-11-29T22:07:05+00:00. Source URLs, SHA-256 checksums of the upstream FactPages downloads and row counts are in `sodir_manifest.json`.

Refresh (downloads to `data/raw/sodir/`, which is git-ignored, then rewrites the CSVs):

```bash
python pipeline/fetch_sodir_data.py            # download + transform
python pipeline/fetch_sodir_data.py --offline  # re-transform existing raw files
```

The refresh changed no existing CSVs; `operators.csv` is unchanged (358 companies). New files are `discoveries.csv` (587 rows) and `fields.csv` (134 rows). The fresh Neo4j load verified 358 Operator nodes, 1,731 `OPERATOR_OF` and 18,522 `LICENSEE_OF` relationships. Existing rows must remain unchanged, with only additions allowed in `operators.csv`. Refreshes require a fresh database. After loading it, run `pipeline/verify_queries.py --write` and review the snapshot diff. Q1–Q16 results are unchanged; all 18 queries passed in two fresh Quickstart runs (18/18 PASS each).

| File | Rows |
|---|---:|
| `data_sources.csv` | 1 |
| `basins.csv` | 3 |
| `licence_blocks.csv` | 598 |
| `operators.csv` | 358 |
| `formations.csv` | 137 |
| `surveys.csv` | 3,179 |
| `wells.csv` | 2,015 |
| `well_operators.csv` | 2,015 |
| `well_formations.csv` | 25,347 |
| `survey_operators.csv` | 3,179 |
| `licence_operators.csv` | 1,731 |
| `licence_licensees.csv` | 18,522 |
| `discoveries.csv` | 587 |
| `fields.csv` | 134 |

The fresh Neo4j 5.26 load verified 587 Discovery nodes, 134 Field nodes, 587 `DISCOVERED`,
319 `PART_OF` and 123 `OPERATED_BY` relationships. Eleven of the 134 fields have no current
operator in FactPages.

What is kept and how it maps to the graph:

- **Well**: drilled exploration wellbores with a total depth, a known production licence and at least one formation top. `uwi` holds the Norwegian NPDID (Norway has no UWI). `Well.tdM` is the total measured length from the kelly bushing to total depth (driller's depth); `Well.waterDepthM` is the FactPages water depth from mean sea level to the sea floor.
- **Formation**: formation-level lithostratigraphic units; `domain_tags` holds the parent group.
- **Well.content**: the well result FactPages reports (OIL, GAS, OIL/GAS, DRY, SHOWS...).
- **Discovery** (`discoveries.csv`): an official FactPages `discovery` register entry, filtered to loaded discovery wellbores. Columns: `discovery_id` (`DSC-<NPDID>`), `name`, `well_id`, `discovery_year`, `hc_type`, `status`, optional `field_id`, `source_id`. `DISCOVERED` links the discovery wellbore to the entry; multiple entries may share a well. Status, including "Included in other discovery", remains a property. Q1/Q3/Q9 retain the existing well-result definition; Q17 compares distinct wells across the two definitions.
- **Field** (`fields.csv`): a FactPages `field` referenced by a kept discovery. Columns: `field_id` (`FLD-<NPDID>`), `name`, `status`, `hc_type`, `main_area`, optional `operator_id`, `source_id`. `PART_OF` links discoveries with a field ID; `OPERATED_BY` records the current field operator only, with no history. Eleven of the 134 fields have no company ID and emit no operator edge. Missing companies are added using the field company name and the company table's country code when available, preserving existing company rows. Q18 counts loaded register entries and their earliest discovery year only.
- **Register validation**: blank required discovery, discovery-wellbore or field NPDIDs, duplicate discovery or field IDs, non-integer discovery years, and referenced fields absent from the field table fail the transform. Empty optional IDs emit no edge. Missing relationship endpoints fail loading. The CLI skips the new files only when both are absent (synthetic demo); exactly one absent fails, and empty-but-present files load without rows. The real-data DAG requires both files.
- **PENETRATES**: `topDepth_m` and `baseDepth_m` (`top_depth_m` and `base_depth_m` in the CSV) copy FactPages `lsuTopDepth` and `lsuBottomDepth`: measured depth along the wellbore from the kelly bushing (mMD RKB). These are FactPages interpretations and may change. `Well.tdM` has the same kelly-bushing reference, so `baseDepth_m <= tdM` is a valid check. In deviated wells, faults or salt, a top might not be a true stratigraphic top. A formation can have several tops in one well; the transform keeps the first one. See the [FactPages wellbore attributes](https://factpages.sodir.no/en/wellbore/Attributes). `fluid_type` is set to the well result when FactPages names that formation as hydrocarbon-bearing (1,311 intervals). Hydrocarbons reported only at group level (e.g. BRENT GP) are not assigned to a formation.
- **LicenceBlock**: production licences (`PL064` etc.). **Basin**: the three NCS main areas.
- **Operator**: a company, including drilling operators, survey companies and companies appearing only in licence history. Existing company rows are preserved; new companies use `CMP-<company NPDID>`, the history's company name, and a country code from the company table when available. `DRILLED_BY.stakePct` stays empty: equity is recorded on `LICENSEE_OF.interestPct` instead.
- **OPERATOR_OF** (`licence_operators.csv`): FactPages `licence_oper_hst` operatorship periods, linked by licence NPDID to the 598 licences already selected for the graph. Columns: `licence_id` (block ID), `operator_id`, `valid_from`, `valid_to`.
- **LICENSEE_OF** (`licence_licensees.csv`): FactPages `licence_licensee_hst` licensee periods with equity %. The same four columns plus `interest_pct` (0–100). Both history files use ISO dates; empty `valid_to` becomes null (current), and end dates are inclusive. Missing start dates, inverted periods, duplicate company/licence/start keys within either table, and invalid equity values fail the transform. Each relationship is merged by company, licence and `validFrom`; the other properties are updated on reload.
- **Survey**: completed 2D/3D/4D conventional and ocean-bottom seismic surveys, linked to their area and reporting company.

## Synthetic data: `synthetic/`

Hand-written demo nodes from `cypher/02_load_nodes.cypher` plus generated wells, 500 in total.
Generated wells and UWIs start with `SYN-`. Regenerate deterministically with:

```bash
python pipeline/generate_synthetic_data.py   # --wells N (>15), --seed N, --out PATH
```

The hand-written records reuse real basin, field and company names with invented geology; treat them as illustrative only.

Load one dataset per database: `python pipeline/neo4j_loader.py` (real) or `python pipeline/neo4j_loader.py data/synthetic`.
Refreshes require a fresh database. The loader does not delete nodes or relationships removed from a previous snapshot, reconcile changed period keys, or reconcile changed `PART_OF`/`OPERATED_BY` endpoints; rerunning the same dataset is idempotent.
