"""
fetch_sodir_data.py
===================
Download real Norwegian Continental Shelf (NCS) data from the Norwegian
Offshore Directorate FactPages and turn it into the CSV files that
neo4j_loader.py reads.

Source  : https://factpages.sodir.no (Norwegian Offshore Directorate)
Licence : Norwegian Licence for Open Government Data (NLOD) 2.0
          https://data.norge.no/nlod/en/2.0

Usage:
    python pipeline/fetch_sodir_data.py            # download, then transform
    python pipeline/fetch_sodir_data.py --offline  # transform files already in data/raw/sodir

Raw downloads go to data/raw/sodir/ (git-ignored). The transformed CSVs and
data/sodir_manifest.json (URL, retrieval time, SHA-256, row count per table)
go to data/.

Which records are kept:
  - Exploration wellbores that were drilled (not 'WILL NEVER BE DRILLED'), have
    a total depth, a production licence found in the licence table, and at least
    one formation-level top. Every loaded well is therefore linked to a licence,
    its drilling operator and the formations it penetrates.
  - Formation-level lithostratigraphic tops for those wells. Depths are copied
    as FactPages reports them; no conversion is applied.
  - Completed 2D/3D/4D seismic surveys.
  - Official discovery register entries whose discovery wellbore is loaded,
    and their referenced fields with current operators.

Depth semantics (https://factpages.sodir.no/en/wellbore/Attributes):
  - top_depth_m and base_depth_m (PENETRATES.topDepth_m/baseDepth_m) copy
    FactPages lsuTopDepth/lsuBottomDepth: measured depth along the wellbore from
    the kelly bushing (mMD RKB). These FactPages interpretations may change.
  - In deviated wells, faults or salt, a top might not be a true stratigraphic
    top. A formation can have several tops in one well; the transform keeps the
    first one.
  - td_m (Well.tdM) is total measured length from the kelly bushing to total
    depth (driller's depth), with the same reference, so base <= TD is a valid
    check. water_depth_m (Well.waterDepthM) is FactPages water depth from mean
    sea level to the sea floor.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw" / "sodir"
OUT_DIR = REPO_ROOT / "data"

SOURCE_ID = "SODIR-FACTPAGES"
TABLES = (
    "wellbore_exploration_all",
    "wellbore_formation_top",
    "licence",
    "licence_oper_hst",
    "licence_licensee_hst",
    "company",
    "survey",
    "discovery",
    "field",
)
TABLE_URL = (
    "https://factpages.sodir.no/public?/Factpages/external/tableview/{table}"
    "&rs:Command=Render&rc:Toolbar=false&rc:Parameters=f&IpAddress=not_used"
    "&CultureCode=en&rs:Format=CSV&Top100=false"
)

# FactPages spells the three NCS main areas differently per table.
BASINS = {
    "NCS-NORTH-SEA": "North Sea",
    "NCS-NORWEGIAN-SEA": "Norwegian Sea",
    "NCS-BARENTS-SEA": "Barents Sea",
}
_AREA_ALIASES = {
    "NORTH SEA": "NCS-NORTH-SEA",
    "NORDSJØEN": "NCS-NORTH-SEA",
    "NORWEGIAN SEA": "NCS-NORWEGIAN-SEA",
    "NORSKEHAVET": "NCS-NORWEGIAN-SEA",
    "BARENTS SEA": "NCS-BARENTS-SEA",
    "BARENTSHAVET": "NCS-BARENTS-SEA",
    "BARENTSHAVET - SØR": "NCS-BARENTS-SEA",
    "BARENTSHAVET - NORD": "NCS-BARENTS-SEA",
}

# The survey table comes back in Norwegian even with CultureCode=en.
_SURVEY_METHOD = {
    "Ordinær seismisk undersøkelse": "conventional seismic",
    "Havbunnseismisk undersøkelse": "ocean-bottom seismic",
}
_SURVEY_STATUS = {"Ferdig": "completed"}
_SURVEY_TYPES = {"2D", "3D", "4D"}

HEADERS = {
    "data_sources.csv": ["source_id", "name", "url", "description"],
    "basins.csv": [
        "basin_id", "name", "country", "basin_type", "area_km2", "maturity_status",
        "sediment_thickness_m", "primary_play", "regulatory_body", "source_id",
    ],
    "licence_blocks.csv": [
        "block_id", "name", "jurisdiction", "quadrant", "block", "basin_id",
        "licence_ref", "licence_round", "award_year", "source_id",
    ],
    "operators.csv": [
        "operator_id", "name", "country", "operator_type", "ticker", "hq_city",
        "employee_count", "source_id",
    ],
    "formations.csv": [
        "formation_id", "name", "geological_age", "lithology", "top_depth_m",
        "base_depth_m", "is_reservoir", "is_source", "is_seal", "avg_porosity_pct",
        "avg_perm_md", "domain_tags", "source_id",
    ],
    "surveys.csv": [
        "survey_id", "name", "survey_type", "year", "basin", "country", "status",
        "area_km2", "acquisition_method", "processing_status", "inline_spacing_m",
        "crossline_spacing_m", "confidential", "source_id",
    ],
    "wells.csv": [
        "well_id", "name", "uwi", "well_type", "status", "spud_date", "completion_date",
        "td_m", "water_depth_m", "latitude", "longitude", "basin", "block_id",
        "confidential", "hdp", "source_id", "content",
    ],
    "well_operators.csv": ["well_id", "operator_id", "stake_pct", "role"],
    "well_formations.csv": [
        "well_id", "formation_id", "top_depth_m", "base_depth_m", "net_pay_m",
        "shows", "fluid_type", "swc",
    ],
    "survey_operators.csv": ["survey_id", "operator_id"],
    "licence_operators.csv": ["licence_id", "operator_id", "valid_from", "valid_to"],
    "licence_licensees.csv": [
        "licence_id", "operator_id", "valid_from", "valid_to", "interest_pct",
    ],
    "discoveries.csv": [
        "discovery_id", "name", "well_id", "discovery_year", "hc_type", "status",
        "field_id", "source_id",
    ],
    "fields.csv": [
        "field_id", "name", "status", "hc_type", "main_area", "operator_id", "source_id",
    ],
}


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download(raw_dir: Path = RAW_DIR) -> dict:
    """Download every table and return a manifest describing the files."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    tables = {}
    for table in TABLES:
        url = TABLE_URL.format(table=table)
        request = urllib.request.Request(url, headers={"User-Agent": "geo-kg-fetch/1.0"})
        with urllib.request.urlopen(request, timeout=300) as response:
            body = response.read()
        if not body.strip() or b"," not in body.splitlines()[0]:
            raise RuntimeError(f"FactPages returned no CSV for {table}")
        (raw_dir / f"{table}.csv").write_bytes(body)
        tables[table] = {
            "url": url,
            "sha256": hashlib.sha256(body).hexdigest(),
            "rows": max(len(body.splitlines()) - 1, 0),
        }
        print(f"Downloaded {table}: {tables[table]['rows']} rows")
    return {
        "source_id": SOURCE_ID,
        "publisher": "Norwegian Offshore Directorate (Sokkeldirektoratet)",
        "licence": "NLOD 2.0 https://data.norge.no/nlod/en/2.0",
        "retrieved_at": retrieved_at,
        "tables": tables,
    }


# ---------------------------------------------------------------------------
# Transform helpers
# ---------------------------------------------------------------------------

def _read(raw_dir: Path, table: str) -> list[dict[str, str]]:
    with (raw_dir / f"{table}.csv").open(encoding="utf-8-sig", newline="") as fh:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(fh)]


def _iso(value: str) -> str:
    """FactPages dates are dd.mm.yyyy; return ISO yyyy-mm-dd or ''."""
    return datetime.strptime(value, "%d.%m.%Y").date().isoformat() if value else ""


def _area(value: str) -> str:
    return _AREA_ALIASES.get(value.upper(), "")


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _write(out_dir: Path, name: str, rows: list[dict]) -> None:
    with (out_dir / name).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADERS[name], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Transform
# ---------------------------------------------------------------------------

def transform(raw_dir: Path, out_dir: Path, as_of: date) -> dict[str, int]:
    """Turn raw FactPages tables into loader CSVs. Returns rows written per file."""
    wells_raw = _read(raw_dir, "wellbore_exploration_all")
    tops_raw = _read(raw_dir, "wellbore_formation_top")
    licences = {row["prlName"]: row for row in _read(raw_dir, "licence")}
    companies_raw = _read(raw_dir, "company")
    companies = {row["cmpLongName"]: row for row in companies_raw}
    companies_by_id = {row["cmpNpdidCompany"]: row for row in companies_raw}
    surveys_raw = _read(raw_dir, "survey")

    tops_by_well: dict[str, list[dict[str, str]]] = {}
    for top in tops_raw:
        if top["lsuLevel"] == "FORMATION" and top["lsuTopDepth"] and top["lsuBottomDepth"]:
            tops_by_well.setdefault(top["wlbNpdidWellbore"], []).append(top)

    wells, well_ops, well_fms, formations = [], [], [], {}
    used_licences, used_companies = set(), set()
    for w in wells_raw:
        npdid = w["wlbNpdidWellbore"]
        if (
            w["wlbStatus"] == "WILL NEVER BE DRILLED"
            or not w["wlbTotalDepth"]
            or w["wlbProductionLicence"] not in licences
            or w["wlbDrillingOperator"] not in companies
            or npdid not in tops_by_well
            or not _area(w["wlbMainArea"])
        ):
            continue
        well_id = f"WLB-{npdid}"
        released = _iso(w["wlbReleasedDate"])
        wells.append({
            "well_id": well_id,
            "name": w["wlbWellboreName"],
            "uwi": f"NPDID-{npdid}",  # Norway has no UWI; the NPDID is the national key
            "well_type": w["wlbPurpose"].lower(),
            "status": w["wlbStatus"],
            "spud_date": _iso(w["wlbEntryDate"]),
            "completion_date": _iso(w["wlbCompletionDate"]),
            "td_m": w["wlbTotalDepth"],
            "water_depth_m": w["wlbWaterDepth"],
            "latitude": w["wlbNsDecDeg"],
            "longitude": w["wlbEwDecDeg"],
            "basin": _area(w["wlbMainArea"]),
            "block_id": f"PL{w['wlbProductionLicence']}",
            "confidential": _bool(not released or released > as_of.isoformat()),
            "hdp": _bool(float(w["wlbMaxInclation"] or 0) >= 60),
            "source_id": SOURCE_ID,
            "content": w.get("wlbContent", ""),  # OIL, GAS, OIL/GAS, DRY, SHOWS...
        })
        # Formations FactPages names as hydrocarbon-bearing in this well. Names given
        # only at group level (e.g. BRENT GP) are not pushed down to a formation.
        hc_formations = {w.get(f"wlbFormationWithHc{i}", "") for i in (1, 2, 3)} - {""}
        used_licences.add(w["wlbProductionLicence"])
        used_companies.add(w["wlbDrillingOperator"])
        well_ops.append({
            "well_id": well_id,
            "operator_id": f"CMP-{companies[w['wlbDrillingOperator']]['cmpNpdidCompany']}",
            "stake_pct": "",  # FactPages gives the drilling operator, not equity
            "role": "operator",
        })
        seen = set()
        for top in tops_by_well[npdid]:
            formation_id = f"LSU-{top['lsuNpdidLithoStrat']}"
            if formation_id in seen:  # a unit can repeat (e.g. faulted section); keep first
                continue
            seen.add(formation_id)
            formations[formation_id] = {
                "formation_id": formation_id,
                "name": top["lsuName"],
                "domain_tags": top["lsuNameParent"],
                "source_id": SOURCE_ID,
            }
            well_fms.append({
                "well_id": well_id,
                "formation_id": formation_id,
                "top_depth_m": top["lsuTopDepth"],
                "base_depth_m": top["lsuBottomDepth"],
                "fluid_type": w.get("wlbContent", "") if top["lsuName"] in hc_formations else "",
            })

    surveys, survey_ops = [], []
    for s in surveys_raw:
        basin = _area(s["seaGeographicalArea"])
        if (
            s["seaSurveyTypePart"] not in _SURVEY_TYPES
            or s["seaSurveyTypeMain"] not in _SURVEY_METHOD
            or s["seaStatus"] not in _SURVEY_STATUS
            or not basin
        ):
            continue
        survey_id = f"SEA-{s['seaNpdidSurvey']}"
        start = _iso(s["seaDateStarting"]) or _iso(s["seaPlanFromDate"])
        surveys.append({
            "survey_id": survey_id,
            "name": s["seaName"],
            "survey_type": s["seaSurveyTypePart"],
            "year": start[:4],
            "basin": basin,
            "country": "Norway",
            "status": _SURVEY_STATUS[s["seaStatus"]],
            "area_km2": s["sea3DKm2"],
            "acquisition_method": _SURVEY_METHOD[s["seaSurveyTypeMain"]],
            "confidential": "",  # not published per survey
            "source_id": SOURCE_ID,
        })
        if s["seaCompanyReported"] in companies:
            used_companies.add(s["seaCompanyReported"])
            survey_ops.append({
                "survey_id": survey_id,
                "operator_id": f"CMP-{companies[s['seaCompanyReported']]['cmpNpdidCompany']}",
            })

    licence_rows = []
    for name in sorted(used_licences):
        lic = licences[name]
        granted = _iso(lic["prlDateGranted"])
        licence_rows.append({
            "block_id": f"PL{name}",
            "name": f"PL {name}",
            "jurisdiction": "NCS",
            "basin_id": _area(lic["prlMainArea"]),
            "licence_ref": lic["prlNpdidLicence"],
            "award_year": granted[:4],
            "source_id": SOURCE_ID,
        })

    operator_rows = [
        {
            "operator_id": f"CMP-{companies[name]['cmpNpdidCompany']}",
            "name": name,
            "country": companies[name]["cmpNationCode"],
            "source_id": SOURCE_ID,
        }
        for name in sorted(used_companies)
    ]

    licences_by_id = {row["licence_ref"]: row["block_id"] for row in licence_rows}
    operators_by_id = {row["operator_id"]: row for row in operator_rows}
    histories = {}
    for table, prefix, filename in (
        ("licence_oper_hst", "prlOper", "licence_operators.csv"),
        ("licence_licensee_hst", "prlLicensee", "licence_licensees.csv"),
    ):
        rows, seen = [], set()
        for row in _read(raw_dir, table):
            licence_id = licences_by_id.get(row["prlNpdidLicence"])
            if licence_id is None:
                continue
            company_id = row["cmpNpdidCompany"]
            operator_id = f"CMP-{company_id}"
            valid_from = _iso(row[f"{prefix}DateValidFrom"])
            valid_to = _iso(row[f"{prefix}DateValidTo"])
            if not valid_from or (valid_to and valid_to < valid_from):
                raise ValueError(f"{table}: missing start or inverted period for {operator_id}, {licence_id}")
            key = (operator_id, licence_id, valid_from)
            if key in seen:
                raise ValueError(f"{table}: duplicate period {key}")
            seen.add(key)
            period = {
                "licence_id": licence_id, "operator_id": operator_id,
                "valid_from": valid_from, "valid_to": valid_to,
            }
            if prefix == "prlLicensee":
                interest = row["prlLicenseeInterest"]
                if not 0 <= float(interest) <= 100:
                    raise ValueError(f"{table}: interest outside 0..100 for {key}")
                period["interest_pct"] = interest
            rows.append(period)
            if operator_id not in operators_by_id:
                operators_by_id[operator_id] = {
                    "operator_id": operator_id,
                    "name": row["cmpLongName"],
                    "country": companies_by_id.get(company_id, {}).get("cmpNationCode", ""),
                    "source_id": SOURCE_ID,
                }
        histories[filename] = rows
    loaded_wells = {row["well_id"] for row in wells}
    discoveries, seen_discoveries, used_fields = [], set(), set()
    for row in _read(raw_dir, "discovery"):
        discovery_npdid = row["dscNpdidDiscovery"]
        well_npdid = row["wlbNpdidWellbore"]
        if not discovery_npdid or not well_npdid:
            raise ValueError("discovery: blank discovery or wellbore NPDID")
        discovery_id = f"DSC-{discovery_npdid}"
        if discovery_id in seen_discoveries:
            raise ValueError(f"discovery: duplicate discovery_id {discovery_id}")
        seen_discoveries.add(discovery_id)
        well_id = f"WLB-{well_npdid}"
        if well_id not in loaded_wells:
            continue
        try:
            year = int(row["dscDiscoveryYear"])
        except ValueError as exc:
            raise ValueError(f"discovery: non-integer discovery_year for {discovery_id}") from exc
        field_id = f"FLD-{row['fldNpdidField']}" if row["fldNpdidField"] else ""
        if field_id:
            used_fields.add(field_id)
        discoveries.append({
            "discovery_id": discovery_id, "name": row["dscName"], "well_id": well_id,
            "discovery_year": year, "hc_type": row["dscHcType"],
            "status": row["dscCurrentActivityStatus"], "field_id": field_id,
            "source_id": SOURCE_ID,
        })

    fields, seen_fields = [], set()
    for row in _read(raw_dir, "field"):
        if not row["fldNpdidField"]:
            raise ValueError("field: blank field NPDID")
        field_id = f"FLD-{row['fldNpdidField']}"
        if field_id in seen_fields:
            raise ValueError(f"field: duplicate field_id {field_id}")
        seen_fields.add(field_id)
        if field_id not in used_fields:
            continue
        company_id = row["cmpNpdidCompany"]
        operator_id = f"CMP-{company_id}" if company_id else ""
        fields.append({
            "field_id": field_id, "name": row["fldName"],
            "status": row["fldCurrentActivitySatus"], "hc_type": row["fldHcType"],
            "main_area": row["fldMainArea"], "operator_id": operator_id,
            "source_id": SOURCE_ID,
        })
        if operator_id and operator_id not in operators_by_id:
            operators_by_id[operator_id] = {
                "operator_id": operator_id, "name": row["cmpLongName"],
                "country": companies_by_id.get(company_id, {}).get("cmpNationCode", ""),
                "source_id": SOURCE_ID,
            }
    if missing_fields := used_fields - seen_fields:
        raise ValueError(f"discovery: field_id not found in field table: {sorted(missing_fields)}")
    operator_rows = sorted(operators_by_id.values(), key=lambda row: row["name"])

    basin_rows = [
        {
            "basin_id": basin_id,
            "name": name,
            "country": "Norway",
            "regulatory_body": "Norwegian Offshore Directorate",
            "source_id": SOURCE_ID,
        }
        for basin_id, name in BASINS.items()
    ]

    out = {
        "data_sources.csv": [{
            "source_id": SOURCE_ID,
            "name": "Norwegian Offshore Directorate FactPages",
            "url": "https://factpages.sodir.no",
            "description": "Open data under NLOD 2.0; see data/sodir_manifest.json",
        }],
        "basins.csv": basin_rows,
        "licence_blocks.csv": licence_rows,
        "operators.csv": operator_rows,
        "formations.csv": sorted(formations.values(), key=lambda r: r["formation_id"]),
        "surveys.csv": surveys,
        "wells.csv": wells,
        "well_operators.csv": well_ops,
        "well_formations.csv": well_fms,
        "survey_operators.csv": survey_ops,
        "discoveries.csv": discoveries,
        "fields.csv": fields,
        **histories,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in out.items():
        _write(out_dir, name, rows)
    return {name: len(rows) for name, rows in out.items()}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fetch NCS data from Sodir FactPages.")
    parser.add_argument("--offline", action="store_true", help="Skip download; use data/raw/sodir")
    parser.add_argument("--raw", type=Path, default=RAW_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)

    manifest_path = args.out / "sodir_manifest.json"
    if args.offline:
        if not manifest_path.exists():
            sys.exit(f"--offline needs {manifest_path} from a previous download")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = download(args.raw)

    # Confidentiality is judged against the retrieval date, so reruns are repeatable.
    as_of = datetime.fromisoformat(manifest["retrieved_at"]).date()
    counts = transform(args.raw, args.out, as_of)
    manifest["output_rows"] = counts
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for name, count in counts.items():
        print(f"{name}: {count} rows")


if __name__ == "__main__":
    main()
