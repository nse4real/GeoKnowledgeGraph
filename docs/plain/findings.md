Technical version: [docs/FINDINGS.md](../FINDINGS.md)

# Five findings from the saved data

These results use Norwegian Offshore Directorate FactPages data retrieved at 2026-11-29T23:19:58+00:00, under NLOD 2.0 (the Norwegian Licence for Open Government Data). The technical page is generated from saved answers. Automated checks compare those answers with a fresh database load and check that the page matches them. The screenshots and animation were captured by hand and are not checked automatically.

## 1. Two meanings of discovery give different counts

A wellbore (an individual drilled hole) counts as a discovery under the project's well-result rule if its reported result is OIL, GAS, OIL/GAS, GAS/CONDENSATE or OIL/GAS/CONDENSATE. Condensate means a liquid associated with gas. The other definition uses official discovery register entries.

Of the 1,177 wells counted by either definition, 583 (49.5%) qualify under both.

| Definition | Wells |
|---|---:|
| Both | 583 |
| Well result only | 593 |
| Register only | 1 |

The register side includes only entries whose discovery wellbore is loaded here. The well-result rule counts each successful wellbore; a register entry records a discovery. Wells counted by neither rule are excluded from the 1,177. Prepared question Q17 supplies these results.

## 2. The share of successful wildcats is similar across areas

A wildcat (an exploration well looking for a new discovery) counts as successful here under the well-result rule above. Across all decades combined:

| Area | Wildcats | Discoveries | Share |
|---|---:|---:|---:|
| Barents Sea | 147 | 69 | 46.9% |
| North Sea | 860 | 406 | 47.2% |
| Norwegian Sea | 303 | 141 | 46.5% |

Q1 counts wildcats with a drilling start date and reported result, connected through a licence (permission covering oil and gas activity) to an area. These percentages do not measure commercial success. Shares vary by decade.

## 3. One of the most active drilling companies has the highest discovery share

Q3 lists the 15 companies with the most wells, each with at least 25 wells. Within that list, StatoilHydro Petroleum AS has the highest discovery share: 36 of 48 wells (75.0%), from 2008–2009.

The comparison counts wells drilled by each company, not ownership shares. It keeps companies separate under their recorded legal names. Companies worked in different eras, so their percentages are not directly comparable.

## 4. Most recorded surveys are 2D

A seismic survey (a study of the ground using sound waves) can be 2D (along survey lines), 3D (across a volume) or 4D (repeated over time).

| Type | Surveys | Share |
|---|---:|---:|
| 2D | 2,006 | 63.1% |
| 3D | 930 | 29.3% |
| 4D | 243 | 7.6% |

Q12 counts 3,179 surveys with a year, once per area they cover. These are survey counts, not the amount of ground covered. A survey spanning more than one area would be counted once in each area.

## 5. Equinor Energy AS reports the most 4D surveys

Equinor Energy AS reports 74 of the 243 4D surveys (30.5%). Q13 lists only the top 10 reporting companies; the total comes from Q12. The company names are those FactPages records for the surveys. Separate legal entities, such as Statoil Petroleum AS, remain separate. The exploration-well column in the technical table counts wells each company drilled in this graph.

The accompanying image shows well 25/11-27 inside 31 recorded 4D survey outlines (boundaries of the areas surveyed). **No link does not mean no seismic coverage.** The outline data is incomplete; see the [data guide](data.md).

[Plain-English index](README.md)
