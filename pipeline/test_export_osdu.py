"""Tests for the OSDU export: schema validation, data-key allowlist, sample drift."""

import copy
import json
import unittest

from export_osdu import (
    KIND_MARKER_SET,
    KIND_ORGANISATION,
    KIND_WELLBORE,
    SAMPLE_PATH,
    build_records,
    render_sample,
    validate,
)

# data.* is open (no additionalProperties:false), so typos would silently validate;
# assert the exact key set per kind instead.
DATA_KEYS = {
    KIND_ORGANISATION: {"OrganisationID", "OrganisationName", "Source"},
    KIND_WELLBORE: {
        "FacilityName", "FacilityID", "NameAliases", "FacilityOperators", "SpatialLocation",
        "VerticalMeasurements", "DefaultVerticalMeasurementID", "FacilityEvents", "Source",
    },
    KIND_MARKER_SET: {"Name", "WellboreID", "Markers", "Source"},
}


class ExportOsduTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build_records()

    def test_all_records_validate(self):
        errors = validate(self.records)
        self.assertEqual(errors, [])
        for kind in (KIND_ORGANISATION, KIND_WELLBORE, KIND_MARKER_SET):
            count = sum(1 for record in self.records if record["kind"] == kind)
            self.assertGreater(count, 0, kind)

    def test_data_keys_match_allowlist(self):
        for record in self.records:
            self.assertEqual(
                set(record["data"]),
                DATA_KEYS[record["kind"]],
                f"{record['id']}: data keys differ from the allowlist",
            )

    def test_committed_sample_matches_fresh_render(self):
        self.assertEqual(
            render_sample(self.records),
            SAMPLE_PATH.read_text(encoding="utf-8"),
            "Run `python pipeline/export_osdu.py` and review the diff.",
        )

    def test_broken_id_fails_validation(self):
        wellbore = next(r for r in self.records if r["kind"] == KIND_WELLBORE)
        broken = copy.deepcopy(wellbore)
        broken["id"] = broken["id"].replace("master-data--Wellbore", "master-data--Well")
        errors = validate([broken])
        self.assertTrue(errors, "a Wellbore record with a broken id must fail validation")
        self.assertIn("id", errors[0])

    def test_broken_nested_crs_id_fails_validation(self):
        wellbore = next(r for r in self.records if r["kind"] == KIND_WELLBORE)
        broken = copy.deepcopy(wellbore)
        broken["data"]["SpatialLocation"]["AsIngestedCoordinates"]["CoordinateReferenceSystemID"] = "not-a-crs-id"
        errors = validate([broken])
        self.assertTrue(errors, "a nested CRS id reached through cross-file $refs must be validated")
        self.assertTrue(any(
            "data/SpatialLocation/AsIngestedCoordinates/CoordinateReferenceSystemID" in error
            for error in errors
        ), errors)

    def test_non_ascii_names_exist(self):
        text = json.dumps(self.records, ensure_ascii=False)
        self.assertTrue(
            any(not char.isascii() for char in text),
            "the export must carry at least one non-ASCII (æ/ø/å) organisation or formation name",
        )


if __name__ == "__main__":
    unittest.main()
