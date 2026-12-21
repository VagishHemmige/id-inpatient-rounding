"""Tests for the rounding sheet generator. Standard library only.

Run from the repository root:  python3 -m unittest discover tests

The layout fingerprint is a hash of the blank template's body. If you change
the layout on purpose, render the new blank sheet, look at it, and then
replace LAYOUT_SHA256 with the hash this test prints.

These tests can't see the rendered page. Before merging a layout change,
render the blank sheet, the sample and tests/fixtures/realistic_patients.json
(for example with soffice --headless --convert-to pdf) and check that each
holds three blocks per page with nothing spilling.
"""

import hashlib
import io
import json
import re
import shutil
import subprocess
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
import sheet_common as sc  # noqa: E402

LAYOUT_SHA256 = "e414e606b6593930d69778e363c59c3e7e9359e80860a2472167b0eb63f102d6"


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


FIXTURES = ROOT / "tests" / "fixtures"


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

    def test_realistic_patients_fit_without_warnings(self):
        data = json.loads((FIXTURES / "realistic_patients.json").read_text(encoding="utf-8"))
        xml, warnings = self.fill(data)
        self.assertEqual(warnings, "")
        self.assertNotIn('<w:br w:type="page"/>', xml)

    def test_every_line_height_is_exact(self):
        xml, _ = self.fill(self.data)
        spacings = re.findall(r"<w:spacing [^>]*/>", xml)
        self.assertTrue(spacings)
        self.assertTrue(all('w:lineRule="exact"' in sp for sp in spacings))

    def test_one_table_per_patient_with_fixed_layout(self):
        xml, _ = self.fill(self.data)
        # 6 patient tables, each holding a Tmax box, a fishbone and a CBC.
        self.assertEqual(xml.count("<w:tbl>"), 6 * 4)
        self.assertEqual(xml.count('<w:tblLayout w:type="fixed"/>'), 6 * 4)
        self.assertNotIn("</w:tbl><w:tbl>", xml)

    def test_wrap_estimate(self):
        width = rs.column_text_width(rs.LW)
        self.assertEqual(rs.wrapped_lines("short", width), 1)
        # "word " is about 17 pt wide at 7 pt; the left column holds about 14 per line.
        self.assertEqual(rs.wrapped_lines("word " * 60, width), 5)

    def test_prior_antimicrobials_follow_current_without_a_gap(self):
        xml, _ = self.fill({"patients": [{"antimicrobials": {"current": ["DRUG-A"], "prior": ["DRUG-B"]}}]})
        between = xml.split("DRUG-A")[1].split("DRUG-B")[0]
        self.assertEqual(between.count("<w:p>"), 1)

    def test_micro_overflow_shrinks_recs_before_warning(self):
        _, warnings = self.fill({"patients": [{"micro": [f"MICRO-{i}" for i in range(8)]}]})
        self.assertEqual(warnings, "")
        _, warnings = self.fill({"patients": [{"micro": [f"MICRO-{i}" for i in range(30)]}]})
        self.assertIn("micro + imaging", warnings)

    def test_warnings_name_position_only(self):
        data = {"patients": [{"name": "TESTPATIENT, Same", "events": ["EVENT-TEXT"] * 20},
                             {"room": "ROOM-ONLY-9", "micro": ["MICRO-TEXT"] * 30},
                             {"name": "TESTPATIENT, Same"}, {"name": "TESTPATIENT, Same", "events": ["E"] * 20}]}
        _, warnings = self.fill(data)
        for leaked in ("TESTPATIENT", "ROOM-ONLY-9", "EVENT-TEXT", "MICRO-TEXT"):
            self.assertNotIn(leaked, warnings)
        self.assertIn("patient 1:", warnings)
        self.assertIn("patient 2:", warnings)
        self.assertIn("patient 4:", warnings)
        self.assertNotIn("patient 3:", warnings)

    def test_long_header_fields_warn(self):
        _, warnings = self.fill({"patients": [{"name": "TESTPATIENT-EXAMPLE-LONGNAME, Alexandra Maria 2"}]})
        self.assertIn("patient 1: name is too long", warnings)
        self.assertNotIn("TESTPATIENT", warnings)
        _, warnings = self.fill({"patients": [{"name": "TESTPATIENT-EXAMPLE, Alex 2", "code": "DNR, OK to intubate"}]})
        self.assertEqual(warnings, "")

    def test_long_right_hand_lab_warns(self):
        _, warnings = self.fill({"patients": [{"labs": {"crcl": "42 mL/min (1/2, adjusted wt)"}}]})
        self.assertIn("CrCl value is too long", warnings)
        _, warnings = self.fill({"patients": [{"labs": {"crcl": 42}}]})
        self.assertEqual(warnings, "")

    def test_crowded_labs_column_warns(self):
        labs = {"lfts": "AST 412 ALT 388 ALP 290 Tbili 2.8 Dbili 1.9 INR 1.4 albumin 2.6",
                "levels": "Vanc AUC 512 (1/3); tac 11.2 (1/3 AM); posa 1.4 (12/30)",
                "crcl": "42 mL/min (1/2, adjusted wt)"}
        _, warnings = self.fill({"patients": [{"labs": labs}]})
        self.assertIn("vitals and labs column is too long", warnings)
        _, warnings = self.fill({"patients": [{"labs": dict(labs, crcl=42)}]})
        self.assertNotIn("vitals and labs column", warnings)
        # Wrapped BMP cells make the fishbone taller; that has to count too.
        _, warnings = self.fill({"patients": [{"labs": dict(labs, crcl=42),
                                               "bmp": {"bun": "41 mg/dL (1/3)", "cr": "1.23 mg/dL (1/3)"}}]})
        self.assertIn("BMP or CBC value is too long", warnings)
        self.assertIn("vitals and labs column is too long", warnings)

    def test_lfts_and_levels_accept_lists_and_line_breaks(self):
        for levels in (["LEVEL-A 480", "LEVEL-B 8.4"], "LEVEL-A 480\nLEVEL-B 8.4"):
            xml, _ = self.fill({"patients": [{"labs": {"levels": levels}}]})
            self.assertIn("LEVEL-A 480; LEVEL-B 8.4", xml)
            self.assertNotIn("[", xml.split("Levels: ")[1][:400])

    def test_bounded_values_stay_distinct(self):
        xml, warnings = self.fill({"patients": [{"cbc": {"plt": "<5"}}, {"cbc": {"plt": 5}}]})
        self.assertEqual(warnings, "")
        self.assertIn("&lt;5</w:t>", xml)
        self.assertIn(">5</w:t>", xml)

    def test_text_is_escaped(self):
        xml, _ = self.fill({"patients": [{"name": "A <b> & \"c\""}]})
        self.assertIn("A &lt;b&gt; &amp;", xml)

    def test_overflow_warns(self):
        _, warnings = self.fill({"patients": [{"name": "X", "events": ["e"] * 15}]})
        self.assertIn("background column", warnings)

    def test_billing_and_sex(self):
        xml, _ = self.fill({"patients": [{"billing": "v3", "sex": "f"}]})
        self.assertEqual(xml.count(sc.CHECKED), 1)
        self.assertNotIn(rs.MALE, xml.split("Code: ")[0])
        for combined in ("V3+G", "V3, G", ["V3", "G"]):
            xml, warnings = self.fill({"patients": [{"billing": combined}]})
            self.assertEqual(warnings, "")
            checked = re.findall(sc.CHECKED + r"</w:t></w:r><w:r>.*?> (\w+)  <", xml)
            self.assertEqual(checked, ["V3", "G"], combined)
        # Negations, conflicts and unknown codes check nothing and warn.
        for bad in ("V3 no G", "V2+V3", "V3+X", "G+G", ["V3", "maybe G"]):
            xml, warnings = self.fill({"patients": [{"billing": bad}]})
            self.assertEqual(xml.count(sc.CHECKED), 0, bad)
            self.assertIn("billing", warnings, bad)



@unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
class Rendered(unittest.TestCase):
    """Page counts from a real render, since automatic page breaks never
    appear in the XML. Runs where LibreOffice is installed."""

    def pages(self, data):
        with tempfile.TemporaryDirectory() as d:
            docx = pathlib.Path(d) / "sheet.docx"
            rs.write_docx(docx, data)
            # A throwaway profile, so a busy or broken default profile can't
            # make soffice fail.
            profile = (pathlib.Path(d) / "profile").as_uri()
            subprocess.run(["soffice", f"-env:UserInstallation={profile}", "--headless",
                            "--convert-to", "pdf", "--outdir", d, str(docx)],
                           check=True, capture_output=True, timeout=180)
            pdf = (pathlib.Path(d) / "sheet.pdf").read_bytes()
            return len(re.findall(rb"/Type\s*/Page[^s]", pdf))

    def test_page_counts(self):
        self.assertEqual(self.pages(None), 1)
        realistic = json.loads((FIXTURES / "realistic_patients.json").read_text(encoding="utf-8"))
        self.assertEqual(self.pages(realistic), 1)
        sample = json.loads((SKILL / "examples" / "sample_patients.json").read_text(encoding="utf-8"))
        self.assertEqual(self.pages(sample), 2)
        names = {"patients": [{"name": "TEST, 1"}, {"name": "TESTPATIENT-EXAMPLE, Alex 2"}, {"name": "TEST, 3"}]}
        self.assertEqual(self.pages(names), 1)


if __name__ == "__main__":
    unittest.main()
