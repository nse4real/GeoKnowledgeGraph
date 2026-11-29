# Changelog

All notable changes to this project are documented here, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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

[0.2.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.2.0
[0.1.0]: https://github.com/nse4real/GeoKnowledgeGraph/releases/tag/v0.1.0
