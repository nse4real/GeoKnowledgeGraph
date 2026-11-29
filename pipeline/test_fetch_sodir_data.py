"""Offline test of the FactPages transform using tiny hand-made raw tables."""

import csv
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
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
        {"cmpLongName": "Z Field Operator AS", "cmpNpdidCompany": "45", "cmpNationCode": "NO"},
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
    "discovery": [
        {"dscNpdidDiscovery": "1", "dscName": "First", "wlbNpdidWellbore": "100",
         "dscDiscoveryYear": "1984", "dscHcType": "GAS", "dscCurrentActivityStatus": "Producing",
         "fldNpdidField": "500"},
        {"dscNpdidDiscovery": "2", "dscName": "Second", "wlbNpdidWellbore": "100",
         "dscDiscoveryYear": "1985", "dscHcType": "OIL", "dscCurrentActivityStatus": "Shut down",
         "fldNpdidField": "501"},
        {"dscNpdidDiscovery": "3", "dscName": "Third", "wlbNpdidWellbore": "100",
         "dscDiscoveryYear": "1986", "dscHcType": "GAS",
         "dscCurrentActivityStatus": "Included in other discovery", "fldNpdidField": ""},
        {"dscNpdidDiscovery": "4", "dscName": "Not drilled", "wlbNpdidWellbore": "101",
         "dscDiscoveryYear": "2000", "dscHcType": "OIL", "dscCurrentActivityStatus": "",
         "fldNpdidField": "999"},
        {"dscNpdidDiscovery": "5", "dscName": "No tops", "wlbNpdidWellbore": "102",
         "dscDiscoveryYear": "2000", "dscHcType": "OIL", "dscCurrentActivityStatus": "",
         "fldNpdidField": ""},
    ],
    "field": [
        {"fldNpdidField": "500", "fldName": "First field", "fldCurrentActivitySatus": "Producing",
         "fldHcType": "GAS", "fldMainArea": "Barents sea", "cmpNpdidCompany": "45",
         "cmpLongName": "Z Field Operator AS"},
        {"fldNpdidField": "501", "fldName": "Second field", "fldCurrentActivitySatus": "Shut down",
         "fldHcType": "OIL", "fldMainArea": "Barents sea", "cmpNpdidCompany": "",
         "cmpLongName": ""},
        {"fldNpdidField": "999", "fldName": "Unused field", "fldCurrentActivitySatus": "",
         "fldHcType": "OIL", "fldMainArea": "North sea", "cmpNpdidCompany": "99",
         "cmpLongName": "Unused AS"},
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
        self.assertEqual(fetch.HEADERS["discoveries.csv"], list(loader._DISCOVERY_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["fields.csv"], list(loader._FIELD_COLUMN_MAP))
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
        self.assertEqual([row["operator_id"] for row in operators],
                         ["CMP-42", "CMP-43", "CMP-44", "CMP-45"])
        self.assertEqual([row["country"] for row in operators], ["NO", "GB", "", "NO"])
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

    def test_discoveries_and_fields_filter_and_preserve_source(self):
        discoveries = _read(self.out / "discoveries.csv")
        fields = _read(self.out / "fields.csv")
        self.assertEqual(self.counts["discoveries.csv"], 3)
        self.assertEqual(self.counts["fields.csv"], 2)
        self.assertEqual([r["discovery_id"] for r in discoveries], ["DSC-1", "DSC-2", "DSC-3"])
        self.assertEqual({r["well_id"] for r in discoveries}, {"WLB-100"})
        self.assertEqual(discoveries[0], {
            "discovery_id": "DSC-1", "name": "First", "well_id": "WLB-100",
            "discovery_year": "1984", "hc_type": "GAS", "status": "Producing",
            "field_id": "FLD-500", "source_id": fetch.SOURCE_ID,
        })
        self.assertEqual(discoveries[2]["field_id"], "")
        self.assertEqual(discoveries[2]["status"], "Included in other discovery")
        self.assertEqual(fields, [
            {"field_id": "FLD-500", "name": "First field", "status": "Producing",
             "hc_type": "GAS", "main_area": "Barents sea", "operator_id": "CMP-45",
             "source_id": fetch.SOURCE_ID},
            {"field_id": "FLD-501", "name": "Second field", "status": "Shut down",
             "hc_type": "OIL", "main_area": "Barents sea", "operator_id": "",
             "source_id": fetch.SOURCE_ID},
        ])

    def test_field_operator_preserves_existing_company_and_allows_unknown_country(self):
        field = RAW["field"][0]
        for company_id, name, country in (("42", "Equinor Energy AS", "NO"),
                                          ("46", "Field source name", "")):
            with self.subTest(company_id=company_id):
                self.write_history("field", [
                    {**field, "cmpNpdidCompany": company_id, "cmpLongName": "Field source name"},
                    RAW["field"][1],
                ])
                fetch.transform(self.raw, self.out, date(2026, 11, 29))
                operators = _read(self.out / "operators.csv")
                operator = next(r for r in operators if r["operator_id"] == f"CMP-{company_id}")
                self.assertEqual((operator["name"], operator["country"]), (name, country))
                self.assertEqual(sum(r["operator_id"] == f"CMP-{company_id}" for r in operators), 1)

    def test_invalid_discovery_and_field_rows_fail(self):
        discovery, field = RAW["discovery"][0], RAW["field"][0]
        cases = [
            ("discovery", [discovery, discovery], "duplicate discovery_id"),
            ("discovery", [{**discovery, "dscNpdidDiscovery": " "}], "blank"),
            ("discovery", [{**discovery, "wlbNpdidWellbore": ""}], "blank"),
            ("discovery", [{**discovery, "fldNpdidField": "404"}], "field_id not found"),
            ("field", [field, field], "duplicate field_id"),
            ("field", [{**field, "fldNpdidField": ""}], "blank"),
        ]
        cases.extend(("discovery", [{**discovery, "dscDiscoveryYear": year}], "non-integer")
                     for year in ("", "1984.0", "not a year", "NaN"))
        for table, rows, message in cases:
            with self.subTest(table=table, rows=rows):
                self.write_history(table, rows)
                with self.assertRaisesRegex(ValueError, message):
                    fetch.transform(self.raw, self.out, date(2026, 11, 29))
                self.write_history(table, RAW[table])

    def test_loader_maps_nodes_and_skips_optional_edges(self):
        import neo4j_loader as module

        loader = module.Neo4jLoader.__new__(module.Neo4jLoader)
        loader._batch_size = 500
        loader._session = MagicMock()
        session = loader._session.return_value.__enter__.return_value
        session.run.return_value.single.side_effect = [{"matched": n} for n in (3, 2, 1)]
        self.assertEqual(loader.load_discoveries_and_fields(
            self.out / "discoveries.csv", self.out / "fields.csv"
        ), 11)
        calls = session.run.call_args_list
        self.assertEqual(calls[0].args[0], module._CYPHER_MERGE_DISCOVERY)
        self.assertEqual(calls[0].kwargs["rows"][0], {
            "discoveryId": "DSC-1", "name": "First", "wellId": "WLB-100",
            "discoveryYear": "1984", "hcType": "GAS", "status": "Producing",
            "fieldId": "FLD-500", "sourceId": fetch.SOURCE_ID,
        })
        self.assertEqual(calls[1].args[0], module._CYPHER_MERGE_FIELD)
        self.assertEqual(calls[1].kwargs["rows"][0]["mainArea"], "Barents sea")
        self.assertEqual(calls[1].kwargs["rows"][0]["sourceId"], fetch.SOURCE_ID)
        self.assertEqual([len(c.kwargs["rows"]) for c in calls[2:]], [3, 2, 1])
        self.assertEqual(calls[4].kwargs["rows"][0]["operatorId"], "CMP-45")

    def test_loader_rejects_missing_discovery_field_endpoints(self):
        from neo4j_loader import Neo4jLoader

        for counts, relationship in (([0], "DISCOVERED"), ([3, 0], "PART_OF"),
                                      ([3, 2, 0], "OPERATED_BY")):
            with self.subTest(relationship=relationship):
                loader = Neo4jLoader.__new__(Neo4jLoader)
                loader._batch_size = 500
                loader._session = MagicMock()
                session = loader._session.return_value.__enter__.return_value
                session.run.return_value.single.side_effect = [{"matched": n} for n in counts]
                with self.assertRaisesRegex(ValueError, relationship + ".*unmatched endpoints"):
                    loader.load_discoveries_and_fields(
                        self.out / "discoveries.csv", self.out / "fields.csv"
                    )

    def test_loader_accepts_empty_discovery_field_files(self):
        from neo4j_loader import Neo4jLoader

        for name in ("discoveries.csv", "fields.csv"):
            fetch._write(self.out, name, [])
        loader = Neo4jLoader.__new__(Neo4jLoader)
        loader._batch_size = 500
        loader._session = MagicMock()
        self.assertEqual(loader.load_discoveries_and_fields(
            self.out / "discoveries.csv", self.out / "fields.csv"
        ), 0)
        loader._session.assert_not_called()

    def test_cli_optional_discovery_field_pair(self):
        import neo4j_loader as module

        for present in ((), ("discoveries.csv",), ("fields.csv",),
                        ("discoveries.csv", "fields.csv")):
            with self.subTest(present=present), tempfile.TemporaryDirectory() as tmp:
                data_dir = Path(tmp)
                for name in present:
                    fetch._write(data_dir, name, [])
                loader = MagicMock()
                real_loader = module.Neo4jLoader.__new__(module.Neo4jLoader)
                real_loader._batch_size = 500
                real_loader._session = MagicMock()
                loader.load_discoveries_and_fields.side_effect = real_loader.load_discoveries_and_fields
                with patch.object(module.Neo4jLoader, "from_env") as factory, \
                     patch.object(sys, "argv", ["neo4j_loader.py", str(data_dir)]):
                    factory.return_value.__enter__.return_value = loader
                    if len(present) == 1:
                        with self.assertRaises(FileNotFoundError):
                            module.main()
                        loader.validate_graph.assert_not_called()
                    else:
                        module.main()
                        self.assertEqual(loader.load_discoveries_and_fields.call_count, bool(present))
                        loader.validate_graph.assert_called_once()
                real_loader._session.assert_not_called()

    def test_node_count_fallback_includes_discovery_and_field(self):
        from neo4j.exceptions import Neo4jError
        from neo4j_loader import Neo4jLoader

        loader = Neo4jLoader.__new__(Neo4jLoader)
        loader._session = MagicMock()
        session = loader._session.return_value.__enter__.return_value
        result = MagicMock()
        result.single.return_value = {"c": 0}
        session.run.side_effect = [Neo4jError("APOC unavailable")] + [result] * 9
        counts = loader.get_node_counts()
        self.assertEqual((counts["Discovery"], counts["Field"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
