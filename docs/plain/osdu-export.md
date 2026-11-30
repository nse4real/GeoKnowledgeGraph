Technical version: [exports/osdu/README.md](../../exports/osdu/README.md)

# A small export in OSDU format

OSDU (a shared format for energy-industry data) provides rules for arranging records. This export reshapes the saved FactPages tables into three kinds:

| Kind | What it holds | Records |
|---|---|---:|
| Organisation | Companies responsible for drilling | 99 |
| Wellbore | Individual drilled holes | 2,015 |
| WellboreMarkerSet | Formation tops (reported depths where named rock units begin) for each wellbore | 2,015 |

Every record is checked offline against stored OSDU schemas (rules defining the record format), from version v0.30.1. The [sample](../../exports/osdu/sample.json) contains five wellbores with their drilling companies and formation tops. Automated tests check the export.

## What carries across

The export keeps well names and identifiers, drilling-company links, surface locations, total measured well lengths, drilling start dates and named formation tops. Tops are sorted by depth and then name. Each record carries the FactPages source attribution.

Locations stay in ED50 (the source coordinate system). They are not converted to WGS 84 (another coordinate system) for this export. Depths are in metres along the hole from the rotary kelly bushing (a reference point on drilling equipment). Its elevation and the information needed to relate that reference to other height references are not supplied.

## What is left out

This covers only three record kinds. It leaves out well results, well types, statuses, drilling angles, source release flags, water depths and completion dates where a suitable mapping or reference information is missing. A completion date does not necessarily mean the well reached its final depth that day. A source release flag does not define who may access an OSDU record.

It also leaves out licences (permissions covering oil and gas activity), ownership histories, surveys, discoveries and fields. Formation bases and other interval details are omitted because the markers describe tops. Rock-group hierarchies and converted WGS 84 locations are not supplied. The technical version lists every omitted field and its reason.

Access and legal settings contain placeholders for a future deployment. The stored format rules use the Apache-2.0 licence. The data comes from the Norwegian Offshore Directorate under NLOD 2.0 (the Norwegian Licence for Open Government Data).

[Plain-English index](README.md)
