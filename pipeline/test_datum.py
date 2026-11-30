"""Independent golden vectors and real-snapshot bounds for ED50 conversion."""

import csv
import math
import unittest

from fetch_sodir_data import REPO_ROOT, ed50_to_wgs84


class DatumTests(unittest.TestCase):
    def test_explicit_epsg_golden_vectors(self):
        # Supplied reference: PROJ 9.8.1 / pyproj 3.8.0, explicit EPSG:1612
        # or EPSG:1613, geog2D (h=0), (latitude, longitude) degree axis order.
        # Reproduce with Transformer.from_pipeline("urn:ogc:def:coordinateOperation:EPSG::1612")
        # (or ::1613). No automatic CRS-to-CRS operation selection.
        # Operation definitions: https://epsg.io/1612 and https://epsg.io/1613.
        vectors = [
            ("31/2-1", (60.771989, 3.554408), (60.771487840, 3.552740731)),
            ("33/2-1", (61.99185, 1.545136), (61.991367087, 1.543328305)),
            ("boundary 62.0 north side", (62.0, 2.0), (61.999547044, 1.998257329)),
            ("7120/8-1", (71.409564, 20.435056), (71.409697329, 20.433496362)),
            ("7234/6-1", (72.64845, 34.847053), (72.648716643, 34.846284676)),
        ]
        for name, ed50, expected in vectors:
            with self.subTest(name=name):
                for actual, target in zip(ed50_to_wgs84(*ed50), expected):
                    self.assertAlmostEqual(actual, target, delta=1e-7)

    def test_real_well_shift_magnitude(self):
        with (REPO_ROOT / "data" / "wells.csv").open(encoding="utf-8", newline="") as fh:
            wells = list(csv.DictReader(fh))
        self.assertTrue(wells)
        for well in wells:
            lat, lon = float(well["latitude"]), float(well["longitude"])
            new_lat, new_lon = ed50_to_wgs84(lat, lon)
            dphi, dlam = math.radians(new_lat - lat), math.radians(new_lon - lon)
            a = (math.sin(dphi / 2) ** 2 + math.cos(math.radians(lat))
                 * math.cos(math.radians(new_lat)) * math.sin(dlam / 2) ** 2)
            metres = 6371000 * 2 * math.asin(math.sqrt(a))
            with self.subTest(well=well["name"]):
                self.assertGreater(metres, 30)
                self.assertLess(metres, 130)

    def test_invalid_coordinates(self):
        for lat, lon in ((math.nan, 2), (62, math.nan), (math.inf, 2),
                         (62, -math.inf), (-90.001, 2), (90.001, 2),
                         (62, -180.001), (62, 180.001)):
            with self.subTest(lat=lat, lon=lon), self.assertRaises(ValueError):
                ed50_to_wgs84(lat, lon)


if __name__ == "__main__":
    unittest.main()
