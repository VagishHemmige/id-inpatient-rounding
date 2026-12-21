"""Fail if the repository holds anything that looks like real patient data.

Run from the repository root:
    python3 .github/scripts/check_no_patient_data.py
    python3 .github/scripts/check_no_patient_data.py --range BASE..HEAD
    python3 .github/scripts/check_no_patient_data.py --also notes.txt
    python3 .github/scripts/check_no_patient_data.py --github-event "$GITHUB_EVENT_PATH"

What it reads:
  - every file tracked by git at HEAD;
  - with --range, every file version added or changed by a commit in the
    range, merge commits included, plus the commit messages, so data that a
    later commit deletes still fails (it would stay in the history after a
    merge);
  - with --github-event, the pull request's title and body from the event
    payload, read inside this process so they never pass through the
    workflow's environment (the runner prints step environments in its log);
  - with --also, extra text files.

Findings name the rule and the place it fired, never the matched text, so a
suspected identifier isn't copied into CI logs or annotations, which outlive
a rewritten branch or an edited pull request. A path that itself looks like
an identifier is withheld too.

What it flags:
  1. File types that hold clinical documents or exports (.docx, .pdf, .xlsx,
     .hl7, .dcm and others), files named like the patient lists .gitignore
     keeps out (patients*.json, rounds*.json), and any file over 5 MB.
  2. Patient names that aren't obviously fictional: a "name" (or similar)
     field in JSON whose surname isn't a placeholder such as TESTPATIENT,
     and "SURNAME, First" or "Patient: First Last" in any text.
  3. Identifiers: labelled MRN, FIN, CSN, account and encounter numbers,
     social security numbers, phone numbers and bare 7-10 digit numbers.
  4. Dates of birth: a DOB label followed by a date, a JSON field such as
     "dob", or a full date more than ten years old.
  5. Ages over 89, which HIPAA Safe Harbor counts as an identifier.
  6. Images that still carry metadata: PNG text, time and EXIF chunks; JPEG
     EXIF, XMP, IPTC and comments; GIF comments; WebP EXIF and XMP; SVG
     metadata and editor paths. Strip them before committing an image.

This is a heuristic net, not a de-identification tool: it can miss real data
and it can flag fictional data. Fix a false positive by making the example
more obviously fictional (see ALLOWED_SURNAMES), not by weakening the check.

Standard library only; Python 3.8+.
"""

import argparse
import datetime
import io
import json
import re
import struct
import subprocess
import sys
import tokenize

MAX_BYTES = 5 * 1024 * 1024

# Surnames (or surname prefixes, so TESTPATIENT-EXAMPLE passes) that mark a
# name as fictional. Patient names in examples and tests must start with one.
ALLOWED_SURNAMES = ("TESTPATIENT", "TEST", "SAMPLE", "DEMO", "PLACEHOLDER",
                    "EXAMPLE", "FICTIONAL", "LAST", "FIRST", "SURNAME", "NAME")
# Words that mark a clinician name as fictional, e.g. "Dr. Example".
ALLOWED_CLINICIAN_WORDS = ("example", "test", "sample", "demo", "placeholder", "fictional")

FORBIDDEN_SUFFIXES = (
    ".docx", ".doc", ".dotx", ".odt", ".rtf", ".pdf",
    ".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".ppt",
    ".hl7", ".ccd", ".ccda", ".dcm", ".dicom",
    ".tif", ".tiff", ".heic", ".heif", ".bmp",
    ".msg", ".eml", ".zip", ".7z",
    ".sqlite", ".sqlite3", ".db",
)
FORBIDDEN_NAME = re.compile(r"(^|/)(patients[^/]*\.json|[^/]*\.patients\.json|rounds[^/]*\.json)$", re.I)

# JSON keys whose values are a patient's name, and keys that must never hold a value.
PATIENT_NAME_KEYS = {"name", "patient", "patient_name", "pt_name", "full_name", "first_name", "last_name"}
# Keys that name a patient wherever they appear.
PATIENT_ONLY_KEYS = {"patient", "patient_name", "pt_name"}
# A JSON object is read as a patient record when it sits in a list under one of
# these keys or has one of these fields, so a manifest's "name" isn't a patient.
PATIENT_LIST_KEYS = {"patients", "patient_list", "census", "list"}
PATIENT_FIELD_HINTS = {"room", "bed", "age", "sex", "one_liner", "mrn", "dob", "allergies", "code",
                       "events", "antimicrobials", "micro", "vitals", "labs"}
CLINICIAN_KEYS = {"attending", "fellow", "resident", "provider", "physician", "consultant", "pcp"}
IDENTIFIER_KEYS = {"mrn", "dob", "date_of_birth", "birth_date", "birthdate", "ssn", "fin", "csn",
                   "account", "account_number", "encounter", "encounter_id", "phone", "address", "email"}

# Clinical abbreviations that can look like "SURNAME, First" ("MRSA, Enterococcus faecalis").
NOT_SURNAMES = {
    "MRSA", "MSSA", "VRE", "VSE", "CONS", "GNR", "GNRS", "GPC", "GPCS", "GPR", "ESBL", "CRE", "CRAB",
    "HIV", "HCV", "HBV", "CMV", "EBV", "HSV", "VZV", "TB", "MAC", "PJP", "PCP", "COVID", "RSV",
    "BCX", "UCX", "CX", "UA", "CBC", "BMP", "CMP", "LFTS", "CRP", "ESR", "ANC", "WBC", "INR",
    "TTE", "TEE", "CT", "MRI", "CXR", "PET", "EKG", "ECG", "PICC", "IR", "OR", "ED", "ICU", "MICU",
    "SICU", "ID", "IV", "PO", "IM", "NOTE", "TODO", "FIXME", "WARNING", "ERROR", "OK", "NB", "DNR",
    "DNI", "AMA", "SNF", "LTAC", "HD", "PD", "CKD", "ESRD", "AKI", "DM", "HTN", "CHF", "COPD",
    "FONT", "LABEL", "HINT",  # layout constants in rounding_sheet.py and its history
}

MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE = (r"(?:\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2})"
        r"|\d{4}[/.-]\d{1,2}[/.-]\d{1,2}"
        r"|" + MONTHS + r"\s+\d{1,2},?\s+\d{4}"
        r"|\d{1,2}\s+" + MONTHS + r"\s+\d{4})")

URL = re.compile(r"(?:https?|ftp)://\S+|(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+")
HEX = re.compile(r"\b[0-9a-f]{12,}\b", re.I)

TEXT_RULES = [
    ("identifier", "labelled record number (MRN, FIN, CSN, account or encounter)", re.compile(
        r"\b(?:MRN|MR\s?#|med(?:ical)?\s+rec(?:ord)?(?:\s+(?:number|no\.?|#))?|FIN|CSN|acct|account(?:\s+(?:number|no\.?|#))?"
        r"|enc(?:ounter)?(?:\s+(?:number|no\.?|#|id))?|patient\s+id|pt\s+id)\s*[:#=]?\s*[A-Z]{0,3}-?\d{4,}", re.I)),
    ("identifier", "social security number", re.compile(
        r"\b(?:SSN|social\s+security(?:\s+(?:number|no\.?|#))?)\s*[:#=]?\s*\d{3}-?\d{2}-?\d{4}\b|\b\d{3}-\d{2}-\d{4}\b", re.I)),
    ("identifier", "phone number", re.compile(r"(?<![\d-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\d-])")),
    ("identifier", "bare 7-10 digit number (MRN-like)", re.compile(r"(?<![\w.,/-])\d{7,10}(?![\w/-]|\.\d)")),
    ("date of birth", "date of birth", re.compile(
        r"\b(?:DOB|D\.O\.B\.?|date\s+of\s+birth|birth\s?date|born(?:\s+on)?)\s*[:=-]?\s*" + DATE, re.I)),
    ("age", "age over 89 (a HIPAA identifier)", re.compile(
        r"\b(?:9\d|1[0-2]\d)\s?(?:yo|y/o|y\.o\.|-?\s?years?[-\s]old|-?\s?yr?s?[-\s]old|[MF](?=\b|\s|w/|with))\b", re.I)),
    ("name", "patient name after a label", re.compile(
        r"\b(?i:patient|pt\.?|patient\s+name|pt\s+name)\s*[:=]\s*[\"']?"
        r"((?:[A-Z][A-Za-z'-]+,\s*[A-Z][a-z]+)|(?:[A-Z][a-z]+\s+[A-Z][A-Za-z'-]+))")),
    ("name", "name written as SURNAME, First", re.compile(r"\b([A-Z][A-Z'-]{2,}),\s([A-Z][a-z]{2,})\b")),
]
FULL_DATE = re.compile(r"(?<![\d/.-])(" + DATE + r")(?![\d/-])", re.I)
CLINICIAN_TEXT = re.compile(r"\bDr\.?\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)")


def git(*args, text=True):
    out = subprocess.run(("git",) + args, check=True, stdout=subprocess.PIPE)
    return out.stdout.decode("utf-8", "replace") if text else out.stdout


def fictional_surname(name):
    surname = re.split(r"[,\s]", name.strip(), maxsplit=1)[0].upper()
    return any(surname.startswith(a) for a in ALLOWED_SURNAMES)


def fictional_clinician(name):
    low = name.lower()
    return any(w in low for w in ALLOWED_CLINICIAN_WORDS)


def old_full_date(text):
    """A full date in a year more than ten years ago, as in a date of birth."""
    this_year = datetime.date.today().year
    m = re.search(r"\d{4}", text)
    if m:
        year = int(m.group())
    else:  # two-digit year: read 52 as 1952 and 09 as 2009
        yy = int(re.findall(r"\d+", text)[-1])
        year = 2000 + yy if yy <= this_year % 100 + 1 else 1900 + yy
    return 1880 <= year <= this_year - 10


def python_prose(text):
    """Map line number to the comment and string text on that line of Python.

    Names are looked for only in comments and strings (multi-line ones
    included), so identifiers in code aren't read as SURNAME, First.
    Returns None if the file doesn't tokenize; then every line is read whole.
    """
    prose = {}
    kinds = {tokenize.STRING, tokenize.COMMENT}
    if hasattr(tokenize, "FSTRING_MIDDLE"):  # Python 3.12+ splits f-strings
        kinds.add(tokenize.FSTRING_MIDDLE)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in kinds:
                for offset, part in enumerate(tok.string.split("\n")):
                    row = tok.start[0] + offset
                    prose[row] = prose.get(row, "") + " | " + part
    except (tokenize.TokenError, SyntaxError):
        return None
    return prose


def check_text_line(line, name_text=None):
    """Return (kind, message) findings for one line of text.

    name_text, if given, is the only part of the line the name rules read
    (the comments and strings of a line of code).
    """
    found = []
    scrubbed = HEX.sub(" ", URL.sub(" ", line))
    names = scrubbed if name_text is None else HEX.sub(" ", URL.sub(" ", name_text))
    for kind, message, rx in TEXT_RULES:
        for m in rx.finditer(names if kind == "name" else scrubbed):
            if kind == "name":
                name = m.group(1)
                if fictional_surname(name):
                    continue
                if message.startswith("name written") and name.upper() in NOT_SURNAMES:
                    continue
            found.append((kind, message))
    for m in FULL_DATE.finditer(scrubbed):
        if old_full_date(m.group(1)):
            found.append(("date of birth", "full date more than ten years old (DOB-like)"))
    for m in CLINICIAN_TEXT.finditer(scrubbed):
        if not fictional_clinician(m.group(1)):
            found.append(("name", "clinician name that isn't a placeholder such as Dr. Example"))
    return found


def check_json(data):
    """Return (kind, message) findings for structured fields in parsed JSON."""
    found = []

    def walk(obj, parent_key=""):
        if isinstance(obj, dict):
            is_patient = parent_key in PATIENT_LIST_KEYS or bool(PATIENT_FIELD_HINTS & {str(k).lower() for k in obj})
            for k, v in obj.items():
                key = str(k).lower()
                if key in IDENTIFIER_KEYS and v not in (None, "", [], {}):
                    found.append(("identifier", "the %r field holds a value; identifiers never belong here" % key))
                if isinstance(v, str):
                    named = key in PATIENT_ONLY_KEYS or (is_patient and key in PATIENT_NAME_KEYS)
                    if named and v.strip() and not fictional_surname(v):
                        found.append(("name", "the patient %r field doesn't start with a placeholder surname (%s)"
                                      % (key, ", ".join(ALLOWED_SURNAMES))))
                    if key in CLINICIAN_KEYS and v.strip() and not fictional_clinician(v):
                        found.append(("name", "the %r field isn't a placeholder such as Dr. Example" % key))
                if key == "age":
                    try:
                        if int(str(v).strip().rstrip("yY")) > 89:
                            found.append(("age", "the %r field is over 89; ages over 89 are identifiers" % key))
                    except ValueError:
                        pass
                walk(v, key)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, parent_key)

    walk(data)
    return found


# ---- images --------------------------------------------------------------

PNG_OK = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB",
          b"iCCP", b"sBIT", b"bKGD", b"pHYs", b"hIST", b"sPLT", b"acTL", b"fcTL", b"fdAT"}


def check_png(data):
    found, i = [], 8
    while i + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[i:i + 8])
        if ctype not in PNG_OK:
            found.append(ctype.decode("latin-1"))
        i += 12 + length
    return ["PNG %s chunk" % c for c in sorted(set(found))]


def check_jpeg(data):
    found, i = set(), 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker in (0xD9, 0xDA):  # end of image, start of scan: no more metadata segments
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        body = data[i + 4:i + 2 + length]
        if marker == 0xE1:
            found.add("JPEG XMP" if body.startswith(b"http") else "JPEG EXIF")
        elif marker == 0xED:
            found.add("JPEG IPTC/Photoshop")
        elif marker == 0xFE:
            found.add("JPEG comment")
        elif 0xE3 <= marker <= 0xEF and marker != 0xEE:
            found.add("JPEG APP%d" % (marker - 0xE0))
        i += 2 + length
    return sorted(found)


def check_gif(data):
    return ["GIF comment"] if b"\x21\xfe" in data else []


def check_webp(data):
    found, i = [], 12
    while i + 8 <= len(data):
        ctype, length = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        if ctype in (b"EXIF", b"XMP "):
            found.append("WebP %s chunk" % ctype.decode().strip())
        i += 8 + length + (length & 1)
    return found


def check_svg(text):
    hits = []
    for needle in ("<metadata", "sodipodi:docname", "inkscape:export-filename", "<!-- Created with"):
        if needle in text:
            hits.append("SVG %s" % needle.strip("<!- "))
    return hits


def check_image(path, data):
    low = path.lower()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return check_png(data)
    if data.startswith(b"\xff\xd8"):
        return check_jpeg(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return check_gif(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return check_webp(data)
    if low.endswith(".svg"):
        return check_svg(data.decode("utf-8", "replace"))
    return None


# ---- driver --------------------------------------------------------------

def check_blob(path, data):
    """Return a list of (kind, message, line number or None) for one file version."""
    found = []
    low = path.lower()
    if low.endswith(FORBIDDEN_SUFFIXES):
        found.append(("file type", "clinical document or export format; generated files are never committed", None))
    if FORBIDDEN_NAME.search(path):
        found.append(("file type", "named like a patient list that .gitignore keeps out", None))
    if len(data) > MAX_BYTES:
        found.append(("size", "over 5 MB (%.1f MB); check that it holds no data" % (len(data) / (1024 * 1024)), None))
    image = check_image(path, data)
    if image:
        found.append(("image metadata", "image carries metadata (%s); strip it before committing" % ", ".join(image), None))
    if image is not None and not low.endswith(".svg"):
        return found
    if b"\x00" in data[:8192] or len(data) > MAX_BYTES:
        return found
    text = data.decode("utf-8", "replace")
    prose = python_prose(text) if low.endswith(".py") else None
    for n, line in enumerate(text.splitlines(), 1):
        name_text = None if prose is None else prose.get(n, "")
        for kind, message in check_text_line(line, name_text):
            found.append((kind, message, n))
    if low.endswith(".json"):
        try:
            for kind, message in check_json(json.loads(text)):
                found.append((kind, message, None))
        except ValueError:
            pass
    return found


def tree_blobs(rev):
    out = git("ls-tree", "-r", "-z", rev)
    for entry in filter(None, out.split("\0")):
        meta, path = entry.split("\t", 1)
        _, kind, sha = meta.split()
        if kind == "blob":
            yield path, sha


def range_blobs(rng):
    """Every (commit, path, blob) a commit in the range adds or changes.

    Merge commits are compared with each parent (-m), so a file introduced
    while resolving a merge and deleted later is still read.
    """
    for commit in git("rev-list", rng).split():
        out = git("diff-tree", "-r", "-m", "-z", "--no-commit-id", "--root", "--diff-filter=AMRCT", commit)
        fields = out.split("\0")
        i = 0
        while i < len(fields) - 1:
            meta = fields[i].split()
            if not meta:
                i += 1
                continue
            mode, status, sha = meta[1], meta[4], meta[3]
            path = fields[i + 1]
            if status[0] in "RC":
                path = fields[i + 2]
                i += 1
            i += 2
            if mode == "160000":  # a submodule commit, not a file
                continue
            yield commit, path, sha


def safe_path(path):
    """The path to print, or a stand-in unless the path is plainly safe."""
    # Four or more digits anywhere could be part of a date or record number,
    # however they are separated, so such a path is never printed.
    if len(re.findall(r"\d", path)) >= 4 or path_findings(path):
        return "[path withheld: it may hold an identifier]"
    # A clinical document or patient list is often named after the patient,
    # in ways no rule can recognise, so its path is never printed.
    if path.lower().endswith(FORBIDDEN_SUFFIXES) or FORBIDDEN_NAME.search(path):
        return "[path withheld: clinical file type]"
    return path


def path_findings(path):
    """Findings for a file path, read two ways and deduplicated.

    Hyphens are kept in one pass, for patterns that need them (SSNs, ISO
    dates), and read as separators in the other, for numbers joined to words
    by a hyphen (notes-00482913).
    """
    found = []
    for text in (re.sub(r"[/_]", " ", path), re.sub(r"[/_-]", " ", path)):
        for finding in check_text_line(text):
            if finding not in found:
                found.append(finding)
    return found


def report(location, kind, message, line, file_for_annotation):
    """Print one finding as a GitHub annotation.

    Findings name the rule and where it fired, never the matched text: CI logs
    and annotations outlive a rewritten branch or an edited pull request.
    """
    where = "%s:%d" % (location, line) if line else location
    if file_for_annotation:
        params = "file=%s" % file_for_annotation + (",line=%d" % line if line else "")
        print("::error %s,title=data-guard (%s)::%s: %s" % (params, kind, where, message))
    else:
        print("::error title=data-guard (%s)::%s: %s" % (kind, where, message))


def github_event_text(path):
    """The pull request's title and body from the event payload, as lines."""
    with open(path, encoding="utf-8") as fh:
        event = json.load(fh)
    pr = event.get("pull_request") or {}
    return [("pull request title", pr.get("title") or ""), ("pull request body", pr.get("body") or "")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--range", help="also check every file version and message in this commit range, e.g. BASE..HEAD")
    parser.add_argument("--also", action="append", default=[], help="also check this untracked text file (repeatable)")
    parser.add_argument("--github-event", help="also check the pull request title and body in this GitHub event "
                        "payload (GITHUB_EVENT_PATH)")
    args = parser.parse_args(argv)

    failures = 0
    seen = set()  # (path, blob): the same blob under a new name gets the new name's rules
    head = {}

    def check_file(path, sha, location, annotate):
        nonlocal failures
        shown = safe_path(path)
        for kind, message in path_findings(path):
            report(location.replace(path, shown), kind, "file path: " + message, None, None)
            failures += 1
        for kind, message, line in check_blob(path, git("cat-file", "blob", sha, text=False)):
            report(location.replace(path, shown), kind, message, line, shown if annotate and shown == path else None)
            failures += 1

    for path, sha in tree_blobs("HEAD"):
        head[path] = sha
        seen.add((path, sha))
        check_file(path, sha, path, True)

    if args.range:
        for commit, path, sha in range_blobs(args.range):
            if (path, sha) in seen:
                continue
            seen.add((path, sha))
            check_file(path, sha, "%s (as of commit %s)" % (path, commit[:10]), False)
        for commit in git("rev-list", args.range).split():
            msg = git("log", "-1", "--format=%B", commit)
            for n, text in enumerate(msg.splitlines(), 1):
                for kind, message in check_text_line(text):
                    report("commit %s message" % commit[:10], kind, message, n, None)
                    failures += 1

    for extra in args.also:
        with open(extra, encoding="utf-8", errors="replace") as fh:
            for n, text in enumerate(fh.read().splitlines(), 1):
                for kind, message in check_text_line(text):
                    report(extra, kind, message, n, None)
                    failures += 1

    if args.github_event:
        for label, value in github_event_text(args.github_event):
            for n, text in enumerate(value.splitlines(), 1):
                for kind, message in check_text_line(text):
                    report(label, kind, message, n, None)
                    failures += 1

    if failures:
        print("\n%d possible patient identifier(s) found. Real patient data must never enter this repository." % failures)
        print("If a finding is fictional, make it obviously so (surnames such as TESTPATIENT, dates in the"
              " current year, ages under 90) rather than weakening this check.")
        if args.range:
            print("Data in an earlier commit stays in the history: rewrite the branch to remove it, don't just delete it.")
        return 1
    print("No patient data found in %d tracked file(s)%s." % (len(head), " or in %s" % args.range if args.range else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
