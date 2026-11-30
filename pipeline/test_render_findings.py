"""Check that the committed findings page matches a fresh render."""

import unittest

from render_findings import render
from verify_queries import ROOT


class RenderFindingsTests(unittest.TestCase):
    def test_committed_findings_match_snapshot(self):
        self.assertEqual(
            render(),
            (ROOT / "docs" / "FINDINGS.md").read_text(encoding="utf-8"),
            "Run `python pipeline/render_findings.py` and review the diff.",
        )


if __name__ == "__main__":
    unittest.main()
