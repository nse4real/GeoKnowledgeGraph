Technical version: [data/README.md](../../data/README.md)

# Where the data comes from

The real data comes from the Norwegian Offshore Directorate FactPages under NLOD 2.0 (the Norwegian Licence for Open Government Data). The code is licensed under [MIT](../../LICENSE). This dataset is a filtered and transformed extract of FactPages.

The saved data was retrieved at 2026-11-29T23:19:58+00:00. The [download record](../../data/sodir_manifest.json) lists source addresses, retrieval time, row counts and checksums (values used to check file contents).

## What is included

The project covers the North Sea, Norwegian Sea and Barents Sea. It stores 598 production licences (permissions covering oil and gas activity), 358 companies, 137 formations (named rock units), 3,179 seismic surveys (studies using sound waves), 2,015 wellbores (individual drilled holes), 587 official discovery entries and 134 fields (oil or gas areas recorded by FactPages).

Wells are included only if they were drilled for exploration, have a total depth and known licence, and have at least one reported formation top (depth where a formation begins). Their national FactPages identifiers are retained.

The data also records 25,347 well–formation connections, 1,731 licence operatorship periods (periods when a company was responsible for licence activity), 18,522 licensee periods (periods when a company held a share), and 13,173 well–survey outline pairs.

## Important meanings

**Discoveries and fields.** An official discovery register entry is kept only when its discovery wellbore is loaded here. Several entries can share a well. Some questions instead count well results of OIL, GAS, OIL/GAS, GAS/CONDENSATE or OIL/GAS/CONDENSATE. Condensate means a liquid associated with gas. Q17 compares those definitions. Q18 counts loaded register entries and their earliest year, not the whole register. Fields connect to their current operator only; 11 of the 134 have none recorded. There is no field-operator history.

**Depths.** Formation depths and total well length are measured along the hole from the kelly bushing (a reference point on drilling equipment). Water depth is measured from mean sea level to the sea floor. Formation depths are interpretations and may change. If a formation repeats, only its first occurrence is kept. The drilled sequence may differ from the geological sequence. Oil or gas reported only for a larger rock group is not assigned to a formation. FactPages names individual formations as bearing oil or gas in 1,311 intervals.

**Companies and shares.** A company's record can describe drilling, survey reporting or licence history. Drilling responsibility does not establish ownership. Ownership percentages belong to licence histories. Dates include the final day; no end date means current. The conversion rejects missing start dates, reversed periods, duplicate period identifiers and invalid shares.

## Survey outlines are incomplete

A net outline (the surveyed area excluding the turning area) links a survey to wells whose surface positions fall inside it. Only 654 of 3,179 surveys have these outlines; 2,525 have empty geometry, mostly older and 2D surveys (surveys along lines). Of the 654, 508 contain loaded wells. Of 2,015 wells, 1,967 lie inside at least one outline.

**No link does not mean no seismic coverage.** The checks omit gross outlines, electromagnetic and site surveys, and 2D survey lines. They use ED50 (the source coordinate system) for both well positions and outlines. They test straight segments between recorded points. Outer boundaries and hole boundaries count as inside; hole interiors count as outside. Empty outlines create no links. Invalid outlines or well coordinates stop the conversion.

The calculation takes about 14 s on a laptop. Independent FactMaps checks matched the survey sets for 31/2-1, 7120/8-1, 6507/7-1 and 1/2-1.

Q19 finds 8 outlines around well 31/2-1, all dated after drilling began, from ST09251 (4D, 2009) to CGG21001 (3D, 2021). Here 3D studies a volume; 4D repeats seismic studies over time. Q20 finds 25/11-27 and 25/11-3 inside 31 distinct 4D outlines each (2009–2026). These counts show recorded overlap, not complete coverage. Survey years may come from planned dates, so timing comparisons are only by year.

## Refreshing and demo data

The download tool saves original files separately and rewrites the selected data tables. Refreshes require a fresh database. Reloading the same dataset avoids duplicates, but the loader does not remove old records or reconcile changed periods, field links or outline overlaps. Use one dataset per database.

The separate [demo dataset](../../data/synthetic/wells.csv) has 500 wells in total. Generated well names and identifiers begin with SYN-. Some hand-written records use real area, field and company names with invented geology. Treat them as illustrations.

[Plain-English index](README.md)
