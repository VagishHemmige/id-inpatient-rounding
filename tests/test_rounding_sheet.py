"""Tests for the rounding sheet generator. Standard library only.

Run from the repository root:  python3 -m unittest discover tests

The layout fingerprint is a hash of the blank template's body. It was taken
when the generator matched the approved v9 sheet exactly. If you change the
layout on purpose, render the new blank sheet, check it, and then replace
LAYOUT_SHA256 with the hash this test prints.
"""

import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugin" / "skills" / "rounding-sheet"
sys.path.insert(0, str(SKILL / "scripts"))
import rounding_sheet as rs  # noqa: E402

LAYOUT_SHA256 = "bb49ab5f2c1755129a9f6345fe313a0fb50bbaa01707de936357c01aa6f5e1d3"


def body(xml):
    return xml[xml.index("<w:body>"):xml.index("<w:sectPr")]


class Layout(unittest.TestCase):
    def test_blank_layout_unchanged(self):
        digest = hashlib.sha256(body(rs.document_xml(None)).encode()).hexdigest()
        self.assertEqual(digest, LAYOUT_SHA256, f"blank layout changed; new fingerprint is {digest}")

    def test_writes_valid_package(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "blank.docx"
            rs.write_docx(out)
            with zipfile.ZipFile(out) as z:
                self.assertIn("word/document.xml", z.namelist())
                core = z.read("docProps/core.xml").decode()
                self.assertNotIn("creator", core)  # no author metadata


class Fill(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((SKILL / "examples" / "sample_patients.json").read_text(encoding="utf-8"))

    def fill(self, data, pad=True):
        err = io.StringIO()
        with redirect_stderr(err):
            xml = rs.document_xml(data, pad, warn_out=err)
        return xml, err.getvalue()

    def test_sample_fills_and_pads_to_two_pages(self):
        xml, warnings = self.fill(self.data)
        self.assertEqual(warnings, "")
        self.assertEqual(xml.count('<w:br w:type="page"/>'), 1)
        self.assertEqual(xml.count("Rm: "), 6)
        self.assertIn("TESTPATIENT, Alpha", xml)
        self.assertIn("<w:strike/>", xml)

    def test_no_pad(self):
        xml, _ = self.fill(self.data, pad=False)
        self.assertEqual(xml.count("Rm: "), 4)

    def test_text_is_escaped(self):
        xml, _ = self.fill({"patients": [{"name": "A <b> & \"c\""}]})
        self.assertIn("A &lt;b&gt; &amp;", xml)

    def test_overflow_warns(self):
        _, warnings = self.fill({"patients": [{"name": "X", "events": ["e"] * 15}]})
        self.assertIn("background column", warnings)

    def test_billing_and_sex(self):
        xml, _ = self.fill({"patients": [{"billing": "v3", "sex": "f"}]})
        self.assertEqual(xml.count(rs.CHECKED), 1)
        self.assertNotIn(rs.MALE, xml.split("Code: ")[0])


if __name__ == "__main__":
    unittest.main()
