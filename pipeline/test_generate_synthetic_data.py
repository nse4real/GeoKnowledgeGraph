from __future__ import annotations

import ast
import csv
import io
import math
import re
import tempfile
import unittest
from collections import defaultdict
from contextlib import redirect_stderr
from datetime import date
from pathlib import Path

import generate_synthetic_data as generator

REPO_ROOT = Path(__file__).resolve().parent.parent
LOADER_PATH = REPO_ROOT / "pipeline" / "neo4j_loader.py"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def header(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle).fieldnames or [])


def haversine_km(latitude_1: float, longitude_1: float, latitude_2: float, longitude_2: float) -> float:
    lat_1, lon_1, lat_2, lon_2 = map(
        math.radians, (latitude_1, longitude_1, latitude_2, longitude_2)
    )
    d_lat = lat_2 - lat_1
    d_lon = lon_2 - lon_1
    value = math.sin(d_lat / 2) ** 2 + math.cos(lat_1) * math.cos(lat_2) * math.sin(d_lon / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(value))


class SyntheticDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.out_dir = Path(cls.temp_dir.name)
        generator.main(["--out", str(cls.out_dir)])
        cls.nodes = generator.parse_curated_nodes()
        cls.relationships = generator.parse_curated_relationships()
        cls.rows = {
            path.stem: read_csv(path)
            for path in cls.out_dir.glob("*.csv")
        }
        cls.wells_by_id = {row["well_id"]: row for row in cls.rows["wells"]}
        cls.curated_wells = {row["wellId"]: row for row in cls.nodes["Well"]}
        cls.blocks_by_id = {row["block_id"]: row for row in cls.rows["licence_blocks"]}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp_dir.cleanup()

    def test_headers_equal_loader_column_maps(self) -> None:
        tree = ast.parse(LOADER_PATH.read_text(encoding="utf-8"))
        assignments = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.endswith("_COLUMN_MAP"):
                        assignments[target.id] = list(ast.literal_eval(node.value))

        expected_maps = {
            "data_sources.csv": "_DATA_SOURCE_COLUMN_MAP",
            "basins.csv": "_BASIN_COLUMN_MAP",
            "licence_blocks.csv": "_LICENCE_BLOCK_COLUMN_MAP",
            "operators.csv": "_OPERATOR_COLUMN_MAP",
            "wells.csv": "_WELL_COLUMN_MAP",
            "formations.csv": "_FORMATION_COLUMN_MAP",
            "surveys.csv": "_SURVEY_COLUMN_MAP",
            "well_operators.csv": "_WELL_OPERATOR_COLUMN_MAP",
            "well_formations.csv": "_WELL_FORMATION_COLUMN_MAP",
        }
        self.assertEqual(set(self.rows), {Path(name).stem for name in expected_maps})
        for filename, map_name in expected_maps.items():
            with self.subTest(filename=filename):
                self.assertEqual(header(self.out_dir / filename), assignments[map_name])

    def test_determinism_and_stable_ids(self) -> None:
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            first_dir = Path(first)
            second_dir = Path(second)
            generator.main(["--wells", "40", "--seed", "17", "--out", first])
            generator.main(["--wells", "40", "--seed", "17", "--out", second])
            first_files = {path.name: path.read_bytes() for path in first_dir.glob("*.csv")}
            second_files = {path.name: path.read_bytes() for path in second_dir.glob("*.csv")}
            self.assertEqual(first_files, second_files)
            self.assertNotIn(b"\r\n", b"".join(first_files.values()))
            first_ids = [row["well_id"] for row in read_csv(first_dir / "wells.csv")]

        with tempfile.TemporaryDirectory() as other_seed:
            generator.main(["--wells", "40", "--seed", "18", "--out", other_seed])
            other_wells = read_csv(Path(other_seed) / "wells.csv")
            self.assertEqual([row["well_id"] for row in other_wells], first_ids)

    def test_wells_must_exceed_curated_count(self) -> None:
        for count in (15, 14):
            with self.subTest(count=count), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    generator.main(["--wells", str(count), "--out", str(self.out_dir)])
                self.assertEqual(raised.exception.code, 2)

    def test_referential_integrity(self) -> None:
        basin_ids = {row["basin_id"] for row in self.rows["basins"]}
        operator_ids = {row["operator_id"] for row in self.rows["operators"]}
        formation_ids = {row["formation_id"] for row in self.rows["formations"]}
        source_ids = {row["source_id"] for row in self.rows["data_sources"]}
        well_ids = set(self.wells_by_id)
        block_ids = set(self.blocks_by_id)
        self.assertEqual(len(well_ids), 500)
        self.assertEqual(len(self.rows["basins"]), 5)
        self.assertEqual(len(self.rows["operators"]), 8)
        self.assertEqual(len(self.rows["formations"]), 10)
        self.assertEqual(len(self.rows["surveys"]), 6)
        self.assertEqual(len(block_ids), 6)
        self.assertEqual(len(source_ids), 3)

        for block in self.rows["licence_blocks"]:
            self.assertIn(block["basin_id"], basin_ids)
            self.assertIn(block["source_id"], source_ids)
        for well in self.rows["wells"]:
            self.assertIn(well["basin"], basin_ids)
            self.assertIn(well["block_id"], block_ids)
            self.assertEqual(well["basin"], self.blocks_by_id[well["block_id"]]["basin_id"])
            self.assertIn(well["source_id"], source_ids)
        for filename, id_column in (
            ("operators", "operator_id"),
            ("formations", "formation_id"),
            ("surveys", "survey_id"),
            ("basins", "basin_id"),
        ):
            for row in self.rows[filename]:
                self.assertIn(row["source_id"], source_ids, (filename, row[id_column]))

        generated_ids = {well_id for well_id in well_ids if well_id.startswith("SYN-")}
        self.assertEqual(len(generated_ids), 485)
        for filename in ("well_operators", "well_formations"):
            self.assertTrue(self.rows[filename])
            self.assertEqual({row["well_id"] for row in self.rows[filename]}, generated_ids)
        for row in self.rows["well_operators"]:
            self.assertIn(row["operator_id"], operator_ids)
        for row in self.rows["well_formations"]:
            self.assertIn(row["formation_id"], formation_ids)

    def test_generated_well_plausibility(self) -> None:
        block_curated_wells: dict[str, list[dict]] = defaultdict(list)
        basin_operators: dict[str, set[str]] = defaultdict(set)
        basin_formations: dict[str, set[str]] = defaultdict(set)
        for relationship in self.relationships:
            start = relationship["start_id"]
            end = relationship["end_id"]
            if relationship["type"] == "CONTAINS" and relationship["start_label"] == "LicenceBlock":
                block_curated_wells[start].append(self.curated_wells[end])
            elif relationship["type"] == "OPERATES_IN":
                basin_operators[end].add(start)
            elif relationship["type"] == "PENETRATES":
                basin_formations[self.curated_wells[start]["basin"]].add(end)

        self.assertEqual(set(block_curated_wells), set(self.blocks_by_id))
        operators_by_well: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in self.rows["well_operators"]:
            operators_by_well[row["well_id"]].append(row)
        formations_by_well: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in self.rows["well_formations"]:
            formations_by_well[row["well_id"]].append(row)

        generated_wells = [row for row in self.rows["wells"] if row["well_id"].startswith("SYN-")]
        self.assertEqual(
            [row["well_id"] for row in generated_wells],
            [f"SYN-W-{index:04d}" for index in range(1, 486)],
        )
        for well in generated_wells:
            with self.subTest(well=well["well_id"]):
                well_id = well["well_id"]
                self.assertTrue(well["name"].startswith("SYN-"))
                self.assertTrue(well["uwi"].startswith("SYN-"))
                self.assertEqual(well["source_id"], "SYNTHETIC-V1")
                spud = date.fromisoformat(well["spud_date"])
                completion = date.fromisoformat(well["completion_date"])
                self.assertLess(spud, completion)
                self.assertLessEqual(completion, date(2025, 12, 31))

                anchors = block_curated_wells[well["block_id"]]
                distances = [
                    haversine_km(
                        float(well["latitude"]),
                        float(well["longitude"]),
                        float(anchor["latitude"]),
                        float(anchor["longitude"]),
                    )
                    for anchor in anchors
                ]
                self.assertLessEqual(min(distances), 25.0)
                curated_depths = [float(anchor["waterDepthM"]) for anchor in anchors]
                water_depth = float(well["water_depth_m"])
                if well["basin"] == "PER-USA":
                    self.assertEqual(water_depth, 0.0)
                else:
                    self.assertGreaterEqual(water_depth, min(curated_depths))
                    self.assertLessEqual(water_depth, max(curated_depths))

                well_operators = operators_by_well[well_id]
                self.assertEqual(sum(row["role"] == "operator" for row in well_operators), 1)
                self.assertTrue(all(row["role"] in {"operator", "non-operator"} for row in well_operators))
                self.assertTrue(math.isclose(
                    sum(float(row["stake_pct"]) for row in well_operators), 100.0, abs_tol=1e-9
                ))
                self.assertLessEqual(
                    {row["operator_id"] for row in well_operators}, basin_operators[well["basin"]]
                )

                intervals = sorted(formations_by_well[well_id], key=lambda row: float(row["top_depth_m"]))
                self.assertTrue(intervals)
                self.assertEqual(
                    {row["formation_id"] for row in intervals}, basin_formations[well["basin"]]
                )
                previous_base = 0.0
                for interval in intervals:
                    top = float(interval["top_depth_m"])
                    base = float(interval["base_depth_m"])
                    self.assertGreater(top, previous_base)
                    self.assertLess(top, base)
                    self.assertLessEqual(base, float(well["td_m"]))
                    self.assertGreaterEqual(float(interval["net_pay_m"]), 0.0)
                    self.assertLessEqual(float(interval["net_pay_m"]), base - top)
                    previous_base = base

    def test_generated_td_matches_curated_basin_range(self) -> None:
        curated_depths: dict[str, list[float]] = defaultdict(list)
        for well in self.curated_wells.values():
            curated_depths[well["basin"]].append(float(well["tdM"]))

        for well in self.rows["wells"]:
            if not well["well_id"].startswith("SYN-"):
                continue
            with self.subTest(well=well["well_id"]):
                depths = curated_depths[well["basin"]]
                self.assertGreaterEqual(float(well["td_m"]), min(depths) * 0.9)
                self.assertLessEqual(float(well["td_m"]), max(depths) * 1.1)

    def test_generated_well_type_status_pairs_exist_in_curated_wells(self) -> None:
        curated_pairs = {
            (well["wellType"], well["status"]) for well in self.curated_wells.values()
        }
        for well in self.rows["wells"]:
            if well["well_id"].startswith("SYN-"):
                with self.subTest(well=well["well_id"]):
                    self.assertIn((well["well_type"], well["status"]), curated_pairs)

    def test_curated_rows_round_trip(self) -> None:
        basins = {row["basin_id"]: row for row in self.rows["basins"]}
        self.assertEqual(basins["CNS-UK"]["name"], "Central North Sea (UK)")
        self.assertEqual(basins["CNS-UK"]["area_km2"], "55000.0")
        operators = {row["operator_id"]: row for row in self.rows["operators"]}
        self.assertEqual(operators["NAMCOR"]["ticker"], "")
        self.assertEqual(operators["PETROBRAS"]["name"], "Petróleo Brasileiro S.A. (Petrobras)")
        formations = {row["formation_id"]: row for row in self.rows["formations"]}
        self.assertEqual(formations["FM-AARE"]["name"], "Åre Formation")
        self.assertEqual(
            formations["FM-AARE"]["domain_tags"], "reservoir|fluvial|proven"
        )
        self.assertEqual(formations["FM-APTIAN-SALT"]["avg_porosity_pct"], "")
        self.assertEqual(self.wells_by_id["UKCS-30-6-1"]["spud_date"], "1966-09-14")
        self.assertEqual(self.blocks_by_id["PER-MIDLAND-A"]["licence_round"], "")
        sources = {row["source_id"]: row for row in self.rows["data_sources"]}
        self.assertEqual(sources["NPD-FACTPAGES"]["url"], "https://factpages.npd.no")
        for path in self.out_dir.glob("*.csv"):
            self.assertNotIn("loaded_at", header(path))
            self.assertNotIn("datetime()", path.read_text(encoding="utf-8"))

    def test_statement_splitter_keeps_every_statement(self) -> None:
        tree = ast.parse(LOADER_PATH.read_text(encoding="utf-8"))
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "split_cypher_statements"
        )
        namespace = {}
        module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
        exec(compile(module, str(LOADER_PATH), "exec"), namespace)
        splitter = namespace["split_cypher_statements"]

        for filename in (
            "01_create_constraints.cypher",
            "02_load_nodes.cypher",
            "03_load_relationships.cypher",
        ):
            with self.subTest(filename=filename):
                script = (REPO_ROOT / "cypher" / filename).read_text(encoding="utf-8")
                executable = "\n".join(
                    line for line in script.splitlines() if not line.lstrip().startswith("//")
                )
                expected = len(re.findall(r"(?m)^(?:MERGE|CREATE)\b", executable))
                statements = splitter(script)
                self.assertEqual(len(statements), expected)
                self.assertTrue(
                    all(re.match(r"(?:MATCH|MERGE|CREATE)\b", stmt) for stmt in statements)
                )


if __name__ == "__main__":
    unittest.main()
