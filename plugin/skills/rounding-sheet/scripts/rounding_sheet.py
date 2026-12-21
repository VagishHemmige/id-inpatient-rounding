#!/usr/bin/env python3
"""Build or fill the ID daily rounding sheet (Letter portrait, 3 patients per page).

This script is the source of truth for the sheet's layout. It writes the Word
file directly with the Python standard library, so it runs anywhere Python 3.8+
runs: Claude, ChatGPT, Gemini CLI, or a laptop, with nothing to install.

    python3 rounding_sheet.py --out ID_rounding_sheet.docx                  # blank template
    python3 rounding_sheet.py --data patients.json --out rounds.docx        # filled sheet

The data format is in ../references/data-format.md. Never commit a filled
sheet or a data file that holds real patient data.

How space is kept under control: every line height is fixed ("exact"), so the
script knows how tall each column is. It estimates how text wraps from Arial's
character widths, fills each section, and takes any overflow out of the
handwriting space (24-hr events on the left, Recs on the right) down to a
minimum. Past that minimum it warns, because the block would grow.

Fonts, text measurement, Word XML helpers, the lab diagrams and the package
are in sheet_common.py, next to this file, so the new-consult sheet can share
them. Keep the two files together.
"""

import argparse
import json
import math
import pathlib
import re
import sys

# sheet_common.py sits beside this file. Put its folder on the path so the
# import also works where Python doesn't add it, such as python3 -I.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sheet_common import (  # noqa: E402  shared with the planned new-consult sheet
    FEMALE,
    MALE,
    TEXT,
    LABEL,
    TEXT_PITCH,
    LABEL_PITCH,
    CELL_MARGIN,
    NONE,
    THIN,
    OUT,
    text_width,
    wrapped_lines,
    column_text_width,
    run,
    label,
    bold,
    value,
    box,
    para,
    spacer,
    cell,
    row,
    table,
    spans,
    lines,
    s,
    Column,
    diagram_heights,
    fishbone,
    cbc,
    W_NS,
    R_NS,
    XML,
    write_package,
)

# ---------------------------------------------------------------------------
# Layout of this sheet. Units as in sheet_common: font sizes in half-points,
# lengths in twips (1/20 pt, 1/1440 inch).
# ---------------------------------------------------------------------------
# Page
PAGE_W, PAGE_H = 12240, 15840
MARGIN_TOP, MARGIN_BOTTOM, MARGIN_SIDE = 760, 432, 576
HEADER_AT, FOOTER_AT = 400, 288
BLOCK_GAP = 160  # between patient blocks

# One table per patient. Header and body share one grid so Word can't merge
# or misalign them. Grid boundaries are the union of both rows' cell edges.
# Header: Rm 900, Name 3500, Age 1300, Code 2100, Billing 3288.
# Body: left 4900, middle 2850, right 3338.
GRID = [900, 3500, 500, 800, 2050, 50, 3288]  # sums to 11088 (7.7")
HEADER_SPANS = [1, 1, 2, 2, 1]  # Rm, Name, Age, Code, Billing
BODY_SPANS = [3, 2, 2]  # left, middle, right
LW, MW, RW = sum(GRID[0:3]), sum(GRID[3:5]), sum(GRID[5:7])
HEADER_HEIGHT = 300
BODY_HEIGHT = 4300  # 3 x (300 + 4300) + 2 x 160 fits the 14648 printable height
INNER_HEIGHT = BODY_HEIGHT - CELL_MARGIN[0] - CELL_MARGIN[2]

# Lines per section. Blank lines are for handwriting; filled text uses them first.
ONE_LINER_LINES = 2
ALLERGY_LINES = 1
ANTIMICROBIAL_LINES = 7  # current, then prior (struck), then blank
DEVICE_LINES = 1
MICRO_LINES = 6
IMAGING_LINES = 3
# Handwriting space that absorbs overflow, and the least it may shrink to.
MIN_EVENTS_SPACE = 2 * TEXT_PITCH
MIN_RECS_SPACE = 4 * TEXT_PITCH


# ---------------------------------------------------------------------------
# Patient block
# ---------------------------------------------------------------------------
def left_column(p, warn):
    abx = p.get("antimicrobials") or {}
    current, prior = lines(abx.get("current")), lines(abx.get("prior"))

    top, bottom = Column(LW), Column(LW)
    top.label("One-liner:", "host / immune status, reason for consult", first=True)
    top.text(lines(p.get("one_liner")), ONE_LINER_LINES)
    top.label("Allergies:", "reaction")
    top.text(lines(p.get("allergies")), ALLERGY_LINES)
    top.label("24-hr events / symptoms:")
    top.text(lines(p.get("events")), 0)

    bottom.label("Antimicrobials:", "current: drug \u00b7 dose \u00b7 renal adj \u00b7 start \u00b7 day #   then prior, struck")
    bottom.text(current + prior, ANTIMICROBIAL_LINES, strike_from=len(current))
    bottom.label("Lines / devices:", "type \u00b7 site \u00b7 date in")
    bottom.text(lines(p.get("lines_devices")), DEVICE_LINES)

    space = INNER_HEIGHT - top.height - bottom.height
    if space < MIN_EVENTS_SPACE:
        over = math.ceil((MIN_EVENTS_SPACE - space) / TEXT_PITCH)
        warn(f"background column is about {over} line(s) too long; shorten it or this block will grow")
        space = MIN_EVENTS_SPACE
    return top.parts + [spacer(space)] + bottom.parts


PAIR_TAB = 1300
# Label 200, Tmax box 330, 6 paired rows 6 x 220, LFTs and Levels 2 x 220,
# fishbone and CBC 2 x 560 with 2 x 100 spacers, and a 60 spacer at the end.
MIDDLE_FIXED_HEIGHT = 200 + 330 + 6 * 220 + 2 * 220 + 2 * 560 + 2 * 100 + 60
RENDER_MARGIN = 200  # room for one more line of renderer difference


def pairs(*items):
    tab = run("\t", 13, font=None)
    runs = tab.join(bold(n + ": ", 13) + value(s(v)) for n, v in items)
    return para(runs, before=30, line=190, tabs=[PAIR_TAB])


def middle_column(p, warn):
    v, lab, c = p.get("vitals") or {}, p.get("labs") or {}, p.get("cbc") or {}
    width = column_text_width(MW)
    # A left value that reaches the tab stop pushes the right label out of line.
    pairs_left = [(("T", v.get("t")), ("HR", 0)), (("BP", v.get("bp")), ("RR", 0)),
                  (("CRP", lab.get("crp")), ("ESR", 0)), (("PCT", lab.get("pct")), ("Lact", 0)),
                  (("ANC", c.get("anc")), ("CrCl", 0))]
    extra_lines = 0  # wrapped lines beyond the one each row is given
    for (a, va), (b, _) in pairs_left:
        if text_width(a + ": ", 13, True) + text_width(s(va), TEXT) > PAIR_TAB - 60:
            warn(f"{a} value is too long for its slot and will push {b} out of line")
            extra_lines += 1  # the pushed label can wrap onto a second line
    for b, vb in (("HR", v.get("hr")), ("RR", v.get("rr")), ("ESR", lab.get("esr")),
                  ("Lact", lab.get("lactate")), ("CrCl", lab.get("crcl"))):
        if text_width(b + ": ", 13, True) + text_width(s(vb), TEXT) > width - PAIR_TAB:
            warn(f"{b} value is too long for its slot and will wrap")
            extra_lines += 1
    if text_width("O2: ", 13, True) + text_width(s(v.get("o2")), TEXT) > width:
        warn("O2 value is too long for its slot and will wrap")
        extra_lines += 1
    tmax = table([MW - 400], [row([cell([para(bold("Tmax: ", 17) + value(s(v.get("tmax")), 18, bold=True), line=220)],
                                         MW - 400, {k: OUT for k in ("top", "bottom", "left", "right")},
                                         shade="DDDDDD", valign="center")], 300)])
    free = []
    for name, val in (("LFTs", lab.get("lfts")), ("Levels", lab.get("levels"))):
        # Lists and line breaks are joined with "; " so each stays readable.
        text = "; ".join(lines(val))
        n = wrapped_lines(name + ": " + text, width)
        if n > 2:
            warn(f"{name} runs to {n} lines; it has room for 2")
        extra_lines += n - 1
        free.append(para(bold(name + ": ", 13) + value(text), before=30, line=190))
    # Fixed rows (label, Tmax box, 8 paired rows, LFTs, Levels, both diagrams)
    # plus wrapped lines, against the block's height less a margin for
    # differences between renderers.
    height = MIDDLE_FIXED_HEIGHT + extra_lines * 190 + diagram_heights(p, warn)
    if height > INNER_HEIGHT - RENDER_MARGIN:
        warn("vitals and labs column is too long; shorten LFTs, Levels or a wrapped value")
    return [
        para(label("Vitals / Labs"), line=LABEL_PITCH),
        tmax,
        pairs(("T", v.get("t")), ("HR", v.get("hr"))),
        pairs(("BP", v.get("bp")), ("RR", v.get("rr"))),
        pairs(("O2", v.get("o2"))),
        spacer(100), fishbone(p.get("bmp") or {}), spacer(100), cbc(c),
        pairs(("CRP", lab.get("crp")), ("ESR", lab.get("esr"))),
        pairs(("PCT", lab.get("pct")), ("Lact", lab.get("lactate"))),
        pairs(("ANC", c.get("anc")), ("CrCl", lab.get("crcl"))),
        *free,
        spacer(60),
    ]


def right_column(p, warn):
    col = Column(RW)
    col.label("Micro:", "date \u00b7 source \u00b7 organism \u00b7 suscept \u00b7 PENDING", first=True)
    micro_over = col.text(lines(p.get("micro")), MICRO_LINES)
    col.label("Imaging:")
    # Micro overflow takes imaging's blank lines first.
    col.text(lines(p.get("imaging")), max(0, IMAGING_LINES - micro_over))
    col.label("Recs:")
    col.add(para(box("Sign off", 11) + box("OPAT", 11) + box("Clinic f/u", 11), before=40, line=190), 230)
    space = INNER_HEIGHT - col.height
    if space < MIN_RECS_SPACE:
        over = math.ceil((MIN_RECS_SPACE - space) / TEXT_PITCH)
        warn(f"micro + imaging is about {over} line(s) too long; shorten it or this block will grow")
        space = MIN_RECS_SPACE
    return col.parts + [spacer(space)]


BILLING_CODES = {"V2", "V3", "G"}


def billing_codes(v, warn):
    """Billing codes to check, from a list or a string such as "V3", "V3+G" or "V3, G".

    Anything else, such as "V3 no G" or "V2+V3", checks nothing and warns, so
    a negation or a typo never turns into a checked box.
    """
    if v is None or v == "" or v == []:
        return set()
    items = v if isinstance(v, (list, tuple)) else re.split(r"\s*[+,/]\s*", s(v).strip())
    codes = [str(x).strip().upper() for x in items]
    if (not codes or any(c not in BILLING_CODES for c in codes)
            or len(set(codes)) != len(codes) or {"V2", "V3"} <= set(codes)):
        warn("billing isn't one of V2, V3, G or V2/V3 plus G; no box is checked")
        return set()
    return set(codes)


def patient(p, warn):
    hw = spans(GRID, HEADER_SPANS)
    bw = spans(GRID, BODY_SPANS)
    head = {"top": OUT, "bottom": THIN, "left": OUT, "right": OUT}

    def top(i, runs):
        return cell([para(runs, line=LABEL_PITCH)], hw[i], head, valign="center", span=HEADER_SPANS[i])

    sex = s(p.get("sex")).strip().upper()[:1]
    sex_mark = FEMALE if sex == "F" else MALE if sex == "M" else f"{FEMALE} {MALE}"
    billing = billing_codes(p.get("billing"), warn)
    code = s(p.get("code"))
    # A header cell that wraps makes the row taller and can push block 3 off the page.
    for i, (field, lab, text, size, is_bold) in enumerate([
            ("room", "Rm: ", s(p.get("room")), 15, False), ("name", "Name: ", s(p.get("name")), 17, True),
            ("age", "Age: ", s(p.get("age")) + "   " + "MM", 15, False), ("code status", "Code: ", code, 13, False)]):
        width = text_width(lab, LABEL, True) + text_width(text, size, is_bold)
        if width > column_text_width(hw[i]):
            warn(f"{field} is too long for the header and will wrap")
    header = row([
        top(0, bold("Rm: ") + value(s(p.get("room")), 15)),
        top(1, bold("Name: ") + value(s(p.get("name")), 17, bold=True)),
        top(2, bold("Age: ") + value(s(p.get("age")), 15) + run("   " + sex_mark, 15)),
        top(3, bold("Code: ") + value(code, 13)),
        top(4, bold("Billing:  ") + box("V2", 14, "V2" in billing) + box("V3", 14, "V3" in billing)
            + box("G", 14, "G" in billing)),
    ], HEADER_HEIGHT)
    side = {"top": NONE, "bottom": OUT, "left": OUT, "right": OUT}
    body = row([
        cell(left_column(p, warn), bw[0], side, span=BODY_SPANS[0]),
        cell(middle_column(p, warn), bw[1], side, span=BODY_SPANS[1]),
        cell(right_column(p, warn), bw[2], side, span=BODY_SPANS[2]),
    ], BODY_HEIGHT)
    return table(GRID, [header, body])



def document_xml(data, pad=True, warn_out=sys.stderr):
    patients = list((data or {}).get("patients") or []) or [{}, {}, {}]
    if pad:
        while len(patients) % 3:
            patients.append({})
    body = []
    for i in range(0, len(patients), 3):
        for j, p in enumerate(patients[i:i + 3]):
            # Warnings name the patient only by position: no names, rooms or
            # clinical text end up in logs.
            def warn(msg, n=i + j + 1):
                print(f"warning: patient {n}: {msg}", file=warn_out)

            if j:
                body.append(para(line=BLOCK_GAP, keep_next=False))
            body.append(patient(p, warn))
        last = i + 3 >= len(patients)
        brk = "" if last else '<w:r><w:br w:type="page"/></w:r>'
        body.append(f'<w:p><w:pPr><w:spacing w:line="20" w:lineRule="exact"/></w:pPr>{brk}</w:p>')
    sect = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId3"/>'
        f'<w:pgSz w:w="{PAGE_W}" w:h="{PAGE_H}" w:orient="portrait"/>'
        f'<w:pgMar w:top="{MARGIN_TOP}" w:right="{MARGIN_SIDE}" w:bottom="{MARGIN_BOTTOM}" w:left="{MARGIN_SIDE}" w:header="{HEADER_AT}" w:footer="{FOOTER_AT}" w:gutter="0"/>'
        '<w:pgNumType/><w:docGrid w:linePitch="360"/></w:sectPr>'
    )
    return f"{XML}<w:document {W_NS} {R_NS}><w:body>{''.join(body)}{sect}</w:body></w:document>"


def header_xml(data):
    data = data or {}
    date = s(data.get("date")) or "______________"
    attending = s(data.get("attending")) or "______________"
    runs = bold("INFECTIOUS DISEASES \u2014 DAILY ROUNDS", 16) + bold(f"        DATE {date}        ATTENDING {attending}", 16)
    return f"{XML}<w:hdr {W_NS} {R_NS}>{para(runs, line=220)}</w:hdr>"



def write_docx(path, data=None, pad=True):
    write_package(path, "ID daily rounding sheet", document_xml(data, pad), header_xml(data))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build or fill the ID daily rounding sheet.")
    ap.add_argument("--out", "-o", required=True, help="path of the .docx to write")
    ap.add_argument("--data", "-d", help="JSON patient list (see references/data-format.md); omit for a blank template")
    ap.add_argument("--no-pad", action="store_true", help="don't fill the last page with blank blocks")
    args = ap.parse_args(argv)

    data = None
    if args.data:
        with open(args.data, encoding="utf-8") as f:
            data = json.load(f)
    write_docx(args.out, data, pad=not args.no_pad)
    n = len((data or {}).get("patients") or [])
    print(f"wrote {args.out} " + (f"({n} patient{'s' if n != 1 else ''})" if n else "(blank template)"))


if __name__ == "__main__":
    main()
