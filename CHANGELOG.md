# Changelog

All notable changes to this project are documented here, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.5.0] - 2026-11-30

### Added

- Small OSDU export: 99 Organisation, 2,015 Wellbore and 2,015 WellboreMarkerSet records, validated offline against pinned schemas v0.30.1 with `jsonschema==4.23.0`; a sample of five wellbores with linked operators and marker sets, mapping notes and an unmappable-fields list.

### Fixed

- Coordinate datum wording: FactPages coordinates are ED50, not WGS84; Q7/Q8 treat them as WGS 84 for geodesic distance.

## [0.4.0] - 2026-11-30

### Added

- [Findings page](docs/FINDINGS.md) generated from the reviewed query snapshot, with a standard-library renderer and a unit drift test, plus two Neo4j Browser screenshots and a short animation.

### Changed

- Q5 and Q20 return the area name (e.g. "North Sea") instead of the basin id, like the other queries.
- Q12's area column is renamed `reportedAreaKm2`; it always summed reported area over all survey types.
- CI runs on pushes to `main` and on pull requests, so a PR push runs once instead of twice.

## [0.3.0] - 2026-11-29

### Added

- Net survey outline download with archive SHA-256 and CSV record count in the manifest; streamed, validated POLYGON/MULTIPOLYGON transforms produce sorted `well_survey_outlines.csv` pairs (count: 13,173).
- Idempotent `WITHIN_SURVEY_OUTLINE` loading and one Airflow task, with header-only pairs supported. Refreshes require a fresh database; the synthetic CLI skips an absent pairs file.
- Q19 finds 8 outlines at 31/2-1, all after its spud year, from ST09251 (4D, 2009) to CGG21001 (3D, 2021). Q20 is led by block 25/11: 25/11-27 and 25/11-3 each lie within 31 distinct 4D outlines (2009–2026). Q1–Q18 results are unchanged; all 20 queries verified in two fresh Quickstart runs (20/20 PASS each).
- Refreshed snapshot retrieved 2026-11-29T23:19:58+00:00; no existing CSV changed. Net outlines exist for 654 of 3,179 loaded surveys; 508 contain loaded wells, and 1,967 of 2,015 wells lie inside at least one outline. Containment takes about 14 s on a laptop; the Neo4j load verified 13,173 `WITHIN_SURVEY_OUTLINE` relationships.
- Independent [FactMaps](https://factmaps.sodir.no/) spatial queries (layer 421, net outlines) exactly match the computed survey sets for 31/2-1, 7120/8-1, 6507/7-1 and 1/2-1.
- Offline parser, boundary, transform, download, loader and DAG source-gate tests, plus outline semantics and incomplete-coverage documentation.

## [0.2.0] - 2026-11-29

### Added

- FactPages discovery register and fields: verified Neo4j 5.26 loads of 587 Discovery nodes, 134 Field nodes, 587 `DISCOVERED`, 319 `PART_OF` and 123 `OPERATED_BY` relationships (11 fields have no current operator in FactPages), with provenance and strict ID/year/reference validation.
- Idempotent discovery/field node and relationship loading, two uniqueness constraints, optional paired CLI inputs, and one real-data Airflow task; refreshes require a fresh database to avoid stale field/operator links.
- Q17 compares well-result and register discovery definitions; Q18 ranks fields by loaded register entries. Q1–Q16 are unchanged. Offline transform, loader and DAG coverage plus schema/data documentation.
- Refreshed FactPages snapshot retrieved 2026-11-29T22:07:05+00:00, adding `discoveries.csv` (587 rows) and `fields.csv` (134 rows); no existing CSV changed, including `operators.csv` (358 companies). All 18 queries verified in two fresh Quickstart runs (18/18 PASS each).
- FactPages licence operatorship and licensee histories with equity percentages for existing licences, strict transform validation, idempotent loading, and an Airflow task.
- Q15 operatorship timeline and Q16 partner network using inclusive period overlap; all 16 queries verified on Neo4j 5.26 in two fresh Quickstart runs (16/16 PASS each), with Q1–Q14 results unchanged.
- Refreshed FactPages snapshot retrieved 2026-11-29T21:39:14Z, adding 160 companies (198 to 358), 1,731 operatorship periods and 18,522 licensee periods; the five original upstream table checksums and all existing CSV rows are unchanged.
- Offline history validation and loader tests, plus schema and refresh documentation.

## [0.1.0] - 2026-11-29

### Added

- Real NCS FactPages snapshot retrieved 2026-11-29, with a manifest recording SHA-256 checksums of the upstream FactPages downloads.
- Graph schema documentation.
- 14 analytical queries with a pinned results snapshot.
- One-command quickstart.
- CI for unit tests, Airflow DAG parsing and quickstart.

### Fixed

- Domain-truth documentation.

[0.5.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.5.0
[0.4.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.4.0
[0.3.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.3.0
[0.2.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.2.0
[0.1.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.1.0
