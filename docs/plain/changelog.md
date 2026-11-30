Technical version: [CHANGELOG.md](../../CHANGELOG.md)

# What changed

This page summarises the recorded releases. A knowledge graph (a database that stores things and their connections) sits behind the project.

## 1.1.0 — 2026-11-30

Nearby-well distances now use coordinates converted from ED50 to WGS 84 (two systems for describing locations). Original coordinates remain available. The conversion changed none of the saved distance answers rounded to 0.1 km: neighbouring wells moved by almost the same 39–117 m amount. Survey-outline checks still use ED50.

A glossary now explains meanings that can affect answers. The database also reports warnings when a question uses an unknown name for a record type, connection or detail. The question still runs.

## 1.0.0 — 2026-11-30

Added MCP (a connection standard for AI tools), so an AI assistant can ask the live database questions. Answers show the database request used. The connection blocks changes to the data and limits each request to 10 seconds and 200 rows.

Added 52 saved questions and expected answers. GPT-6.1 Sol scored 50/52 with requests it wrote itself. As the [project overview](README.md) explains, this was one model in one run, before the glossary and coordinate updates. Later replays are not a new blind evaluation.

## 0.5.0 — 2026-11-30

Added an OSDU export (data arranged in a shared energy-industry format). It contains 99 drilling companies, 2,015 wellbores (individual drilled holes) and 2,015 sets of formation tops (reported depths where named rock units begin). The export checks every record against stored format rules, version v0.30.1. A sample covers five wellbores.

The documentation corrected the source coordinates to ED50. At this release, the distance questions still treated those coordinates as WGS 84; release 1.1.0 added the conversion.

## 0.4.0 — 2026-11-30

Added the [findings page](findings.md), generated from saved results and checked automatically. Added two screenshots and a short animation. Two questions now show area names instead of internal identifiers. The survey-area total received a clearer name. Automated checks were adjusted to avoid duplicate runs for a pull request (a proposed change for review).

## 0.3.0 — 2026-11-29

Added recorded seismic survey outlines (boundaries of areas studied using sound waves), with 13,173 links to well surface locations. Of 3,179 surveys, 654 have usable outlines; 508 contain loaded wells. Of 2,015 wells, 1,967 fall inside at least one outline. **No link does not mean no seismic coverage.**

Added questions 19 and 20. Well 31/2-1 lies inside 8 recorded outlines, all from years after drilling began. Wells 25/11-27 and 25/11-3 each lie inside 31 distinct 4D outlines (repeated seismic studies over time), dated 2009–2026. The earlier 18 answers stayed the same. All 20 questions passed in two fresh setup runs, 20/20 each.

Independent FactMaps checks matched the computed survey sets for 31/2-1, 7120/8-1, 6507/7-1 and 1/2-1. Updated data requires a fresh database because old links are not removed automatically.

## 0.2.0 — 2026-11-29

Added licence histories (records of permissions for oil and gas activity): 1,731 periods of responsibility and 18,522 periods of ownership shares. The company count grew from 198 to 358. Added questions about licence responsibility and partners with overlapping periods.

Added 587 official discovery entries and 134 fields (oil or gas areas recorded by FactPages). Eleven fields have no current operator (company responsible for running the field) recorded. Added questions comparing two meanings of discovery and ranking fields by loaded register entries. All 18 questions passed in two fresh setup runs, 18/18 each.

## 0.1.0 — 2026-11-29

Added the real Norwegian Continental Shelf data, retrieved 2026-11-29, with download records and checksums (values used to check file contents). Added model documentation, 14 prepared questions with saved answers, a single-command setup and automated checks. Corrected explanations of the subject matter.

[Plain-English index](README.md)
