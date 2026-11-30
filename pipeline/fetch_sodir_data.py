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
import io
import json
import math
import re
import sys
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw" / "sodir"
OUT_DIR = REPO_ROOT / "data"

SOURCE_ID = "SODIR-FACTPAGES"


def ed50_to_wgs84(lat: float, lon: float) -> tuple[float, float]:
    """Convert ED50 degrees (lat, lon), h=0, using Position Vector Helmert.

    ED50 latitude >= 62.0 uses EPSG:1612 (including exact equality); otherwise
    EPSG:1613. These Norway operations have nominal accuracy about 1 m:
    https://epsg.io/1612 and https://epsg.io/1613 (parameters and ellipsoids).
    """
    if not (math.isfinite(lat) and math.isfinite(lon)
            and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("ED50 coordinates must be finite degrees in range")
    if lat >= 62.0:
        tx, ty, tz, rx, ry, rz, ppm = -116.641, -56.931, -110.559, 0.893, 0.921, -0.917, -3.52
    else:
        tx, ty, tz, rx, ry, rz, ppm = -90.365, -101.13, -123.384, 0.333, 0.077, 0.894, 1.994
    phi, lam = math.radians(lat), math.radians(lon)
    f = 1 / 297.0  # International 1924
    e2 = f * (2 - f)
    n = 6378388.0 / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    x = n * math.cos(phi) * math.cos(lam)
    y = n * math.cos(phi) * math.sin(lam)
    z = n * (1 - e2) * math.sin(phi)
    rx, ry, rz = (math.radians(r / 3600) for r in (rx, ry, rz))
    scale = 1 + ppm * 1e-6
    x, y, z = (tx + scale * (x - rz * y + ry * z),
               ty + scale * (rz * x + y - rx * z),
               tz + scale * (-ry * x + rx * y + z))
    f = 1 / 298.257223563  # WGS 84
    e2 = f * (2 - f)
    p = math.hypot(x, y)
    phi = math.atan2(z, p * (1 - e2))
    for _ in range(20):
        n = 6378137.0 / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        updated = math.atan2(z + e2 * n * math.sin(phi), p)
        if abs(updated - phi) < 1e-14:
            phi = updated
            break
        phi = updated
    return math.degrees(phi), math.degrees(math.atan2(y, x))


# Only these two blank source datums are inferred from identical ED50 parent
# surface coordinates. Recheck the parent evidence on every transformation.
_ED50_PARENT = {"30/9-19 A": "30/9-19", "34/7-29 SR": "34/7-29 S"}


def _check_well_datum(well: dict, wells_by_name: dict) -> None:
    datum = well.get("wlbGeodeticDatum", "").strip()
    if datum == "ED50":
        return
    name = well["wlbWellboreName"]
    parent = wells_by_name.get(_ED50_PARENT.get(name))
    if not datum and parent and parent.get("wlbGeodeticDatum", "").strip() == "ED50":
        try:
            coordinates = tuple(float(well[k]) for k in ("wlbNsDecDeg", "wlbEwDecDeg"))
            parent_coordinates = tuple(float(parent[k]) for k in ("wlbNsDecDeg", "wlbEwDecDeg"))
            if all(math.isfinite(v) for v in coordinates) and coordinates == parent_coordinates:
                return
        except (ValueError, KeyError):
            pass
    raise ValueError(f"well {name}: unexpected or missing geodetic datum")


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
AREA_URL = "https://factpages.sodir.no/downloads/csv/seaArea.zip"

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
    "well_survey_outlines.csv": ["well_id", "survey_id"],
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
    request = urllib.request.Request(AREA_URL, headers={"User-Agent": "geo-kg-fetch/1.0"})
    with urllib.request.urlopen(request, timeout=300) as response:
        body = response.read()
    (raw_dir / "seaArea.zip").write_bytes(body)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        (raw_dir / "seaArea.csv").write_bytes(archive.read("seaArea.csv"))
    csv.field_size_limit(2**31 - 1)
    with (raw_dir / "seaArea.csv").open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        next(reader)  # header
        rows = sum(1 for _ in reader)
    tables["seaArea"] = {
        "url": AREA_URL, "sha256": hashlib.sha256(body).hexdigest(), "rows": rows,
    }
    print(f"Downloaded seaArea: {rows} rows")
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


_WKT_TOKEN = re.compile(r"\s*([A-Za-z]+|[(),]|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)")


def _parse_outline(wkt: str) -> list:
    """Parse only 2-D POLYGON/MULTIPOLYGON; cache each polygon's bounding box."""
    wkt = wkt.strip()
    if not wkt:
        return []
    tokens, pos = [], 0
    while pos < len(wkt):
        match = _WKT_TOKEN.match(wkt, pos)
        if not match:
            raise ValueError("seaArea: invalid WKT token")
        tokens.append((match.group(1), match.start(1), match.end(1)))
        pos = match.end()
    index = 0

    def take(expected=None):
        nonlocal index
        if index == len(tokens) or (expected is not None and tokens[index][0].upper() != expected):
            raise ValueError("seaArea: invalid WKT nesting or coordinate")
        value = tokens[index][0]
        index += 1
        return value

    def ring():
        take("(")
        points = []
        while True:
            try:
                x = float(take())
                # Coordinates must be separated by whitespace, not just a sign.
                if index == len(tokens) or tokens[index][1] == tokens[index - 1][2]:
                    raise ValueError("coordinate separator")
                y = float(take())
                if not math.isfinite(x) or not math.isfinite(y):
                    raise ValueError("non-finite coordinate")
            except ValueError as exc:
                raise ValueError("seaArea: invalid finite 2-D WKT coordinate") from exc
            points.append((x, y))
            separator = take()
            if separator == ")":
                break
            if separator != ",":
                raise ValueError("seaArea: invalid WKT ring")
        if len(points) < 4 or points[0] != points[-1]:
            raise ValueError("seaArea: WKT ring must be closed with at least 4 points")
        return points

    def polygon():
        take("(")
        rings = [ring()]
        while index < len(tokens) and tokens[index][0] == ",":
            take(",")
            rings.append(ring())
        take(")")
        xs, ys = zip(*rings[0])
        return rings, (min(xs), min(ys), max(xs), max(ys))

    kind = take().upper()
    if kind not in {"POLYGON", "MULTIPOLYGON"}:
        raise ValueError("seaArea: expected POLYGON or MULTIPOLYGON WKT")
    if index < len(tokens) and tokens[index][0].upper() == "EMPTY":
        take("EMPTY")
        polygons = []
    elif kind == "POLYGON":
        polygons = [polygon()]
    else:
        take("(")
        polygons = [polygon()]
        while index < len(tokens) and tokens[index][0] == ",":
            take(",")
            polygons.append(polygon())
        take(")")
    if index != len(tokens):
        raise ValueError("seaArea: trailing WKT content")
    return polygons


def _ring_location(x: float, y: float, ring: list) -> int:
    """Return 0 outside, 1 strictly inside, 2 on a segment or vertex."""
    inside = False
    ax, ay = ring[0]
    for bx, by in ring[1:]:
        if (x - ax) * (by - ay) == (y - ay) * (bx - ax) and (
            min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by)
        ):
            return 2
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
        ax, ay = bx, by
    return int(inside)


def _within_outline(x: float, y: float, polygons: list) -> bool:
    # shortcut: planar test on lon/lat with straight segments between FactPages
    # vertices; switch to a geodesic library if outlines with long edges appear.
    for rings, (min_x, min_y, max_x, max_y) in polygons:
        if not (min_x <= x <= max_x and min_y <= y <= max_y):
            continue
        outer = _ring_location(x, y, rings[0])
        if outer == 2:
            return True
        if outer:
            holes = [_ring_location(x, y, hole) for hole in rings[1:]]
            if 2 in holes or 1 not in holes:
                return True
    return False


def _well_survey_outlines(raw_dir: Path, wells: list[dict], surveys: list[dict]) -> list[dict]:
    # Both seaArea outlines (FactMaps layer 4008, wkid 4230) and raw wells are
    # ED50; containment deliberately uses the original coordinates.
    path = raw_dir / "seaArea.csv"
    if not path.exists():
        raise ValueError("seaArea.csv is missing; re-run the fetch to download survey outlines")
    locations = []
    for well in wells:
        try:
            x, y = float(well["longitude"]), float(well["latitude"])
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError("non-finite coordinate")
        except ValueError as exc:
            raise ValueError(f"seaArea: invalid latitude/longitude for {well['well_id']}") from exc
        locations.append((well["well_id"], x, y))
    loaded = {survey["survey_id"] for survey in surveys}
    seen, pairs = set(), []
    csv.field_size_limit(2**31 - 1)
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            survey_id = f"SEA-{row['seaNpdidSurvey'].strip()}"
            if survey_id not in loaded or row["seaNetGross"].strip() != "net":
                continue
            if survey_id in seen:
                raise ValueError(f"seaArea: duplicate net row for {survey_id}")
            seen.add(survey_id)
            polygons = _parse_outline(row["seaAreaGeometryWKT"])
            for well_id, x, y in locations:
                if _within_outline(x, y, polygons):
                    pairs.append({"well_id": well_id, "survey_id": survey_id})
    if missing := loaded - seen:
        raise ValueError(f"seaArea: no net row for loaded surveys: {sorted(missing)}")
    return sorted(pairs, key=lambda row: (row["well_id"], row["survey_id"]))


# ---------------------------------------------------------------------------
# Transform
# ---------------------------------------------------------------------------

def transform(raw_dir: Path, out_dir: Path, as_of: date) -> dict[str, int]:
    """Turn raw FactPages tables into loader CSVs. Returns rows written per file."""
    wells_raw = _read(raw_dir, "wellbore_exploration_all")
    wells_by_name = {w["wlbWellboreName"]: w for w in wells_raw}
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
        _check_well_datum(w, wells_by_name)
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
        "well_survey_outlines.csv": _well_survey_outlines(raw_dir, wells, surveys),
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
