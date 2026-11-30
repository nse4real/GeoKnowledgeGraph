"""Offline test of the FactPages transform using tiny hand-made raw tables."""

import csv
import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_sodir_data as fetch  # noqa: E402

RAW = {
    "seaArea": [
        {"seaNpdidSurvey": "9", "seaNetGross": "net",
         "seaAreaGeometryWKT": "POLYGON ((0 0, 40 0, 40 80, 0 80, 0 0))"},
        {"seaNpdidSurvey": "9", "seaNetGross": "gross", "seaAreaGeometryWKT": "invalid"},
        {"seaNpdidSurvey": "10", "seaNetGross": "net",
         "seaAreaGeometryWKT": "POLYGON ((0 0, 40 0, 40 80, 0 80, 0 0))"},
        {"seaNpdidSurvey": "999", "seaNetGross": "net", "seaAreaGeometryWKT": "invalid"},
    ],
    "wellbore_exploration_all": [
        # kept
        {"wlbWellboreName": "7120/8-1", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "WILDCAT", "wlbStatus": "P&A",
         "wlbEntryDate": "01.02.1984", "wlbCompletionDate": "03.04.1984",
         "wlbReleasedDate": "03.04.1986", "wlbTotalDepth": "2850.0", "wlbWaterDepth": "325.0",
         "wlbNsDecDeg": "71.6", "wlbEwDecDeg": "21.0", "wlbMainArea": "BARENTS SEA",
         "wlbMaxInclation": "1.5", "wlbNpdidWellbore": "100", "wlbGeodeticDatum": "ED50"},
        # dropped: never drilled
        {"wlbWellboreName": "1/1-9", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "WILDCAT",
         "wlbStatus": "WILL NEVER BE DRILLED", "wlbEntryDate": "", "wlbCompletionDate": "",
         "wlbReleasedDate": "", "wlbTotalDepth": "1000", "wlbWaterDepth": "",
         "wlbNsDecDeg": "56", "wlbEwDecDeg": "2", "wlbMainArea": "NORTH SEA",
         "wlbMaxInclation": "", "wlbNpdidWellbore": "101", "wlbGeodeticDatum": "ED50"},
        # dropped: no formation tops
        {"wlbWellboreName": "2/2-2", "wlbDrillingOperator": "Equinor Energy AS",
         "wlbProductionLicence": "064", "wlbPurpose": "APPRAISAL", "wlbStatus": "P&A",
         "wlbEntryDate": "01.01.2000", "wlbCompletionDate": "02.02.2000",
         "wlbReleasedDate": "", "wlbTotalDepth": "3000", "wlbWaterDepth": "70",
         "wlbNsDecDeg": "56", "wlbEwDecDeg": "3", "wlbMainArea": "NORTH SEA",
         "wlbMaxInclation": "70", "wlbNpdidWellbore": "102", "wlbGeodeticDatum": "ED50"},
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

    def test_unexpected_loaded_datums_fail(self):
        for datum in ("", "WGS84", "ETRS89"):
            with self.subTest(datum=datum):
                self.write_history("wellbore_exploration_all", [
                    {**RAW["wellbore_exploration_all"][0], "wlbGeodeticDatum": datum}
                ])
                with self.assertRaisesRegex(ValueError, "geodetic datum"):
                    fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def test_known_blank_datums_require_matching_ed50_parent(self):
        for name, parent_name in fetch._ED50_PARENT.items():
            well = {**RAW["wellbore_exploration_all"][0],
                    "wlbWellboreName": name, "wlbGeodeticDatum": ""}
            parent = {**well, "wlbWellboreName": parent_name,
                      "wlbNpdidWellbore": "999", "wlbGeodeticDatum": "ED50"}
            self.write_history("wellbore_exploration_all", [well, parent])
            self.assertEqual(fetch.transform(self.raw, self.out, date(2026, 11, 29))["wells.csv"], 1)
            for parents in ([], [{**parent, "wlbGeodeticDatum": ""}],
                            [{**parent, "wlbNsDecDeg": "71.7"}]):
                with self.subTest(name=name, parents=parents):
                    self.write_history("wellbore_exploration_all", [well] + parents)
                    with self.assertRaisesRegex(ValueError, "geodetic datum"):
                        fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def test_loader_derives_coordinates_only_for_real_source(self):
        from neo4j_loader import Neo4jLoader, _CYPHER_MERGE_WELL

        loader = Neo4jLoader.__new__(Neo4jLoader)
        loader._execute_batch = MagicMock(return_value=1)
        path = self.out / "wells.csv"
        original = _read(path)
        self.assertEqual(loader.load_wells(path), 1)
        statement, rows, label = loader._execute_batch.call_args.args
        self.assertEqual((statement, label), (_CYPHER_MERGE_WELL, "Well"))
        self.assertEqual((rows[0]["latitude"], rows[0]["longitude"]), ("71.6", "21.0"))
        self.assertEqual((rows[0]["latitudeWgs84"], rows[0]["longitudeWgs84"]),
                         fetch.ed50_to_wgs84(71.6, 21.0))
        self.assertIn("latitudeWgs84  : row.latitudeWgs84", statement)
        self.assertIn("longitudeWgs84 : row.longitudeWgs84", statement)
        synthetic = {**original[0], "source_id": "SYNTHETIC-V1",
                     "latitude": "-20", "longitude": "130"}
        fetch._write(self.out, "wells.csv", [synthetic])
        with patch("neo4j_loader.ed50_to_wgs84", side_effect=AssertionError("synthetic conversion")):
            loader.load_wells(path)
        row = loader._execute_batch.call_args.args[1][0]
        self.assertIsNone(row["latitudeWgs84"])
        self.assertIsNone(row["longitudeWgs84"])

    def test_loader_rejects_invalid_real_coordinates_before_writing(self):
        from neo4j_loader import Neo4jLoader

        loader = Neo4jLoader.__new__(Neo4jLoader)
        loader._execute_batch = MagicMock()
        original = _read(self.out / "wells.csv")[0]
        for key, value in (("latitude", "NaN"), ("longitude", "181"), ("latitude", "")):
            fetch._write(self.out, "wells.csv", [{**original, key: value}])
            with self.assertRaises(ValueError):
                loader.load_wells(self.out / "wells.csv")
        loader._execute_batch.assert_not_called()

    def test_headers_match_loader(self):
        import neo4j_loader as loader

        self.assertEqual(fetch.HEADERS["licence_operators.csv"],
                         list(loader._LICENCE_OPERATOR_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["licence_licensees.csv"],
                         list(loader._LICENCE_LICENSEE_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["discoveries.csv"], list(loader._DISCOVERY_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["fields.csv"], list(loader._FIELD_COLUMN_MAP))
        self.assertEqual(fetch.HEADERS["well_survey_outlines.csv"],
                         list(loader._WELL_SURVEY_OUTLINE_COLUMN_MAP))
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

    def test_outline_transform_filters_and_sorts(self):
        self.assertEqual(self.counts["well_survey_outlines.csv"], 1)
        self.assertEqual(_read(self.out / "well_survey_outlines.csv"),
                         [{"well_id": "WLB-100", "survey_id": "SEA-9"}])
        self.write_history("seaArea", [RAW["seaArea"][2], RAW["seaArea"][0]])
        wells = [{"well_id": name, "latitude": "71", "longitude": "21"}
                 for name in ("WLB-2", "WLB-1")]
        self.assertEqual(fetch._well_survey_outlines(
            self.raw, wells, [{"survey_id": "SEA-9"}, {"survey_id": "SEA-10"}]
        ), [{"well_id": well, "survey_id": survey}
            for well in ("WLB-1", "WLB-2") for survey in ("SEA-10", "SEA-9")])

    def test_outline_empty_and_invalid_rows(self):
        net = RAW["seaArea"][0]
        for geometry in ("", "POLYGON EMPTY", "MULTIPOLYGON EMPTY"):
            self.write_history("seaArea", [{**net, "seaAreaGeometryWKT": geometry}])
            counts = fetch.transform(self.raw, self.out, date(2026, 11, 29))
            self.assertEqual(counts["well_survey_outlines.csv"], 0)
        for rows, message in (([net, net], "duplicate net row"),
                              ([RAW["seaArea"][1]], "no net row"),
                              ([{**net, "seaAreaGeometryWKT": "bad"}], "WKT")):
            with self.subTest(message=message):
                self.write_history("seaArea", rows)
                with self.assertRaisesRegex(ValueError, message):
                    fetch.transform(self.raw, self.out, date(2026, 11, 29))
        (self.raw / "seaArea.csv").unlink()
        with self.assertRaisesRegex(ValueError, "re-run the fetch"):
            fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def test_outline_invalid_loaded_coordinates(self):
        for key in ("wlbNsDecDeg", "wlbEwDecDeg"):
            for value in ("", "no", "NaN", "inf"):
                with self.subTest(key=key, value=value):
                    self.write_history("wellbore_exploration_all", [
                        {**RAW["wellbore_exploration_all"][0], key: value}
                    ])
                    with self.assertRaisesRegex(ValueError, "latitude/longitude.*WLB-100"):
                        fetch.transform(self.raw, self.out, date(2026, 11, 29))

    def test_outline_large_wkt_cell(self):
        geometry = "POLYGON ((" + "20 71," * 30000 + "20 71))"
        self.write_history("seaArea", [{**RAW["seaArea"][0], "seaAreaGeometryWKT": geometry}])
        with patch.object(csv, "field_size_limit", wraps=csv.field_size_limit) as limit:
            fetch.transform(self.raw, self.out, date(2026, 11, 29))
            limit.assert_called_with(2**31 - 1)

    def test_outline_loader_rerun_empty_and_unmatched(self):
        import neo4j_loader as module

        loader = module.Neo4jLoader.__new__(module.Neo4jLoader)
        loader._batch_size = 500
        loader._session = MagicMock()
        session = loader._session.return_value.__enter__.return_value
        session.run.return_value.single.return_value = {"matched": 1}
        path = self.out / "well_survey_outlines.csv"
        for _ in range(2):
            self.assertEqual(loader.load_well_survey_outlines(path), 1)
        for call in session.run.call_args_list:
            self.assertIn("MATCH (w:Well {wellId: row.wellId})", call.args[0])
            self.assertIn("MATCH (s:Survey {surveyId: row.surveyId})", call.args[0])
            self.assertIn("MERGE (w)-[:WITHIN_SURVEY_OUTLINE]->(s)", call.args[0])
            self.assertEqual(call.kwargs["rows"], [{"wellId": "WLB-100", "surveyId": "SEA-9"}])
        session.run.return_value.single.return_value = {"matched": 0}
        with self.assertRaisesRegex(ValueError, "WITHIN_SURVEY_OUTLINE.*unmatched endpoints"):
            loader.load_well_survey_outlines(path)
        fetch._write(self.out, "well_survey_outlines.csv", [])
        loader._session.reset_mock()
        self.assertEqual(loader.load_well_survey_outlines(path), 0)
        loader._session.assert_not_called()

    def test_cli_optional_outline_file(self):
        import neo4j_loader as module

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "well_survey_outlines.csv"
            for present in (False, True):
                if present:
                    fetch._write(Path(tmp), path.name, [])
                with patch.object(module.Neo4jLoader, "from_env") as factory, \
                     patch.object(sys, "argv", ["neo4j_loader.py", tmp]):
                    loader = factory.return_value.__enter__.return_value
                    module.main()
                    self.assertEqual(loader.load_well_survey_outlines.call_count, int(present))
                    if present:
                        loader.load_well_survey_outlines.assert_called_once_with(path)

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


class OutlineGeometryTest(unittest.TestCase):
    def test_square_and_boundaries(self):
        polygons = fetch._parse_outline(" polygon ((0 0, 4e0 0, 4 4, 0 4, 0 0)) \n")
        for point in ((2, 2), (0, 2), (4, 4), (0, 0), (2, 4)):
            self.assertTrue(fetch._within_outline(*point, polygons), point)
        with patch.object(fetch, "_ring_location", side_effect=AssertionError("bbox failed")):
            self.assertFalse(fetch._within_outline(5, 2, polygons))
        triangle = fetch._parse_outline("POLYGON ((0 0, 4 0, 0 4, 0 0))")
        self.assertFalse(fetch._within_outline(3, 3, triangle))  # within bbox, outside ring
        self.assertTrue(fetch._within_outline(2, 2, triangle))  # diagonal edge

    def test_multipolygon_hole_nesting(self):
        polygons = fetch._parse_outline(
            "MULTIPOLYGON (((0 0, 4 0, 4 4, 0 4, 0 0),"
            "(1 1, 3 1, 3 3, 1 3, 1 1)), ((10 10, 12 10, 12 12, 10 12, 10 10)))"
        )
        for point, inside in (((.5, .5), True), ((2, 2), False), ((1, 2), True),
                              ((1, 1), True), ((11, 11), True), ((6, 6), False)):
            self.assertEqual(fetch._within_outline(*point, polygons), inside, point)
        for wkt in ("", "POLYGON EMPTY", "MULTIPOLYGON EMPTY"):
            self.assertFalse(fetch._within_outline(0, 0, fetch._parse_outline(wkt)))

    def test_invalid_wkt(self):
        square = "POLYGON ((0 0, 4 0, 4 4, 0 0))"
        cases = ("POINT (0 0)", "POLYGON Z ((0 0 0, 1 0 0, 1 1 0, 0 0 0))",
                 "POLYGON ()", "MULTIPOLYGON ()", "POLYGON ((0 0, 1 0, 0 0))",
                 "POLYGON ((0 0, 1 0, 1 1, 0 1))", square + " junk", square + ")",
                 square[:-1], "POLYGON EMPTY ()", "MULTIPOLYGON (" + square + ")",
                 square.replace("4 0", "NaN 0"), square.replace("4 0", "1e999 0"),
                 square.replace("4 0", "4-0"), square.replace("4 0", "4 0 1"),
                 square.replace("4 0", "4 @ 0"), "POLYGON ((0 0,, 1 0, 1 1, 0 0))")
        for wkt in cases:
            with self.subTest(wkt=wkt), self.assertRaises(ValueError):
                fetch._parse_outline(wkt)


class OutlineDownloadTest(unittest.TestCase):
    def test_zip_manifest_counts_csv_records_and_hashes_archive(self):
        csv_body = io.StringIO(newline="")
        writer = csv.writer(csv_body)
        writer.writerow(["seaNpdidSurvey", "seaNetGross", "seaAreaGeometryWKT", "description"])
        writer.writerow(["9", "net", "POLYGON EMPTY", "large\n" + "x" * 150000])
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
            zipped.writestr("seaArea.csv", csv_body.getvalue())
            zipped.writestr("../unwanted.txt", "must not extract")
        body = archive.getvalue()
        with tempfile.TemporaryDirectory() as tmp, patch.object(fetch, "TABLES", ()), \
             patch.object(fetch.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = body
            manifest = fetch.download(Path(tmp))
            self.assertEqual(manifest["tables"]["seaArea"], {
                "url": fetch.AREA_URL, "sha256": hashlib.sha256(body).hexdigest(), "rows": 1,
            })
            self.assertEqual((Path(tmp) / "seaArea.zip").read_bytes(), body)
            self.assertEqual((Path(tmp) / "seaArea.csv").read_text(), csv_body.getvalue().replace("\r\n", "\n"))
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"seaArea.zip", "seaArea.csv"})
            request = urlopen.call_args.args[0]
            self.assertEqual(request.full_url, fetch.AREA_URL)
            self.assertEqual(request.get_header("User-agent"), "geo-kg-fetch/1.0")
            self.assertEqual(urlopen.call_args.kwargs["timeout"], 300)


if __name__ == "__main__":
    unittest.main()
