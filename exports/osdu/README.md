# Small OSDU export

> Plain-English version for non-technical readers: [docs/plain/osdu-export.md](../../docs/plain/osdu-export.md)

This exports the committed FactPages CSVs as three OSDU record kinds: 99
`master-data--Organisation:1.2.0`, 2,015 `master-data--Wellbore:1.5.0` and 2,015
`work-product-component--WellboreMarkerSet:1.5.0` records. Organisations are drilling
operators; marker sets contain formation tops for each wellbore.

Every record is validated offline against the stored schemas from OSDU data-definitions
[tag v0.30.1](https://community.opengroup.org/osdu/data/data-definitions/-/tree/v0.30.1/Generated),
using `jsonschema==4.23.0`. From the repository root, regenerate with:

```powershell
.venv/Scripts/python pipeline/export_osdu.py
```

The script validates every record and writes [sample.json](sample.json): five
wellbores with their operators and marker sets. Tests in
[`pipeline/test_export_osdu.py`](../../pipeline/test_export_osdu.py) run in CI.

`acl` and `legal` contain deployment-specific placeholders. Coordinates are as ingested
in ED50 (EPSG:4230), with no WGS 84 transformation. Depths are measured from the rotary
kelly bushing in metres (mMD RKB); the RKB elevation and vertical datum chain are not supplied.

The stored schemas are Apache-2.0; their [LICENSE](../../schema/osdu/v0.30.1/LICENSE)
is alongside them. Data is licensed under [NLOD 2.0](https://data.norge.no/nlod/en/2.0).
Contains data under the Norwegian licence for Open Government data (NLOD) distributed by the Norwegian Offshore Directorate.

## Mapping

OSDU paths below are under `data` unless stated otherwise. Record IDs use the `osdu`
namespace; all three kinds carry the FactPages attribution in `Source`.

| Our CSV field | OSDU field |
|---|---|
| `wells.well_id` | Wellbore `FacilityID` and record `id`; MarkerSet record `id` and `WellboreID` |
| `wells.name` | Wellbore `FacilityName`; MarkerSet `Name` (with “formation tops” suffix) |
| `wells.uwi` | Wellbore `NameAliases[].AliasName` |
| `well_operators.operator_id` where `role = operator` | Wellbore `FacilityOperators[].FacilityOperatorOrganisationID` |
| `operators.operator_id`, `operators.name` | Organisation `OrganisationID`, record `id`, and `OrganisationName` |
| `wells.longitude`, `wells.latitude` | Wellbore `SpatialLocation.AsIngestedCoordinates.features[].geometry.coordinates` as `[lon, lat]`, with ED50 CRS metadata |
| `wells.td_m` | Wellbore `VerticalMeasurements[].VerticalMeasurement`, with TD, MD and metre references; `DefaultVerticalMeasurementID = TD` |
| `wells.spud_date` | Wellbore `FacilityEvents[]`: Spud event, with equal `EffectiveDateTime` and `TerminationDateTime` at midnight UTC |
| `formations.name` joined through `well_formations.formation_id` | MarkerSet `Markers[].MarkerName` |
| `well_formations.top_depth_m` | MarkerSet `Markers[].MarkerMeasuredDepth`, sorted by depth then name; metre unit in record `meta[]` |

## Unmappable fields

These fields and concepts are omitted from this export of three kinds.

| Field | Reason |
|---|---|
| `content` (well result) | No clean OSDU field in these three kinds. |
| `well_type` | Needs reference data we do not have. |
| `status` | Needs a defensible OSDU state reference mapping. |
| `hdp` | Inclination flag has no clean field in these three kinds. |
| `confidential` | Source release flag is not an OSDU legal/access policy. |
| `water_depth_m` | Needs an MSL-to-seafloor vertical reference chain. |
| `completion_date` | No defensible OSDU event type mapped; completion is not necessarily TD reached. |
| `block_id` (licence) | Production licence is not a Wellbore field; no licence kind exported. |
| `basin` | NCS main area is not a geological basin reference. |
| Formation `base_depth_m` | Markers represent tops, not intervals. |
| `net_pay_m`, `shows`, `fluid_type`, `swc` | No clean OSDU field in these three kinds. |
| Formation group (`domain_tags`) | No stratigraphic hierarchy or reference mapping supplied. |
| RKB elevation / vertical datum chain | No RKB elevation in the source data. |
| `Wgs84Coordinates` | Needs a datum transformation from ED50. |
| `StratigraphicColumn` | No column hierarchy modelled. |
| Licence equity / licensee history | Requires additional kinds and relationship mappings. |
| Surveys | Requires additional seismic kinds and mappings. |
| Discoveries / fields | Requires additional kinds and mappings. |
