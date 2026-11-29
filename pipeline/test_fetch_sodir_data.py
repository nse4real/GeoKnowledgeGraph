"""Offline test of the FactPages transform using tiny hand-made raw tables."""

import csv
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_sodir_data as fetch  # noqa: E402

RAW = {
    "wellbore_exploration_all": [
        # kept
        {"wlbWellboreName": "7120/8-1", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "WILDCAT", "wlbStatus": "P&A",
         "wlbEntryDate": "01.02.1984", "wlbCompletionDate": "03.04.1984",
         "wlbReleasedDate": "03.04.1986", "wlbTotalDepth": "2850.0", "wlbWaterDepth": "325.0",
         "wlbNsDecDeg": "71.6", "wlbEwDecDeg": "21.0", "wlbMainArea": "BARENTS SEA",
         "wlbMaxInclation": "1.5", "wlbNpdidWellbore": "100"},
        # dropped: never drilled
        {"wlbWellboreName": "1/1-9", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "WILDCAT",
         "wlbStatus": "WILL NEVER BE DRILLED", "wlbEntryDate": "", "wlbCompletionDate": "",
         "wlbReleasedDate": "", "wlbTotalDepth": "1000", "wlbWaterDepth": "",
         "wlbNsDecDeg": "56", "wlbEwDecDeg": "2", "wlbMainArea": "NORTH SEA",
         "wlbMaxInclation": "", "wlbNpdidWellbore": "101"},
        # dropped: no formation tops
        {"wlbWellboreName": "2/2-2", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "APPRAISAL", "wlbStatus": "P&A",
         "wlbEntryDate": "01.01.2000", "wlbCompletionDate": "02.02.2000",
         "wlbReleasedDate": "", "wlbTotalDepth": "3000", "wlbWaterDepth": "70",
         "wlbNsDecDeg": "56", "wlbEwDecDeg": "3", "wlbMainArea": "NORTH SEA",
         "wlbMaxInclation": "70", "wlbNpdidWellbore": "102"},
    ],
    "wellbore_formation_top": [
        {"wlbNpdidWellbore": "100", "lsuLevel": "FORMATION", "lsuTopDepth": "1150",
         "lsuBottomDepth": "1650", "lsuName": "KOLMULE FM", "lsuNameParent": "ADVENTDALEN GP",
         "lsuNpdidLithoStrat": "7"},
        {"wlbNpdidWellbore": "100", "lsuLevel": "GROUP", "lsuTopDepth": "1000",
         "lsuBottomDepth": "2000", "lsuName": "ADVENTDALEN GP", "lsuNameParent": "",
         "lsuNpdidLithoStrat": "8"},
    ],
    "licence": [
        {"prlName": "064", "prlMainArea": "Barents sea", "prlDateGranted": "01.06.1981",
         "prlNpdidLicence": "555"},
    ],
    "company": [
        {"cmpLongName": "Equinor Energy AS", "cmpNpdidCompany": "42", "cmpNationCode": "NO"},
    ],
    "survey": [
        {"seaName": "ST0001", "seaNpdidSurvey": "9", "seaStatus": "Ferdig",
         "seaGeographicalArea": "Barentshavet - Sør", "seaSurveyTypeMain":
         "Ordinær seismisk undersøkelse", "seaSurveyTypePart": "3D",
         "seaCompanyReported": "Equinor Energy AS", "seaDateStarting": "05.07.2001",
         "seaPlanFromDate": "", "sea3DKm2": "800"},
        {"seaName": "XX0002", "seaNpdidSurvey": "10", "seaStatus": "Avlyst",
         "seaGeographicalArea": "Nordsjøen", "seaSurveyTypeMain":
         "Ordinær seismisk undersøkelse", "seaSurveyTypePart": "2D",
         "seaCompanyReported": "Equinor Energy AS", "seaDateStarting": "",
         "seaPlanFromDate": "01.01.2010", "sea3DKm2": ""},
    ],
}


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


class TransformTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.raw, self.out = root / "raw", root / "out"
        self.raw.mkdir()
        for table, rows in RAW.items():
            with (self.raw / f"{table}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        self.counts = fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def tearDown(self):
        self.tmp.cleanup()

    def test_filters_and_links(self):
        self.assertEqual(self.counts["wells.csv"], 1)
        self.assertEqual(self.counts["surveys.csv"], 1)  # cancelled survey dropped
        well = _read(self.out / "wells.csv")[0]
        self.assertEqual(well["well_id"], "WLB-100")
        self.assertEqual(well["spud_date"], "1984-02-01")
        self.assertEqual(well["basin"], "NCS-BARENTS-SEA")
        self.assertEqual(well["block_id"], "PL064")
        self.assertEqual(well["confidential"], "false")
        tops = _read(self.out / "well_formations.csv")
        self.assertEqual([t["formation_id"] for t in tops], ["LSU-7"])  # group level skipped
        op = _read(self.out / "well_operators.csv")[0]
        self.assertEqual((op["operator_id"], op["role"]), ("CMP-42", "operator"))
        survey = _read(self.out / "surveys.csv")[0]
        self.assertEqual((survey["basin"], survey["year"]), ("NCS-BARENTS-SEA", "2001"))

    def test_headers_match_loader(self):
        for name, header in fetch.HEADERS.items():
            with (self.out / name).open(encoding="utf-8") as fh:
                self.assertEqual(fh.readline().strip().split(","), header, name)


if __name__ == "__main__":
    unittest.main()
