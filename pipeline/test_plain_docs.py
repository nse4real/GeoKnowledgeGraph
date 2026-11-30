"""Offline checks for the plain-English documentation and its local links."""
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent.parent
PLAIN = ROOT / "docs" / "plain"
DOCUMENTS = {
    "README.md": "README.md",
    "CHANGELOG.md": "changelog.md",
    "docs/FINDINGS.md": "findings.md",
    "schema/graph_schema.md": "graph-schema.md",
    "schema/glossary.md": "glossary.md",
    "data/README.md": "data.md",
    "exports/osdu/README.md": "osdu-export.md",
    "pipeline/README.md": "pipeline.md",
    "cypher/README.md": "queries.md",
    "schema/README.md": "schema-folder.md",
    "notebooks/README.md": "notebooks.md",
}


def link_targets(markdown):
    """Collect inline links/images and reference-link definitions."""
    return re.findall(r"!?\[[^\]\n]*\]\(([^)\n]+)\)", markdown) + re.findall(
        r"^ {0,3}\[[^\]\n]+\]:\s*(\S+)", markdown, re.MULTILINE
    )


def local_targets(path, markdown):
    for target in link_targets(markdown):
        # Optional Markdown titles follow whitespace; angle brackets wrap URLs.
        target = target[1:target.index(">")] if target.startswith("<") else target.split()[0]
        url = urlsplit(target)
        if not url.scheme and not url.netloc:
            yield (path.parent / unquote(url.path)).resolve()


class PlainDocsTests(unittest.TestCase):
    def test_plain_docs_and_links(self):
        index = (PLAIN / "README.md").read_text(encoding="utf-8")
        for original_name, plain_name in DOCUMENTS.items():
            with self.subTest(original=original_name):
                original = ROOT / original_name
                plain = PLAIN / plain_name
                self.assertTrue(plain.is_file(), f"Missing {plain_name}")
                text = plain.read_text(encoding="utf-8")
                self.assertIn(plain.resolve(), local_targets(
                    original, original.read_text(encoding="utf-8")
                ), f"{original_name} must link to its plain version")
                self.assertTrue(text.startswith("Technical version: "))
                self.assertIn(original.resolve(), local_targets(plain, text.splitlines()[0]))
                self.assertTrue(text.rstrip().endswith("[Plain-English index](README.md)"))
                self.assertIn(plain.resolve(), local_targets(PLAIN / "README.md", index))

        for plain in sorted(PLAIN.glob("*.md")):
            for target in local_targets(plain, plain.read_text(encoding="utf-8")):
                with self.subTest(plain=plain.name, target=str(target)):
                    self.assertTrue(target.is_file(), f"Broken link in {plain.name}: {target}")


if __name__ == "__main__":
    unittest.main()
