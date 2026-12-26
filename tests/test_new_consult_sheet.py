"""Tests for the blank new-consult sheet. Standard library only.

Run from the repository root:  python3 -m unittest discover tests

The layout fingerprint is a hash of the blank sheet's body. If you change the
layout on purpose, render the blank sheet, look at both pages, and then
replace LAYOUT_SHA256 with the hash this test prints.
"""

import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugin" / "skills" / "new-consult" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import new_consult_sheet as nc  # noqa: E402

LAYOUT_SHA256 = "6c6913be64381857930d6511205b126f361967dbe2bdc753a872450f23eedd93"


def body(xml):
    return xml[xml.index("<w:body>"):xml.index("<w:sectPr")]


class Layout(unittest.TestCase):
    def test_blank_layout_unchanged(self):
        digest = hashlib.sha256(body(nc.document_xml()).encode()).hexdigest()
        self.assertEqual(digest, LAYOUT_SHA256, f"blank layout changed; new fingerprint is {digest}")

    def test_writes_valid_package(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "blank.docx"
            nc.write_docx(out)
            with zipfile.ZipFile(out) as z:
                self.assertIn("word/document.xml", z.namelist())
                core = z.read("docProps/core.xml").decode()
                self.assertNotIn("creator", core)  # no author metadata
                self.assertIn("NEW CONSULT", z.read("word/header1.xml").decode())

    def test_one_explicit_page_break(self):
        xml = nc.document_xml()
        self.assertEqual(xml.count('<w:br w:type="page"/>'), 1)
        front, back = body(xml).split('<w:br w:type="page"/>')
        for name in ("Key facts to confirm", "Patient&apos;s own timeline", "Allergies", "Social history",
                     "ROS", "Exam", "Page 1 of 2"):
            self.assertIn(name.replace("&apos;", "'"), front.replace("&apos;", "'"), name)
        for name in ("Antimicrobials", "Micro", "Labs", "Assessment &amp; recommendations", "Page 2 of 2"):
            self.assertIn(name, back, name)

    def test_page_level_rows_have_exact_heights(self):
        # Every section box sits directly in the body with an exact height,
        # so no renderer can grow a page past its budget.
        xml = body(nc.document_xml())
        depth, heights = 0, []
        for m in re.finditer(r"<w:tbl>|</w:tbl>|<w:trHeight [^>]*/>", xml):
            tag = m.group(0)
            if tag == "<w:tbl>":
                depth += 1
            elif tag == "</w:tbl>":
                depth -= 1
            elif depth == 1:
                heights.append(tag)
        self.assertTrue(heights)
        self.assertTrue(all('w:hRule="exact"' in h for h in heights), heights)

    def test_sections_fit_the_page_budget(self):
        self.assertLess(nc.PAGE_BUDGET, nc.PRINTABLE)

    def test_runs_isolated_from_another_directory(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "blank.docx"
            subprocess.run([sys.executable, "-I", str(SCRIPTS / "new_consult_sheet.py"), "--out", str(out)],
                           check=True, capture_output=True, cwd=d, timeout=60)
            self.assertTrue(out.exists())


@unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
class Rendered(unittest.TestCase):
    """The page count from a real render, since overflow never shows in the XML."""

    def test_blank_sheet_is_two_pages(self):
        with tempfile.TemporaryDirectory() as d:
            docx = pathlib.Path(d) / "sheet.docx"
            nc.write_docx(docx)
            profile = (pathlib.Path(d) / "profile").as_uri()
            subprocess.run(["soffice", f"-env:UserInstallation={profile}", "--headless",
                            "--convert-to", "pdf", "--outdir", d, str(docx)],
                           check=True, capture_output=True, timeout=180)
            pdf = (pathlib.Path(d) / "sheet.pdf").read_bytes()
            self.assertEqual(len(re.findall(rb"/Type\s*/Page[^s]", pdf)), 2)


if __name__ == "__main__":
    unittest.main()
