"""Offline test of the FactPages transform using tiny hand-made raw tables."""

import csv
import sys
import tempfile
import unittest
from unittest.mock import MagicMock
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
        {"prlName": "999", "prlMainArea": "North sea", "prlDateGranted": "01.01.2000",
         "prlNpdidLicence": "999"},
    ],
    "company": [
        {"cmpLongName": "Equinor Energy AS", "cmpNpdidCompany": "42", "cmpNationCode": "NO"},
        {"cmpLongName": "History Company AS", "cmpNpdidCompany": "43", "cmpNationCode": "GB"},
    ],
    "licence_oper_hst": [
        {"prlName": "064", "prlNpdidLicence": "555", "cmpNpdidCompany": "43",
         "cmpLongName": "History Company AS", "prlOperDateValidFrom": "01.06.1981",
         "prlOperDateValidTo": "27.01.2022"},
        {"prlName": "064", "prlNpdidLicence": "555", "cmpNpdidCompany": "42",
         "cmpLongName": "An earlier company name", "prlOperDateValidFrom": "28.01.2022",
         "prlOperDateValidTo": ""},
        # Unused licence: filtered before validating dates or adding its company.
        {"prlName": "999", "prlNpdidLicence": "999", "cmpNpdidCompany": "99",
         "cmpLongName": "Unused AS", "prlOperDateValidFrom": "", "prlOperDateValidTo": ""},
    ],
    "licence_licensee_hst": [
        {"prlName": "064", "prlNpdidLicence": "555", "cmpNpdidCompany": "44",
         "cmpLongName": "Partner AS", "prlLicenseeDateValidFrom": "01.06.1981",
         "prlLicenseeDateValidTo": "", "prlLicenseeInterest": "90.000000"},
        {"prlName": "064", "prlNpdidLicence": "555", "cmpNpdidCompany": "43",
         "cmpLongName": "History Company AS", "prlLicenseeDateValidFrom": "01.06.1981",
         "prlLicenseeDateValidTo": "27.01.2022", "prlLicenseeInterest": "10.000000"},
        {"prlName": "999", "prlNpdidLicence": "999", "cmpNpdidCompany": "99",
         "cmpLongName": "Unused AS", "prlLicenseeDateValidFrom": "",
         "prlLicenseeDateValidTo": "", "prlLicenseeInterest": "invalid"},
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
        import neo4j_loader as loader

        self.assertEqual(fetch.HEADERS["licence_operators.csv"],
                         list(loader._LICENCE_OPERATOR_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["licence_licensees.csv"],
                         list(loader._LICENCE_LICENSEE_COLUMN_MAP))
        for name, header in fetch.HEADERS.items():
            with (self.out / name).open(encoding="utf-8") as fh:
                self.assertEqual(fh.readline().strip().split(","), header, name)

    def test_licence_history_and_company_preservation(self):
        self.assertEqual(_read(self.out / "licence_operators.csv"), [
            {"licence_id": "PL064", "operator_id": "CMP-43", "valid_from": "1981-06-01",
             "valid_to": "2022-01-27"},
            {"licence_id": "PL064", "operator_id": "CMP-42", "valid_from": "2022-01-28",
             "valid_to": ""},
        ])
        partners = _read(self.out / "licence_licensees.csv")
        self.assertEqual(len(partners), 2)
        self.assertEqual(partners[0], {
            "licence_id": "PL064", "operator_id": "CMP-44", "valid_from": "1981-06-01",
            "valid_to": "", "interest_pct": "90.000000",
        })
        operators = _read(self.out / "operators.csv")
        self.assertEqual([row["operator_id"] for row in operators], ["CMP-42", "CMP-43", "CMP-44"])
        self.assertEqual([row["country"] for row in operators], ["NO", "GB", ""])
        self.assertEqual((self.out / "operators.csv").read_bytes().splitlines()[1],
                         b"CMP-42,Equinor Energy AS,NO,,,,,SODIR-FACTPAGES")
        self.assertEqual(len(_read(self.out / "licence_blocks.csv")), 1)

    def write_history(self, table, rows):
        with (self.raw / f"{table}.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(RAW[table][0]))
            writer.writeheader()
            writer.writerows(rows)

    def test_invalid_periods_fail(self):
        for table, prefix in (("licence_oper_hst", "prlOper"),
                              ("licence_licensee_hst", "prlLicensee")):
            row = RAW[table][0]
            for rows in (
                [row, row],
                [{**row, f"{prefix}DateValidFrom": ""}],
                [{**row, f"{prefix}DateValidTo": "31.05.1981"}],
            ):
                with self.subTest(table=table, rows=rows):
                    self.write_history(table, rows)
                    with self.assertRaises(ValueError):
                        fetch.transform(self.raw, self.out, date(2026, 11, 29))
            self.write_history(table, RAW[table])

    def test_invalid_interest_fails(self):
        for interest in ("", "not a number", "NaN", "inf", "-0.1", "100.1"):
            with self.subTest(interest=interest):
                self.write_history("licence_licensee_hst", [
                    {**RAW["licence_licensee_hst"][0], "prlLicenseeInterest": interest},
                ])
                with self.assertRaises(ValueError):
                    fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def test_interest_boundaries_and_successive_periods(self):
        row = RAW["licence_licensee_hst"][0]
        self.write_history("licence_licensee_hst", [
            {**row, "prlLicenseeDateValidTo": "27.01.2022", "prlLicenseeInterest": "0"},
            {**row, "prlLicenseeDateValidFrom": "28.01.2022", "prlLicenseeInterest": "100"},
        ])
        fetch.transform(self.raw, self.out, date(2026, 11, 29))
        self.assertEqual([r["interest_pct"] for r in _read(self.out / "licence_licensees.csv")],
                         ["0", "100"])

    def test_loader_counts_history_rows_and_passes_period_properties(self):
        from neo4j_loader import Neo4jLoader

        loader = Neo4jLoader.__new__(Neo4jLoader)
        loader._batch_size = 500
        loader._session = MagicMock()
        session = loader._session.return_value.__enter__.return_value
        session.run.return_value.single.return_value = {"matched": 2}
        self.assertEqual(loader.load_licence_relationships(
            self.out / "licence_operators.csv", self.out / "licence_licensees.csv"
        ), 4)
        periods = [call.kwargs["rows"] for call in session.run.call_args_list]
        self.assertEqual(periods[0][0], {
            "licenceId": "PL064", "operatorId": "CMP-43",
            "validFrom": "1981-06-01", "validTo": "2022-01-27",
        })
        self.assertEqual(periods[1][0]["interestPct"], "90.000000")
        self.assertIsNone(periods[1][0]["validTo"])

    def test_loader_rejects_missing_history_endpoints(self):
        from neo4j_loader import Neo4jLoader

        for counts, relationship in (([0], "OPERATOR_OF"), ([2, 0], "LICENSEE_OF")):
            with self.subTest(relationship=relationship):
                loader = Neo4jLoader.__new__(Neo4jLoader)
                loader._batch_size = 500
                loader._session = MagicMock()
                session = loader._session.return_value.__enter__.return_value
                session.run.return_value.single.side_effect = [{"matched": n} for n in counts]
                with self.assertRaisesRegex(ValueError, relationship + ".*unmatched endpoints"):
                    loader.load_licence_relationships(
                        self.out / "licence_operators.csv", self.out / "licence_licensees.csv"
                    )


if __name__ == "__main__":
    unittest.main()
