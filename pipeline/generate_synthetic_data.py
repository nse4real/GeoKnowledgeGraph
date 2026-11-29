"""Generate deterministic synthetic CSV inputs for the Neo4j loader."""

from __future__ import annotations

import argparse
import ast
import csv
import math
import random
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CYPHER_DIR = REPO_ROOT / "cypher"
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "synthetic"
CURATED_WELL_COUNT = 15
EXPECTED_NODE_COUNTS = {
    "DataSource": 3,
    "Basin": 5,
    "Operator": 8,
    "LicenceBlock": 6,
    "Formation": 10,
    "Well": CURATED_WELL_COUNT,
    "Survey": 6,
}

NODE_OUTPUTS = {
    "Basin": (
        "basins.csv",
        {
            "basin_id": "basinId",
            "name": "name",
            "country": "country",
            "basin_type": "type",
            "area_km2": "areaKm2",
            "maturity_status": "maturityStatus",
            "sediment_thickness_m": "sedimentThicknessM",
            "primary_play": "primaryPlay",
            "regulatory_body": "regulatoryBody",
            "source_id": "sourceId",
        },
    ),
    "Operator": (
        "operators.csv",
        {
            "operator_id": "operatorId",
            "name": "name",
            "country": "country",
            "operator_type": "type",
            "ticker": "ticker",
            "hq_city": "hqCity",
            "employee_count": "employeeCount",
            "source_id": "sourceId",
        },
    ),
    "Well": (
        "wells.csv",
        {
            "well_id": "wellId",
            "name": "name",
            "uwi": "uwi",
            "well_type": "wellType",
            "status": "status",
            "spud_date": "spudDate",
            "completion_date": "completionDate",
            "td_m": "tdM",
            "water_depth_m": "waterDepthM",
            "latitude": "latitude",
            "longitude": "longitude",
            "basin": "basin",
            "block_id": "blockId",
            "confidential": "confidential",
            "hdp": "hdp",
            "source_id": "sourceId",
            "content": "content",  # well result (OIL, GAS, DRY...); empty in synthetic data
        },
    ),
    "Formation": (
        "formations.csv",
        {
            "formation_id": "formationId",
            "name": "name",
            "geological_age": "geologicalAge",
            "lithology": "lithology",
            "top_depth_m": "topDepth_m",
            "base_depth_m": "baseDepth_m",
            "is_reservoir": "isReservoir",
            "is_source": "isSource",
            "is_seal": "isSeal",
            "avg_porosity_pct": "avgPorosityPct",
            "avg_perm_md": "avgPermMd",
            "domain_tags": "domainTags",
            "source_id": "sourceId",
        },
    ),
    "Survey": (
        "surveys.csv",
        {
            "survey_id": "surveyId",
            "name": "name",
            "survey_type": "type",
            "year": "year",
            "basin": "basin",
            "country": "country",
            "status": "status",
            "area_km2": "areaKm2",
            "acquisition_method": "acquisitionMethod",
            "processing_status": "processingStatus",
            "inline_spacing_m": "inlineSpacingM",
            "crossline_spacing_m": "crosslineSpacingM",
            "confidential": "confidential",
            "source_id": "sourceId",
        },
    ),
}

WELL_OPERATOR_COLUMNS = ["well_id", "operator_id", "stake_pct", "role"]
WELL_FORMATION_COLUMNS = [
    "well_id",
    "formation_id",
    "top_depth_m",
    "base_depth_m",
    "net_pay_m",
    "shows",
    "fluid_type",
    "swc",
]


def split_cypher_statements(script: str) -> list[str]:
    executable_lines = [
        line for line in script.splitlines() if not line.lstrip().startswith("//")
    ]
    executable = "\n".join(executable_lines)
    return [statement.strip() for statement in executable.split(";") if statement.strip()]


def _parse_value(expression: str) -> Any:
    expression = expression.strip()
    if expression == "null":
        return None
    if expression == "true":
        return True
    if expression == "false":
        return False
    date_match = re.fullmatch(r"date\((.*)\)", expression)
    if date_match:
        return _parse_value(date_match.group(1))
    if expression.startswith("[") and expression.endswith("]"):
        items = re.findall(r"'(?:[^'\\]|\\.)*'", expression)
        return [ast.literal_eval(item) for item in items]
    if expression.startswith(("'", '"')):
        return ast.literal_eval(expression)
    try:
        return int(expression)
    except ValueError:
        try:
            return float(expression)
        except ValueError as exc:
            raise ValueError(f"Unsupported Cypher value: {expression}") from exc


def _parse_property_lines(body: str) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    entries = re.split(r"(?:\n|,\s*(?=\w+\s*:))", body)
    for raw_line in entries:
        line = raw_line.strip().rstrip(",")
        if not line:
            continue
        match = re.fullmatch(r"(\w+)\s*:\s*(.+)", line)
        if not match:
            raise ValueError(f"Unsupported Cypher property line: {raw_line}")
        key, expression = match.groups()
        if key != "loadedAt":
            properties[key] = _parse_value(expression)
    return properties


def parse_curated_nodes(cypher_dir: Path = DEFAULT_CYPHER_DIR) -> dict[str, list[dict[str, Any]]]:
    path = cypher_dir / "02_load_nodes.cypher"
    nodes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    pattern = re.compile(
        r"MERGE\s+\((?P<variable>\w+):(?P<label>\w+)\s*"
        r"\{\s*(?P<key>\w+)\s*:\s*(?P<value>'(?:[^'\\]|\\.)*')\s*\}\)\s*"
        r"SET\s+(?P=variable)\s*\+=\s*\{(?P<properties>.*?)\}",
        re.DOTALL,
    )
    for statement in split_cypher_statements(path.read_text(encoding="utf-8")):
        match = pattern.fullmatch(statement)
        if not match:
            raise ValueError(f"Unsupported node statement in {path}: {statement[:100]}")
        properties = {match["key"]: _parse_value(match["value"])}
        properties.update(_parse_property_lines(match["properties"]))
        nodes[match["label"]].append(properties)

    actual_counts = {label: len(rows) for label, rows in nodes.items()}
    if actual_counts != EXPECTED_NODE_COUNTS:
        raise ValueError(
            f"Unexpected curated node counts: expected {EXPECTED_NODE_COUNTS}, got {actual_counts}"
        )
    return dict(nodes)


def parse_curated_relationships(
    cypher_dir: Path = DEFAULT_CYPHER_DIR,
) -> list[dict[str, Any]]:
    path = cypher_dir / "03_load_relationships.cypher"
    pattern = re.compile(
        r"MATCH\s+\((?P<start_variable>\w+):(?P<start_label>\w+)\s*"
        r"\{\s*\w+\s*:\s*(?P<start_id>'(?:[^'\\]|\\.)*')\s*\}\)\s*"
        r"MATCH\s+\((?P<end_variable>\w+):(?P<end_label>\w+)\s*"
        r"\{\s*\w+\s*:\s*(?P<end_id>'(?:[^'\\]|\\.)*')\s*\}\)\s*"
        r"MERGE\s+\((?P=start_variable)\)\s*-\[\s*\w+:(?P<type>\w+)"
        r"(?:\s*\{(?P<properties>.*?)\})?\s*\]\s*->\s*\((?P=end_variable)\).*",
        re.DOTALL,
    )
    relationships: list[dict[str, Any]] = []
    for statement in split_cypher_statements(path.read_text(encoding="utf-8")):
        match = pattern.fullmatch(statement)
        if not match:
            raise ValueError(f"Unsupported relationship statement in {path}: {statement[:100]}")
        relationships.append(
            {
                "start_label": match["start_label"],
                "start_id": ast.literal_eval(match["start_id"]),
                "end_label": match["end_label"],
                "end_id": ast.literal_eval(match["end_id"]),
                "type": match["type"],
                "properties": _parse_property_lines(match["properties"] or ""),
            }
        )
    return relationships


def _camel_to_snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _curated_rows(
    nodes: dict[str, list[dict[str, Any]]], label: str, column_map: dict[str, str]
) -> list[dict[str, Any]]:
    return [
        {csv_name: node.get(property_name) for csv_name, property_name in column_map.items()}
        for node in nodes[label]
    ]


def _all_property_rows(nodes: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    property_names = list(dict.fromkeys(key for node in nodes for key in node))
    columns = [_camel_to_snake(name) for name in property_names]
    rows = [
        {_camel_to_snake(name): node.get(name) for name in property_names}
        for node in nodes
    ]
    return columns, rows


def _generate_well_rows(
    total_wells: int,
    seed: int,
    nodes: dict[str, list[dict[str, Any]]],
    relationships: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    rng = random.Random(seed)
    curated_wells = {row["wellId"]: row for row in nodes["Well"]}
    curated_blocks = {row["blockId"]: row for row in nodes["LicenceBlock"]}
    formations = {row["formationId"]: row for row in nodes["Formation"]}

    block_wells: dict[str, list[dict[str, Any]]] = defaultdict(list)
    basin_operators: dict[str, list[str]] = defaultdict(list)
    basin_intervals: dict[str, dict[str, list[tuple[float, float]]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for relationship in relationships:
        start = relationship["start_id"]
        end = relationship["end_id"]
        relationship_type = relationship["type"]
        if (
            relationship_type == "CONTAINS"
            and relationship["start_label"] == "LicenceBlock"
            and relationship["end_label"] == "Well"
        ):
            well = curated_wells[end]
            if well["blockId"] != start:
                raise ValueError(f"Block mismatch for curated well {end}")
            block_wells[start].append(well)
        elif (
            relationship_type == "OPERATES_IN"
            and relationship["start_label"] == "Operator"
            and relationship["end_label"] == "Basin"
        ):
            if start not in basin_operators[end]:
                basin_operators[end].append(start)
        elif (
            relationship_type == "PENETRATES"
            and relationship["start_label"] == "Well"
            and relationship["end_label"] == "Formation"
        ):
            basin_id = curated_wells[start]["basin"]
            properties = relationship["properties"]
            top = float(properties["topDepth_m"])
            base = float(properties["baseDepth_m"])
            if top >= base:
                raise ValueError(f"Invalid curated PENETRATES interval for {start} and {end}")
            basin_intervals[basin_id][end].append((top, base))

    missing_blocks = set(curated_blocks) - set(block_wells)
    if missing_blocks:
        raise ValueError(f"Licence blocks without curated wells: {sorted(missing_blocks)}")

    basin_ids = {block["basinId"] for block in curated_blocks.values()}
    basin_td_ranges: dict[str, tuple[float, float]] = {}
    basin_templates: dict[str, list[tuple[dict[str, Any], float, float]]] = {}
    for basin_id in basin_ids:
        if not basin_operators[basin_id]:
            raise ValueError(f"No eligible operators for basin {basin_id}")
        if not basin_intervals[basin_id]:
            raise ValueError(f"No eligible formations for basin {basin_id}")
        depths = [
            float(well["tdM"]) for well in curated_wells.values() if well["basin"] == basin_id
        ]
        basin_td_ranges[basin_id] = (min(depths), max(depths))
        template = [
            (
                formations[formation_id],
                sum(interval[0] for interval in intervals) / len(intervals),
                sum(interval[1] for interval in intervals) / len(intervals),
            )
            for formation_id, intervals in basin_intervals[basin_id].items()
        ]
        template.sort(key=lambda item: (item[1], item[0]["formationId"]))
        basin_templates[basin_id] = template

    curated_type_status_pairs = [
        (well["wellType"], well["status"]) for well in nodes["Well"]
    ]
    generated_wells: list[dict[str, Any]] = []
    well_operators: list[dict[str, Any]] = []
    well_formations: list[dict[str, Any]] = []
    well_column_map = NODE_OUTPUTS["Well"][1]
    blocks = nodes["LicenceBlock"]

    for index in range(1, total_wells - CURATED_WELL_COUNT + 1):
        well_id = f"SYN-W-{index:04d}"
        block = blocks[(index - 1) % len(blocks)]
        block_id = block["blockId"]
        basin_id = block["basinId"]
        anchor = rng.choice(block_wells[block_id])

        distance_km = rng.uniform(0.0, 20.0)
        bearing = rng.uniform(0.0, 2.0 * math.pi)
        latitude = float(anchor["latitude"]) + math.degrees(distance_km / 6371.0) * math.cos(
            bearing
        )
        longitude = float(anchor["longitude"]) + math.degrees(
            distance_km / (6371.0 * math.cos(math.radians(float(anchor["latitude"]))))
        ) * math.sin(bearing)

        water_depths = [float(well["waterDepthM"]) for well in block_wells[block_id]]
        water_depth = 0.0 if basin_id == "PER-USA" else rng.uniform(
            min(water_depths), max(water_depths)
        )

        min_td, max_td = basin_td_ranges[basin_id]
        td_m = round(rng.uniform(min_td, max_td), 1)
        reference_bottom = max(base for _, _, base in basin_templates[basin_id])
        depth_scale = td_m * rng.uniform(0.93, 0.97) / reference_bottom
        previous_base = 0.0
        for formation, reference_top, reference_base in basin_templates[basin_id]:
            top = max(
                100.0,
                reference_top * depth_scale + rng.uniform(-2.0, 2.0),
                previous_base + 1.0,
            )
            thickness = (reference_base - reference_top) * depth_scale * rng.uniform(0.98, 1.02)
            base = min(top + thickness, td_m)
            top = round(top, 1)
            base = round(base, 1)
            if top >= base:
                raise ValueError(f"Unable to fit curated intervals within TD for {well_id}")
            previous_base = base

            is_reservoir = bool(formation["isReservoir"])
            net_pay = round((base - top) * rng.uniform(0.05, 0.25), 1) if is_reservoir else 0.0
            fluid_type = rng.choice(["oil", "gas"]) if is_reservoir else None
            well_formations.append(
                {
                    "well_id": well_id,
                    "formation_id": formation["formationId"],
                    "top_depth_m": top,
                    "base_depth_m": base,
                    "net_pay_m": net_pay,
                    "shows": fluid_type if is_reservoir else "none",
                    "fluid_type": fluid_type,
                    "swc": round(rng.uniform(0.10, 0.40), 2) if is_reservoir else None,
                }
            )

        spud_date = date.fromordinal(
            rng.randint(date(2000, 1, 1).toordinal(), date(2024, 12, 31).toordinal())
        )
        completion_date = spud_date + timedelta(days=rng.randint(60, 365))
        if completion_date > date(2025, 12, 31):
            raise ValueError(f"Generated completion date out of range for {well_id}")
        well_type, status = rng.choice(curated_type_status_pairs)
        properties = {
            "wellId": well_id,
            "name": f"SYN-Well-{index:04d}",
            "uwi": f"SYN-UWI-{index:04d}",
            "wellType": well_type,
            "status": status,
            "spudDate": spud_date.isoformat(),
            "completionDate": completion_date.isoformat(),
            "tdM": td_m,
            "waterDepthM": round(water_depth, 1),
            "latitude": round(latitude, 6),
            "longitude": round(longitude, 6),
            "basin": basin_id,
            "blockId": block_id,
            "confidential": spud_date.year >= 2023,
            "hdp": well_type == "production" and rng.random() < 0.7,
            "sourceId": "SYNTHETIC-V1",
        }
        generated_wells.append(
            {
                csv_name: properties.get(property_name)
                for csv_name, property_name in well_column_map.items()
            }
        )

        eligible_operators = basin_operators[basin_id]
        operating_operator = rng.choice(eligible_operators)
        weights = [rng.uniform(0.5, 1.5) for _ in eligible_operators]
        weight_total = sum(weights)
        stakes = [round(100.0 * weight / weight_total, 2) for weight in weights]
        stakes[-1] = round(100.0 - sum(stakes[:-1]), 2)
        if not math.isclose(sum(stakes), 100.0, abs_tol=1e-9):
            raise ValueError(f"Operator stakes do not sum to 100 for {well_id}")
        for operator_id, stake in zip(eligible_operators, stakes):
            well_operators.append(
                {
                    "well_id": well_id,
                    "operator_id": operator_id,
                    "stake_pct": stake,
                    "role": "operator" if operator_id == operating_operator else "non-operator",
                }
            )

    return generated_wells, well_operators, well_formations


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "|".join(str(item) for item in value)
    return value


def _write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: _csv_value(row.get(column)) for column in columns})


def generate(
    total_wells: int = 500,
    seed: int = 42,
    out_dir: Path = DEFAULT_OUT_DIR,
    cypher_dir: Path = DEFAULT_CYPHER_DIR,
) -> list[Path]:
    if total_wells <= CURATED_WELL_COUNT:
        raise ValueError(f"--wells must be greater than {CURATED_WELL_COUNT}")

    nodes = parse_curated_nodes(cypher_dir)
    relationships = parse_curated_relationships(cypher_dir)
    generated_wells, well_operators, well_formations = _generate_well_rows(
        total_wells, seed, nodes, relationships
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for label, (filename, column_map) in NODE_OUTPUTS.items():
        rows = _curated_rows(nodes, label, column_map)
        if label == "Well":
            rows.extend(generated_wells)
        path = out_dir / filename
        _write_csv(path, list(column_map), rows)
        written.append(path)

    for label, filename in (("LicenceBlock", "licence_blocks.csv"), ("DataSource", "data_sources.csv")):
        columns, rows = _all_property_rows(nodes[label])
        path = out_dir / filename
        _write_csv(path, columns, rows)
        written.append(path)

    for filename, columns, rows in (
        ("well_operators.csv", WELL_OPERATOR_COLUMNS, well_operators),
        ("well_formations.csv", WELL_FORMATION_COLUMNS, well_formations),
    ):
        path = out_dir / filename
        _write_csv(path, columns, rows)
        written.append(path)

    return written


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wells", type=int, default=500, help="Total well count (must be > 15)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.wells <= CURATED_WELL_COUNT:
        parser.error(f"--wells must be greater than {CURATED_WELL_COUNT}")
    paths = generate(total_wells=args.wells, seed=args.seed, out_dir=args.out)
    print(f"Wrote {len(paths)} CSV files with {args.wells} wells to {args.out}")


if __name__ == "__main__":
    main()
