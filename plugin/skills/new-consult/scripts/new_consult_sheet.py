#!/usr/bin/env python3
"""Build the blank ID new-consult sheet: one Letter sheet, printed on both sides.

The front is used in the room: identification, key facts to confirm, the
patient's own timeline, the H&P headings and the exam. The back is used
outside it: antimicrobials, micro, labs, imaging, and assessment and
recommendations. The design is in issue #22 and design/new-consult/.

This version prints the blank sheet only. Filling it from notes comes later.

    python3 new_consult_sheet.py --out ID_new_consult_sheet.docx

Standard library only, Python 3.8+. Fonts, Word XML helpers, the lab diagrams
and the package are in sheet_common.py beside this file.
"""

import argparse
import pathlib
import sys

# sheet_common.py sits beside this file. Put its folder on the path so the
# import also works where Python doesn't add it, such as python3 -I.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sheet_common import (  # noqa: E402
    CELL_MARGIN,
    HINT,
    LABEL,
    LABEL_PITCH,
    NONE,
    OUT,
    R_NS,
    TEXT,
    TEXT_PITCH,
    W_NS,
    XML,
    bold,
    box,
    cbc,
    cell,
    fishbone,
    hint,
    label,
    para,
    row,
    run,
    spacer,
    table,
    value,
    write_package,
)

# ---------------------------------------------------------------------------
# Layout. Units as in sheet_common: font sizes in half-points, lengths in
# twips (1/20 pt, 1/1440 inch).
# ---------------------------------------------------------------------------
PAGE_W, PAGE_H = 12240, 15840
MARGIN_TOP, MARGIN_BOTTOM, MARGIN_SIDE = 760, 432, 576
HEADER_AT, FOOTER_AT = 400, 288
W = PAGE_W - 2 * MARGIN_SIDE  # 11088, as on the daily sheet
PRINTABLE = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM  # 14648

WRITE_PITCH = 368  # one handwriting line, about 6.5 mm
GAP = 60  # between sections
DOTTED = ("dotted", 4, "808080")
BOX_BORDER = {k: OUT for k in ("top", "bottom", "left", "right")}
SHADE = "EEEEEE"  # identification rows
TMAX_SHADE = "CCCCCC"

# Each section's height is worked out from what it holds, and the last
# section on each page (Exam, Assessment & recommendations) takes what is left
# of PAGE_BUDGET. The budget sits below the printable height to leave room for
# small differences between Word, LibreOffice and Google Docs.
PAGE_BUDGET = 14100
PAD = 40 + 20  # cell margins top and bottom, plus a little slack
CLOSE = 20  # the paragraph Word needs after a nested table

# Handwriting lines per section
FRONT_LINES = {"facts": 4, "timeline": 5, "allergies": 3, "meds": 3, "pmh": 2, "psh": 2, "social": 3,
               "ros": 2, "vaccines": 2, "family": 1}
BACK_LINES = {"antimicrobials": 5, "micro": 8, "imaging": 3}
ID_FRONT, ID_BACK, FOOTER = 940, 320, 360
LAB_PAIRS = [("Baseline Cr", "LFTs (baseline)"), ("CRP", "ESR"), ("PCT", "Lactate"), ("ANC", "CrCl"),
             ("HbA1c", "CD4 / VL"), ("Levels", "")]
LAB_PAIR_ROW = 330


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------
def inner(width):
    return width - CELL_MARGIN[1] - CELL_MARGIN[3]


def heading(title, hint_text="", before=0):
    runs = label(title) + (run("  ", HINT, font=None) + hint(hint_text) if hint_text else "")
    return para(runs, before=before, line=LABEL_PITCH)


def write_lines(n, width, prefix=""):
    """n dotted handwriting lines across width, as a borderless table."""
    under = {"top": NONE, "left": NONE, "right": NONE, "bottom": DOTTED}
    rows = [row([cell([para(value(prefix) if prefix else "", line=TEXT_PITCH)], width, under,
                       margins=(0, 0, 0, 0), valign="bottom")], WRITE_PITCH) for _ in range(n)]
    return table([width], rows)


def hint_strip(text, width):
    """A grey reminder line on a light band, such as the exposure prompts."""
    return table([width], [row([cell([para(hint(text), line=TEXT_PITCH)], width, None, shade="F2F2F2",
                                      margins=(10, 40, 10, 40), valign="center")], 200)])


def section(width, title, hint_text="", lines=0, extra=None, extra_height=0):
    """A section as (cell content, height): heading, extras, handwriting lines."""
    out = [heading(title, hint_text)]
    out += extra or []
    if lines:
        out.append(write_lines(lines, inner(width)))
    out.append(para(line=CLOSE))  # Word needs a paragraph after a nested table
    return out, LABEL_PITCH + extra_height + lines * WRITE_PITCH + CLOSE + PAD


def fixed_row(cells, height):
    """A row whose height is exact, so every renderer lays the page out the same
    and a page can't spill onto another. Contents are sized to fit inside."""
    return (
        f'<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="{height}" w:hRule="exact"/></w:trPr>'
        + "".join(cells) + "</w:tr>"
    )


def boxed_row(widths, sections, height=None):
    """One row of side-by-side boxed sections, as (xml, height)."""
    height = height or max(h for _, h in sections)
    cells = [cell(c, w, BOX_BORDER) for w, (c, _) in zip(widths, sections)]
    return table(widths, [fixed_row(cells, height)]), height


def gap():
    return spacer(GAP)


def id_cell(width, runs, shade=SHADE):
    return cell([para(runs, line=200)], width, BOX_BORDER, shade=shade, valign="center",
                margins=(10, 70, 10, 50))


def blank(n):
    return value("_" * n, 13)


def field(name, n):
    return bold(name + " ", 13) + blank(n) + run("   ", 13, font=None)


# ---------------------------------------------------------------------------
# Front: in the room
# ---------------------------------------------------------------------------
def front_id():
    w = [W]
    line1 = (field("Rm", 8) + field("Name", 34) + field("Age", 4) + field("Sex", 3) + field("Code", 10)
             + bold("Page 1 of 2", 13))
    line2 = (field("Admit", 8) + field("Consult", 8) + field("HD", 3) + field("Team", 18)
             + field("Callback", 10))
    line3 = field("Consult question", 62)
    line4 = (bold("History from:  ", 13) + box("patient", 13) + box("family", 13) + box("facility", 13)
             + box("collateral needed", 13))
    content = [para(r, line=220) for r in (line1, line2, line3, line4)]
    return table(w, [fixed_row([cell(content, W, BOX_BORDER, shade=SHADE, margins=(30, 70, 20, 50))], ID_FRONT)])


def front():
    half = [W // 2, W - W // 2]
    two_thirds = [W * 2 // 3, W - W * 2 // 3]
    n = FRONT_LINES
    rows = [
        boxed_row([W], [section(W, "Key facts to confirm",
                                "printed from the notes with their source  \u00b7  \u2713 confirm, cross out or correct  "
                                "\u00b7  Ask: = question for the patient", n["facts"])]),
        boxed_row([W], [section(W, "Patient's own timeline", "in their words, in order", n["timeline"])]),
        boxed_row(half, [section(half[0], "Allergies", "drug \u00b7 reaction \u00b7 when \u00b7 \u03b2-lactams tolerated since",
                                 n["allergies"]),
                         section(half[1], "Medications", "incl. immunosuppression, prophylaxis", n["meds"])]),
        boxed_row(half, [section(half[0], "PMH", "", n["pmh"]),
                         section(half[1], "PSH", "implants, devices, recent procedures, dental work", n["psh"])]),
        boxed_row([W], [section(W, "Social history", "", n["social"], extra=[hint_strip(
            "Travel \u00b7 Animals / ticks \u00b7 Water / soil / food \u00b7 TB / housing / facility \u00b7 Drugs / IDU "
            "\u00b7 Sex hx \u00b7 Work \u00b7 OPAT home support", inner(W))], extra_height=200)]),
        boxed_row(two_thirds, [section(two_thirds[0], "ROS", "", n["ros"]),
                               section(two_thirds[1], "Vaccines \u00b7 prior HIV / hep tests", "", n["vaccines"])]),
        boxed_row([W], [section(W, "Family history", "", n["family"])]),
    ]
    used = ID_FRONT + sum(h for _, h in rows) + GAP * (len(rows) + 1)
    parts = [front_id(), gap()]
    for xml, _ in rows:
        parts += [xml, gap()]
    parts.append(exam(PAGE_BUDGET - used))
    return parts


def exam(height):
    left_w = W * 3 // 5
    right_w = W - left_w
    vit_names = ["Tmax", "T", "HR", "BP", "RR", "SpO\u2082 / O\u2082", "Date / time"]
    vw = [inner(W) // len(vit_names)] * len(vit_names)
    vw[-1] += inner(W) - sum(vw)
    thin = {k: ("single", 6, "444444") for k in ("top", "bottom", "left", "right")}
    vit = table(vw, [row([cell([para(bold(n, 12), line=180)], w, thin, shade=TMAX_SHADE if n == "Tmax" else None,
                                margins=(10, 40, 10, 30)) for n, w in zip(vit_names, vw)], 400)])
    lines_strip = table([inner(right_w)], [row([cell([para(label("Lines") + run("  ", HINT, font=None)
                                                          + hint("type \u00b7 site \u00b7 date in"), line=LABEL_PITCH)],
                                                    inner(right_w), {k: ("single", 6, "444444") for k in
                                                                     ("top", "bottom", "left", "right")})], 420)])
    dashed = {k: ("dashed", 6, "444444") for k in ("top", "bottom", "left", "right")}
    body_h = height - 200 - 400 - 140
    wound = table([inner(right_w)], [row([cell([para(label("Wound \u00b7 skin \u00b7 joint \u00b7 line site \u00b7 sketch"),
                                                     line=LABEL_PITCH),
                                                para(hint("size, erythema border, drainage, fluctuance, probe-to-bone"),
                                                     line=TEXT_PITCH)],
                                               inner(right_w), dashed)], body_h - 420 - 300)])
    n_lines = (body_h - 200 - 60) // WRITE_PITCH
    left = [para(hint("Gen \u00b7 HEENT \u00b7 CV \u00b7 Pulm \u00b7 Abd \u00b7 Neuro \u00b7 Skin  \u2014  slash normals, write abnormals"),
                 line=200), write_lines(n_lines, inner(left_w) - 60), para(line=20)]
    right = [lines_strip, para(line=80), wound, para(line=20)]
    body = table([left_w, right_w], [row([cell(left, left_w), cell(right, right_w, margins=(20, 20, 20, 50))],
                                         body_h - 60)])
    content = [heading("Exam"), vit, para(line=60), body, para(line=20)]
    return table([W], [fixed_row([cell(content, W, BOX_BORDER)], height)])


# ---------------------------------------------------------------------------
# Back: outside the room
# ---------------------------------------------------------------------------
def back_id():
    runs = (field("Rm", 8) + field("Name", 40) + field("Age", 4) + field("Sex", 3) + field("Consult", 8)
            + bold("Page 2 of 2", 13))
    return table([W], [fixed_row([id_cell(W, runs)], ID_BACK)])


def labs(width):
    w = inner(width)
    pair_rows = LAB_PAIRS
    half = [w // 2, w - w // 2]
    under = {"top": NONE, "left": NONE, "right": NONE, "bottom": DOTTED}
    rows = [row([cell([para(bold(a + " ", 13) if a else "", line=TEXT_PITCH)], half[0], under, margins=(0, 0, 0, 60),
                      valign="bottom"),
                 cell([para(bold(b + " ", 13) if b else "", line=TEXT_PITCH)], half[1], under, margins=(0, 60, 0, 0),
                      valign="bottom")], LAB_PAIR_ROW) for a, b in pair_rows]
    content = [heading("Labs", "today (baseline)"), para(line=80), fishbone({}), para(line=100), cbc({}),
               para(line=80), table(half, rows), para(line=CLOSE)]
    height = LABEL_PITCH + 80 + 2 * 560 + 100 + 80 + len(rows) * LAB_PAIR_ROW + CLOSE + PAD
    return content, height


def back():
    micro_w = W * 3 // 5
    labs_w = W - micro_w
    n = BACK_LINES
    rows = [
        boxed_row([W], [section(W, "Antimicrobials",
                                "drug \u00b7 dose \u00b7 dates  \u00b7  time of first dose when given before cultures",
                                n["antimicrobials"])]),
        boxed_row([micro_w, labs_w], [section(micro_w, "Micro",
                                              "date \u00b7 time \u00b7 source \u00b7 organism \u00b7 suscept \u00b7 PENDING  "
                                              "\u00b7  prior resistant organisms", n["micro"]),
                                      labs(labs_w)]),
        boxed_row([W], [section(W, "Imaging \u00b7 OR \u00b7 pathology", "date \u00b7 study \u00b7 key finding",
                                n["imaging"])]),
    ]
    used = ID_BACK + sum(h for _, h in rows) + FOOTER + GAP * (len(rows) + 2)
    plan_h = PAGE_BUDGET - used
    plan_lines = (plan_h - LABEL_PITCH - CLOSE - PAD) // WRITE_PITCH
    footer = (box("Discussed with team", 13) + box("Isolation", 13) + box("OPAT", 13) + box("Clinic f/u", 13)
              + box("Sign off", 13) + run("        ", 13, font=None) + bold("Billing ", 13) + blank(14)
              + run("  ", 13, font=None) + box("G", 13))
    parts = [back_id(), gap()]
    for xml, _ in rows:
        parts += [xml, gap()]
    parts += [boxed_row([W], [section(W, "Assessment & recommendations", "", plan_lines)], plan_h)[0], gap(),
              table([W], [fixed_row([cell([para(footer, line=220)], W, BOX_BORDER, valign="center")], FOOTER)])]
    return parts


# ---------------------------------------------------------------------------
# Package
# ---------------------------------------------------------------------------
def document_xml():
    page_break = '<w:p><w:pPr><w:spacing w:after="0" w:before="0" w:line="20" w:lineRule="exact"/></w:pPr>' \
                 '<w:r><w:br w:type="page"/></w:r></w:p>'
    end = '<w:p><w:pPr><w:spacing w:after="0" w:before="0" w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
    body = "".join(front()) + page_break + "".join(back()) + end
    sect = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId3"/>'
        f'<w:pgSz w:w="{PAGE_W}" w:h="{PAGE_H}" w:orient="portrait"/>'
        f'<w:pgMar w:top="{MARGIN_TOP}" w:right="{MARGIN_SIDE}" w:bottom="{MARGIN_BOTTOM}" w:left="{MARGIN_SIDE}" '
        f'w:header="{HEADER_AT}" w:footer="{FOOTER_AT}" w:gutter="0"/>'
        '<w:pgNumType/><w:docGrid w:linePitch="360"/></w:sectPr>'
    )
    return f"{XML}<w:document {W_NS} {R_NS}><w:body>{body}{sect}</w:body></w:document>"


def header_xml():
    runs = (bold("INFECTIOUS DISEASES \u2014 NEW CONSULT", 16)
            + bold("        DATE ______________        ATTENDING ______________", 16))
    return f"{XML}<w:hdr {W_NS} {R_NS}>{para(runs, line=220)}</w:hdr>"


def write_docx(path):
    write_package(path, "ID new-consult sheet", document_xml(), header_xml())


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the blank ID new-consult sheet (one sheet, both sides).")
    ap.add_argument("--out", "-o", required=True, help="path of the .docx to write")
    args = ap.parse_args(argv)
    write_docx(args.out)
    print(f"wrote {args.out} (blank new-consult sheet, 2 pages)")


if __name__ == "__main__":
    main()
