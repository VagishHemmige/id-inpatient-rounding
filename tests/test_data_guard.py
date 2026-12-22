"""Tests for .github/scripts/check_no_patient_data.py. Standard library only.

Run from the repository root:  python3 -m unittest discover tests

Each test builds a throwaway git repository with fictional content and runs
the guard on it. Strings the guard must flag are split so this
file itself passes the guard.
"""

import json
import os
import re
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
GUARD = ROOT / ".github" / "scripts" / "check_no_patient_data.py"
GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
       "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]


def png(extra_chunks=()):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"\x00\x00\x00\x00"  # one row, filter byte + one RGB pixel
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    out += chunk(b"pHYs", struct.pack(">IIB", 3780, 3780, 1))
    for kind, data in extra_chunks:
        out += chunk(kind, data)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def jpeg(segments=()):
    out = b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    for marker, body in segments:
        out += bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body
    return out + b"\xff\xda\x00\x02" + b"\x00" * 4 + b"\xff\xd9"


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self.tmp.name)
        self.git("init", "-q")
        self.write("README.md", "Fictional test repository.\n")
        self.commit("initial")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(GIT + list(args), cwd=self.repo, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode()

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")

    def commit(self, message="change"):
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def run_guard(self, *args):
        env = dict(os.environ, PYTHONWARNINGS="error")
        result = subprocess.run([sys.executable, str(GUARD)] + list(args), cwd=self.repo, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.returncode, result.stdout.decode() + result.stderr.decode()

    def assertFlags(self, name, content, expected, *args):
        self.write(name, content)
        self.commit()
        code, out = self.run_guard(*args)
        self.assertEqual(code, 1, "guard should fail on %s:\n%s" % (name, out))
        self.assertIn(expected, out)
        return out

    def assertClean(self, name=None, content=None):
        if name:
            self.write(name, content)
            self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)

    # ---- names ----

    def test_json_patient_name_must_be_placeholder(self):
        data = {"patients": [{"room": "1", "name": "GARCIA" + ", Maria", "age": 61}]}
        self.assertFlags("cases/list.json", json.dumps(data), "placeholder surname")

    def test_placeholder_names_pass(self):
        data = {"attending": "Dr. Example", "patients": [
            {"room": "1", "name": "TESTPATIENT, Alpha"}, {"room": "2", "name": "TESTPATIENT-EXAMPLE, Alex 2"},
            {"room": "3", "name": "SAMPLE, Bravo"}, {"room": "4", "name": "DEMO, Charlie"}]}
        self.assertClean("cases/list.json", json.dumps(data))

    def test_manifest_name_is_not_a_patient(self):
        self.assertClean("plugin.json", json.dumps({"name": "id-inpatient-rounding", "author": {"name": "Some Author"}}))

    def test_real_clinician_name_flagged(self):
        self.assertFlags("cases/list.json", json.dumps({"attending": "Dr. " + "Okafor", "patients": []}),
                         "field isn't a placeholder")

    def test_surname_first_in_prose(self):
        self.assertFlags("notes.md", "Saw " + "JOHNSON" + ", Robert this morning.\n", "SURNAME, First")

    def test_labelled_patient_name(self):
        self.assertFlags("notes.txt", "Patient: " + "Robert " + "Johnson\n", "patient name after a label")

    def test_organisms_and_code_constants_are_not_names(self):
        self.assertClean("notes.md", "Wound cx: MRSA, Enterococcus faecalis, Bacteroides fragilis\n")
        self.assertClean("tool.py", "width = text_width(title, LABEL" + ", True)\nname: Install LibreOffice\n")

    def test_name_in_python_comment(self):
        self.assertFlags("tool.py", "x = 1  # bug seen with ZZQXSENTINEL" + ", Quinlan\n", "SURNAME, First")
        self.assertFlags("tool.py", "# Patient" + ": Zzqxfirst Zzqxlast\n", "patient name after a label")

    def test_name_inside_multiline_python_string(self):
        self.assertFlags("tool.py", 'DOC = """\nZZQXSENTINEL' + ', Quinlan\n"""\n', "SURNAME, First")

    def test_patient_name_key_checked_without_sibling_fields(self):
        self.assertFlags("x.json", json.dumps({"patient_name": "Zzqxfirst Zzqxlast"}), "placeholder surname")

    def test_name_inside_python_string(self):
        self.assertFlags("tool.py", 'x = {"name": "NGUYEN' + ', Linh"}\n', "SURNAME, First")

    # ---- identifiers ----

    def test_labelled_mrn(self):
        self.assertFlags("notes.md", "MRN" + ": 00" + "482913\n", "labelled record number")

    def test_bare_mrn_like_number(self):
        self.assertFlags("notes.md", "pt 48" + "291375 in 4B\n", "MRN-like")

    def test_ssn_and_phone(self):
        self.assertFlags("notes.md", "call 555-" + "201-" + "3344\n", "phone number")
        self.assertFlags("notes.md", "id 123-" + "45-" + "6789\n", "social security number")

    def test_identifier_fields_in_json(self):
        self.assertFlags("cases/x.json", json.dumps({"patients": [{"name": "TESTPATIENT, A", "mr" + "n": "1"}]}),
                         "identifiers never belong here")

    def test_clinical_numbers_and_urls_pass(self):
        self.assertClean("notes.md", "WBC 14.2, plt 312, Cr 1.2, vanc trough 15.3, CrCl 92\n"
                         "See https://support.example.com/articles/13837440-use-plugins and abcdef0123456789abcdef\n"
                         "Contact 183315128+someone@users.noreply.github.com\n")

    # ---- dates of birth and ages ----

    def test_dob_label(self):
        self.assertFlags("notes.md", "D" + "OB 03/14/" + "2019\n", "date of birth")

    def test_old_full_date(self):
        self.assertFlags("notes.md", "seen 1952" + "-03-14\n", "more than ten years old")
        self.assertFlags("notes.md", "seen 03/14/" + "52\n", "more than ten years old")

    def test_recent_and_partial_dates_pass(self):
        self.assertClean("notes.md", "Cefazolin start 12/23, clear cx 12/26; date 2026-12-21; anaphylaxis 2015\n")

    def test_age_over_89(self):
        self.assertFlags("notes.md", "9" + "2F w/ MSSA bacteremia\n", "age over 89")
        self.assertFlags("cases/x.json", json.dumps({"patients": [{"name": "TESTPATIENT, A", "age": 90 + 3}]}),
                         "ages over 89")

    def test_ordinary_ages_pass(self):
        self.assertClean("notes.md", "58M IVDU w/ MSSA bacteremia; 89F w/ UTI\n")

    # ---- files and images ----

    def test_forbidden_formats_and_patient_list_names(self):
        self.assertFlags("out/sheet.docx", b"PK\x03\x04", "clinical document or export format")
        self.assertFlags("patients_today.json", "{}", "patient list")

    def test_large_file(self):
        self.assertFlags("big.txt", "x" * (5 * 1024 * 1024 + 1), "over 5 MB")

    def test_clean_png_passes(self):
        self.assertClean("site/images/sheet.png", png())

    def test_png_text_chunk_flagged(self):
        out = self.assertFlags("site/images/sheet.png", png([(b"tEXt", b"Author\x00Someone")]), "image carries metadata")
        self.assertIn("tEXt", out)

    def test_png_exif_and_time_flagged(self):
        self.assertFlags("a.png", png([(b"eXIf", b"MM\x00*"), (b"tIME", b"\x07\xea\x0c\x15\x08\x00\x00")]), "eXIf")

    def test_jpeg_exif_flagged_and_clean_jpeg_passes(self):
        self.assertClean("photo.jpg", jpeg())
        self.assertFlags("photo.jpg", jpeg([(0xE1, b"Exif\x00\x00MM\x00*")]), "JPEG EXIF")
        self.assertFlags("photo.jpg", jpeg([(0xFE, b"scanned on ward 4")]), "JPEG comment")

    def test_gif_comment_and_svg_metadata(self):
        self.assertFlags("a.gif", b"GIF89a" + b"\x01\x00\x01\x00\x00\x00\x00" + b"\x21\xfe\x03abc\x00;", "GIF comment")
        self.assertFlags("a.svg", '<svg><metadata>x</metadata></svg>', "SVG metadata")

    # ---- history and pull request text ----

    def test_data_deleted_later_still_fails_with_range(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.write("notes.md", "MRN" + " 77" + "120034\n")
        self.commit("add")
        self.write("notes.md", "nothing here\n")
        self.commit("remove")
        code, _ = self.run_guard()
        self.assertEqual(code, 0)
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("as of commit", out)

    def test_commit_message_checked_with_range(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.commit("Fix sheet for PATEL" + ", Anika")
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("message", out)

    def test_pull_request_text_with_also(self):
        body = self.repo.parent / ("pr-%s.txt" % self.repo.name)
        body.write_text("Reproduces the bug seen with D" + "OB 1/2/" + "1948\n", encoding="utf-8")
        try:
            code, out = self.run_guard("--also", str(body))
        finally:
            body.unlink()
        self.assertEqual(code, 1, out)

    def test_pull_request_text_from_github_event(self):
        event = self.repo.parent / ("event-%s.json" % self.repo.name)
        event.write_text(json.dumps({"pull_request": {"title": "Fix", "body": "MRN" + " 00" + "481297"}}))
        try:
            code, out = self.run_guard("--github-event", str(event))
        finally:
            event.unlink()
        self.assertEqual(code, 1, out)
        self.assertIn("pull request body:1", out)

    # ---- the log never repeats what it found ----

    def test_matched_text_never_printed(self):
        sentinel_name = "ZZQX" + "SENTINEL"
        sentinel_mrn = "48" + "291375"
        base = self.git("rev-parse", "HEAD").strip()
        self.write("notes.md", "%s, Quinlan seen; MRN %s\n" % (sentinel_name, sentinel_mrn))
        self.write("cases/x.json", json.dumps({"attending": "Dr. " + sentinel_name.title(),
                                               "patients": [{"room": "1", "name": sentinel_name + ", Quinlan", "age": 97}]}))
        self.write("%s_%s.md" % (sentinel_name, sentinel_mrn), "x\n")
        self.commit("Seen with " + sentinel_name + ", Quinlan")
        self.git("rm", "-q", "%s_%s.md" % (sentinel_name, sentinel_mrn))
        self.commit()
        event = self.repo.parent / ("event-%s.json" % self.repo.name)
        event.write_text(json.dumps({"pull_request": {"title": sentinel_name + ", Quinlan", "body": "MRN " + sentinel_mrn}}))
        try:
            code, out = self.run_guard("--range", base + "..HEAD", "--github-event", str(event))
        finally:
            event.unlink()
        self.assertEqual(code, 1, out)
        for leaked in (sentinel_name, sentinel_name.title(), sentinel_mrn, "Quinlan"):
            self.assertNotIn(leaked, out)
        self.assertIn("path withheld", out)
        # Commit references are random hex and can contain any two digits.
        self.assertNotIn("97", re.sub(r"commit [0-9a-f]{10}", "commit", out))

    def test_hyphenated_identifier_in_file_name_withheld(self):
        sentinel = "00" + "482913"
        name = "notes-%s.pdf" % sentinel
        base = self.git("rev-parse", "HEAD").strip()
        self.write(name, "MRN %s\n" % sentinel)
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertNotIn(sentinel, out)
        self.git("rm", "-q", name)
        self.commit()
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertNotIn(sentinel, out)

    # ---- merges and renames ----

    def test_merge_commit_message_checked(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "side")
        self.write("side.md", "side\n")
        self.commit("side work")
        self.git("checkout", "-q", "main")
        self.write("main.md", "main\n")
        self.commit("main work")
        self.git("merge", "-q", "--no-ff", "-m", "Merge after seeing PATEL" + ", Anika", "side")
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("message", out)

    def test_file_added_in_merge_resolution_then_removed(self):
        base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "side")
        self.write("side.md", "side\n")
        self.commit("side work")
        self.git("checkout", "-q", "main")
        self.write("main.md", "main\n")
        self.commit("main work")
        self.git("merge", "-q", "--no-ff", "--no-commit", "side")
        self.write("resolution.md", "MRN" + " 00" + "481297\n")
        self.commit("Merge side")
        self.git("rm", "-q", "resolution.md")
        self.commit("tidy")
        self.assertEqual(self.run_guard()[0], 0)
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("resolution.md (as of commit", out)

    def test_hyphenated_ssn_and_date_file_names_withheld(self):
        for stem in ("000-" + "00-0000", "DOB_1900" + "-01-01", "DOB-1900" + "-01-01", "visit 1900" + ".01.01"):
            for suffix in (".txt", ".pdf"):
                with self.subTest(name=stem + suffix):
                    name = stem + suffix
                    base = self.git("rev-parse", "HEAD").strip()
                    self.write(name, "harmless\n")
                    self.commit()
                    code, out = self.run_guard()
                    self.assertEqual(code, 1, out)
                    self.assertNotIn(stem, out)
                    self.git("rm", "-q", name)
                    self.commit()
                    code, out = self.run_guard("--range", base + "..HEAD")
                    self.assertEqual(code, 1, out)
                    self.assertNotIn(stem, out)

    def test_forbidden_file_named_after_patient_withheld(self):
        sentinel = "Zzqxfirst" + "_Zzqxlast"
        for name in (sentinel + "_consult.docx", sentinel + ".patients.json"):
            with self.subTest(name=name):
                base = self.git("rev-parse", "HEAD").strip()
                self.write(name, "{}")
                self.commit()
                code, out = self.run_guard()
                self.assertEqual(code, 1, out)
                self.assertNotIn("Zzqx", out)
                self.git("rm", "-q", name)
                self.commit()
                code, out = self.run_guard("--range", base + "..HEAD")
                self.assertEqual(code, 1, out)
                self.assertNotIn("Zzqx", out)

    @unittest.skipIf(os.name == "nt", "symlinks")
    def test_symlink_replaced_by_file_then_deleted(self):
        base = self.git("rev-parse", "HEAD").strip()
        os.symlink("README.md", str(self.repo / "link.md"))
        self.commit("add link")
        (self.repo / "link.md").unlink()
        self.write("link.md", "MRN" + " 00" + "481297\n")
        self.commit("replace link with file")
        self.git("rm", "-q", "link.md")
        self.commit("remove")
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("link.md (as of commit", out)

    def test_renamed_blob_gets_the_new_names_rules(self):
        base = self.git("rev-parse", "HEAD").strip()
        record = json.dumps({"patients": [{"name": "TESTPATIENT, A", "mr" + "n": "TEST-1"}]})
        self.write("case.json", record)
        self.commit("add")
        self.git("mv", "case.json", "case.txt")
        self.commit("rename")
        self.assertEqual(self.run_guard()[0], 0)
        code, out = self.run_guard("--range", base + "..HEAD")
        self.assertEqual(code, 1, out)
        self.assertIn("case.json (as of commit", out)



class RepositoryIsClean(unittest.TestCase):
    def test_this_repository_passes(self):
        result = subprocess.run([sys.executable, str(GUARD)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode, 0, result.stdout.decode())


if __name__ == "__main__":
    unittest.main()
