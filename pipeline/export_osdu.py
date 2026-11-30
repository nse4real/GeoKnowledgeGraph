"""Export NCS wellbores, their drilling operators and formation tops as OSDU records.

Builds records of kind master-data--Wellbore:1.5.0, master-data--Organisation:1.2.0
and work-product-component--WellboreMarkerSet:1.5.0 from the committed FactPages CSVs
and validates every record against the pinned OSDU schemas in schema/osdu/v0.30.1
(jsonschema draft-07, fully offline). Only a small sample is committed to the repo;
see exports/osdu/README.md for what is and is not mapped.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "schema" / "osdu" / "v0.30.1"
SAMPLE_PATH = ROOT / "exports" / "osdu" / "sample.json"

SOURCE = "Norwegian Offshore Directorate FactPages (NLOD 2.0)"
ACL = {"owners": ["data.default.owners@example.org"], "viewers": ["data.default.viewers@example.org"]}
LEGAL = {"legaltags": ["osdu-nlod-2-0-placeholder"], "otherRelevantDataCountries": ["NO"], "status": "compliant"}

KIND_WELLBORE = "osdu:wks:master-data--Wellbore:1.5.0"
KIND_ORGANISATION = "osdu:wks:master-data--Organisation:1.2.0"
KIND_MARKER_SET = "osdu:wks:work-product-component--WellboreMarkerSet:1.5.0"

# FactPages surface coordinates are ED50 geographic 2D (EPSG:4230), not WGS84.
ED50_CRS_ID = "osdu:reference-data--CoordinateReferenceSystem:Geographic2D:EPSG::4230:"
ED50_CRS = {
    "authCode": {"auth": "EPSG", "code": "4230"},
    "name": "GCS_European_1950",
    "type": "LBC",
    "ver": "PE_10_9_1",
    "wkt": 'GEOGCS["GCS_European_1950",DATUM["D_European_1950",SPHEROID["International_1924",6378388.0,297.0]],'
           'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433],AUTHORITY["EPSG",4230]]',
}
METRE_UOM_ID = "osdu:reference-data--UnitOfMeasure:m:"
METRE_UOM = {
    "scaleOffset": {"scale": 1.0, "offset": 0.0},
    "symbol": "m",
    "baseMeasurement": {"ancestry": "Length", "type": "UM"},
    "type": "USO",
}
VERTICAL_MEASUREMENTS = [{
    "VerticalMeasurementID": "TD",
    "VerticalMeasurementTypeID": "osdu:reference-data--VerticalMeasurementType:TD:",
    "VerticalMeasurementPathID": "osdu:reference-data--VerticalMeasurementPath:MD:",
    "VerticalMeasurementUnitOfMeasureID": METRE_UOM_ID,
    "VerticalMeasurementDescription": "Total depth, measured depth from rotary kelly bushing (mMD RKB)",
}]


def persistable(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def organisation_id(operator_id: str) -> str:
    return f"osdu:master-data--Organisation:{operator_id}:"


def wellbore_id(well_id: str) -> str:
    return f"osdu:master-data--Wellbore:{well_id}:"


def marker_set_id(well_id: str) -> str:
    return f"osdu:work-product-component--WellboreMarkerSet:{well_id}:"


def schema_uri(kind: str) -> str:
    entity, version = kind.removeprefix("osdu:wks:").rsplit(":", 1)
    group, name = entity.split("--", 1)
    return f"https://schema.osdu.opengroup.org/json/{group}/{name}.{version}.json"


def envelope(kind: str, record_id: str, data: dict) -> dict:
    return {"id": record_id, "kind": kind, "acl": ACL, "legal": LEGAL, "data": data}


def read_csv(data_dir: Path, name: str) -> list[dict]:
    with open(data_dir / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def wellbore_record(well: dict, operator_id: str) -> dict:
    spud = f"{well['spud_date']}T00:00:00Z"
    depth = dict(VERTICAL_MEASUREMENTS[0])
    depth["VerticalMeasurement"] = float(well["td_m"])
    data = {
        "FacilityName": well["name"],
        "FacilityID": well["well_id"],
        "NameAliases": [{"AliasName": well["uwi"]}],
        "FacilityOperators": [{"FacilityOperatorOrganisationID": organisation_id(operator_id)}],
        "SpatialLocation": {
            "AsIngestedCoordinates": {
                "type": "AnyCrsFeatureCollection",
                "CoordinateReferenceSystemID": ED50_CRS_ID,
                "persistableReferenceCrs": persistable(ED50_CRS),
                "features": [{
                    "type": "AnyCrsFeature",
                    "properties": None,
                    "geometry": {
                        "type": "AnyCrsPoint",
                        "coordinates": [float(well["longitude"]), float(well["latitude"])],
                    },
                }],
            }
        },
        "VerticalMeasurements": [depth],
        "DefaultVerticalMeasurementID": "TD",
        "FacilityEvents": [{
            "FacilityEventTypeID": "osdu:reference-data--FacilityEventType:Spud:",
            "EffectiveDateTime": spud,
            "TerminationDateTime": spud,
        }],
        "Source": SOURCE,
    }
    return envelope(KIND_WELLBORE, wellbore_id(well["well_id"]), data)


def organisation_record(operator: dict) -> dict:
    data = {
        "OrganisationID": operator["operator_id"],
        "OrganisationName": operator["name"],
        "Source": SOURCE,
    }
    return envelope(KIND_ORGANISATION, organisation_id(operator["operator_id"]), data)


def marker_set_record(well: dict, markers: list[tuple[float, str]]) -> dict:
    data = {
        "Name": f"{well['name']} formation tops",
        "WellboreID": wellbore_id(well["well_id"]),
        "Markers": [{"MarkerName": name, "MarkerMeasuredDepth": depth} for depth, name in markers],
        "Source": SOURCE,
    }
    record = envelope(KIND_MARKER_SET, marker_set_id(well["well_id"]), data)
    record["meta"] = [{
        "kind": "Unit",
        "name": "m",
        "persistableReference": persistable(METRE_UOM),
        "unitOfMeasureID": METRE_UOM_ID,
        "propertyNames": ["Markers.MarkerMeasuredDepth"],
    }]
    return record


def build_records(data_dir: Path = ROOT / "data") -> list[dict]:
    """Read the committed CSVs and return all OSDU records, validated by the caller."""
    wells = sorted(read_csv(data_dir, "wells.csv"), key=lambda row: row["well_id"])
    operators = {row["operator_id"]: row for row in read_csv(data_dir, "operators.csv")}
    operator_by_well = {row["well_id"]: row["operator_id"]
                        for row in read_csv(data_dir, "well_operators.csv") if row["role"] == "operator"}
    formation_names = {row["formation_id"]: row["name"] for row in read_csv(data_dir, "formations.csv")}
    tops: dict[str, list[tuple[float, str]]] = {}
    for row in read_csv(data_dir, "well_formations.csv"):
        if row["top_depth_m"].strip():
            entry = (float(row["top_depth_m"]), formation_names[row["formation_id"]])
            tops.setdefault(row["well_id"], []).append(entry)

    used_operator_ids = {operator_by_well[w["well_id"]] for w in wells}
    records = [organisation_record(operators[operator_id])
               for operator_id in sorted(used_operator_ids)]
    for well in wells:
        records.append(wellbore_record(well, operator_by_well[well["well_id"]]))
    for well in wells:
        if tops.get(well["well_id"]):
            records.append(marker_set_record(well, sorted(tops[well["well_id"]])))
    return records


def load_registry() -> tuple[dict, Registry]:
    schemas = {}
    for path in sorted(SCHEMA_DIR.rglob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if "$id" in doc:
            schemas[doc["$id"]] = doc
    registry = Registry().with_resources(
        (uri, Resource.from_contents(doc, default_specification=DRAFT7))
        for uri, doc in schemas.items()
    )
    return schemas, registry


def validate(records: list[dict]) -> list[str]:
    """Validate records against the pinned schemas; return error strings (empty when valid)."""
    schemas, registry = load_registry()
    validators = {}
    errors = []
    for record in records:
        validator = validators.get(record["kind"])
        if validator is None:
            validator = Draft7Validator(
                schemas[schema_uri(record["kind"])],
                registry=registry,
                format_checker=Draft7Validator.FORMAT_CHECKER,
            )
            validators[record["kind"]] = validator
        for error in validator.iter_errors(record):
            path = "/".join(str(part) for part in error.absolute_path)
            errors.append(f"{record.get('id', '?')}: {path}: {error.message}")
    return errors


def render_sample(records: list[dict], n: int = 5) -> str:
    """Render the committed sample: the first n wellbores by well_id plus their linked records."""
    wellbores = sorted(
        (r for r in records if r["kind"] == KIND_WELLBORE), key=lambda r: r["id"]
    )[:n]
    kept = {r["id"] for r in wellbores}
    kept |= {op["FacilityOperatorOrganisationID"] for r in wellbores
             for op in r["data"]["FacilityOperators"]}
    sample = [r for r in records if r["id"] in kept
              or (r["kind"] == KIND_MARKER_SET and r["data"]["WellboreID"] in kept)]
    sample.sort(key=lambda r: r["id"])
    return json.dumps(sample, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=int, default=5,
                        help="wellbores to write to exports/osdu/sample.json (default 5)")
    args = parser.parse_args(argv)

    records = build_records()
    errors = validate(records)
    if errors:
        for line in errors[:10]:
            print(line, file=sys.stderr)
        if len(errors) > 10:
            print(f"... and {len(errors) - 10} more", file=sys.stderr)
        return 1

    counts = Counter(record["kind"] for record in records)
    for kind in sorted(counts):
        print(f"{kind}: {counts[kind]}")
    SAMPLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE_PATH.write_text(render_sample(records, args.sample), encoding="utf-8", newline="\n")
    print(f"Wrote {SAMPLE_PATH.relative_to(ROOT)} ({args.sample} wellbores + linked records)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
