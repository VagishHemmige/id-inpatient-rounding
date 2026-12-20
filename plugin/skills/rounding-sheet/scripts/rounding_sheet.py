#!/usr/bin/env python3
"""Build or fill the ID daily rounding sheet (Letter portrait, 3 patients per page).

This script is the source of truth for the sheet's layout. It writes the Word
file directly with the Python standard library, so it runs anywhere Python 3.8+
runs: Claude, ChatGPT, Gemini CLI, or a laptop, with nothing to install.

    python3 rounding_sheet.py --out ID_rounding_sheet.docx                  # blank template
    python3 rounding_sheet.py --data patients.json --out rounds.docx        # filled sheet

The data format is in ../references/data-format.md. Never commit a filled
sheet or a data file that holds real patient data.
"""

import argparse
import datetime
import json
import math
import sys
import zipfile
from xml.sax.saxutils import escape

# ---------------------------------------------------------------------------
# Layout constants. Sizes are in half-points, widths in twentieths of a point,
# line spacing in 240ths of a line.
# ---------------------------------------------------------------------------
FONT = "Arial"
SYMBOL_FONT = "Segoe UI Symbol"
BOX, CHECKED = "\u2610", "\u2612"
FEMALE, MALE = "\u2640\ufe0e", "\u2642\ufe0e"
SMALL = 12  # 6 pt typed background
LINE = 170  # one 6 pt line
CHARS_PER_LINE = {"left": 95, "right": 75}  # rough wrap estimate at 6 pt

PAGE_W, PAGE_H = 12240, 15840
W, LW, MW = 11088, 4900, 2850
RW = W - LW - MW
BODY_HEIGHT = 4150  # minimum height of each patient's body row
EVENTS_SPACE = 1750  # handwriting room under 24-hr events
RECS_SPACE = 1350  # handwriting room under Recs

# Blank lines per section.
ONE_LINER_LINES, ALLERGY_LINES, CURRENT_ABX_LINES, PRIOR_ABX_LINES, DEVICE_LINES = 2, 1, 3, 1, 1
MICRO_LINES, IMAGING_LINES = 3, 6

# Borders: (style, size in eighths of a point, colour)
NONE = ("none", 0, "FFFFFF")
THIN = ("single", 6, "000000")
OUT = ("single", 12, "000000")
LAB = ("single", 8, "333333")
NOB = {"top": NONE, "bottom": NONE, "left": NONE, "right": NONE}


# ---------------------------------------------------------------------------
# WordprocessingML helpers
# ---------------------------------------------------------------------------
def run(text, size=SMALL, font=FONT, bold=False, strike=False, color=None, underline=False):
    rpr = ""
    if font:
        rpr += f'<w:rFonts w:ascii="{font}" w:cs="{font}" w:eastAsia="{font}" w:hAnsi="{font}"/>'
    if bold:
        rpr += "<w:b/><w:bCs/>"
    if strike:
        rpr += "<w:strike/>"
    if color:
        rpr += f'<w:color w:val="{color}"/>'
    rpr += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    if underline:
        rpr += '<w:u w:val="single"/>'
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(str(text))}</w:t></w:r>'


def label(t, size=15):
    """Section label: bold and underlined."""
    return run(t, size, bold=True, underline=True)


def bold(t, size=15):
    return run(t, size, bold=True)


def hint(t):
    return run(t, 11, color="888888")


def value(text="", size=SMALL, bold=False, strike=False):
    return run("" if text is None else text, size, bold=bold, strike=strike)


def box(t, size=13, checked=False):
    return run(CHECKED if checked else BOX, size + 2, font=SYMBOL_FONT) + run(" " + t + "  ", size, bold=True)


def para(runs="", before=0, line=LINE, mark=None, tabs=None, keep_next=True):
    ppr = "<w:keepNext/>" if keep_next else ""
    if tabs:
        ppr += "<w:tabs>" + "".join(f'<w:tab w:val="left" w:pos="{p}"/>' for p in tabs) + "</w:tabs>"
    ppr += f'<w:spacing w:after="0" w:before="{before}" w:line="{line}"/>'
    if mark:
        ppr += f"<w:rPr>{mark}</w:rPr>"
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs}</w:p>"


def text_line(text="", strike=False):
    mark = ("<w:strike/>" if strike else "") + f'<w:sz w:val="{SMALL}"/><w:szCs w:val="{SMALL}"/>'
    return para(value(text, strike=strike), mark=mark)


def borders(b):
    return "<w:tcBorders>" + "".join(
        f'<w:{side} w:val="{b[side][0]}" w:color="{b[side][2]}" w:sz="{b[side][1]}"/>'
        for side in ("top", "left", "bottom", "right")
    ) + "</w:tcBorders>"


def cell(content, width, border=None, shade=None, margins=(20, 70, 20, 50), valign="top", vmerge=None):
    top, left, bottom, right = margins
    tcpr = f'<w:tcW w:type="dxa" w:w="{width}"/>'
    if vmerge:
        tcpr += f'<w:vMerge w:val="{vmerge}"/>'
    tcpr += borders(border or NOB)
    if shade:
        tcpr += f'<w:shd w:fill="{shade}" w:color="auto" w:val="clear"/>'
    tcpr += (
        f'<w:tcMar><w:top w:type="dxa" w:w="{top}"/><w:left w:type="dxa" w:w="{left}"/>'
        f'<w:bottom w:type="dxa" w:w="{bottom}"/><w:right w:type="dxa" w:w="{right}"/></w:tcMar>'
        f'<w:vAlign w:val="{valign}"/>'
    )
    return f"<w:tc><w:tcPr>{tcpr}</w:tcPr>{''.join(content)}</w:tc>"


def row(cells, height):
    return (
        f'<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="{height}" w:hRule="atLeast"/></w:trPr>'
        + "".join(cells) + "</w:tr>"
    )


def table(widths, rows):
    side = '<w:{0} w:val="single" w:color="auto" w:sz="4"/>'
    return (
        f'<w:tbl><w:tblPr><w:tblW w:type="dxa" w:w="{sum(widths)}"/><w:tblBorders>'
        + "".join(side.format(s) for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        + "</w:tblBorders></w:tblPr><w:tblGrid>"
        + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        + "</w:tblGrid>" + "".join(rows) + "</w:tbl>"
    )


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------
def lines(v):
    """A field as a list of text lines."""
    if v is None or v == "":
        return []
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v]
    return str(v).split("\n")


def printed(items, column):
    """Estimated printed lines once long text wraps."""
    per = CHARS_PER_LINE[column]
    return sum(max(1, math.ceil(len(s) / per)) for s in items)


def s(v):
    return "" if v is None else str(v)


# ---------------------------------------------------------------------------
# Patient block
# ---------------------------------------------------------------------------
def section(title, hint_text, values, n, first=False, strike=False):
    out = [para(label(title) + run("  ", 11, font=None) + hint(hint_text), before=0 if first else 50)]
    out += [text_line(t, strike) for t in values]
    out += [text_line("", strike) for _ in range(len(values), n)]
    return out


def left_column(p, warn):
    one_liner, allergies, events = lines(p.get("one_liner")), lines(p.get("allergies")), lines(p.get("events"))
    abx = p.get("antimicrobials") or {}
    current, prior = lines(abx.get("current")), lines(abx.get("prior"))
    devices = lines(p.get("lines_devices"))

    def over(items, n):
        return max(0, printed(items, "left") - n)

    # Anything past a section's blank lines comes out of the events space.
    extra = (over(one_liner, ONE_LINER_LINES) + over(allergies, ALLERGY_LINES) + over(current, CURRENT_ABX_LINES)
             + over(prior, PRIOR_ABX_LINES) + over(devices, DEVICE_LINES) + printed(events, "left"))
    space = EVENTS_SPACE - extra * LINE
    if space < LINE:
        warn(f"background column is {math.ceil((LINE - space) / LINE)} line(s) over; "
             "this block will grow and may push the page")
        space = LINE

    return (
        section("One-liner:", "host / immune status, reason for consult", one_liner, ONE_LINER_LINES, first=True)
        + section("Allergies:", "reaction", allergies, ALLERGY_LINES)
        + [para(label("24-hr events / symptoms:"), before=50)]
        + [text_line(t) for t in events]
        + [para(line=space)]
        + section("Antimicrobials:",
                  "current: dose \u00b7 renal adj \u00b7 start \u00b7 day #  |  prior: start\u2013stop, struck",
                  current, CURRENT_ABX_LINES)
        + [text_line(t, strike=True) for t in (prior or [""] * PRIOR_ABX_LINES)]
        + section("Lines / devices:", "type \u00b7 site \u00b7 date in", devices, DEVICE_LINES)
    )


def lab_cell(name, width, text, border=None, vmerge=None):
    content = [para(run(name + " ", 11, color="777777") + value(text, 14))]
    return cell(content, width, border, margins=(0, 30, 0, 20), valign="center", vmerge=vmerge)


def fishbone(m):
    w = [700, 700, 700, 540]

    def bd(top_line, col):
        return {"top": LAB if top_line else NONE, "bottom": NONE,
                "left": LAB if col in (1, 2) else NONE, "right": NONE}

    glu = {"top": NONE, "bottom": NONE, "left": LAB, "right": NONE}
    return table(w, [
        row([lab_cell("Na", w[0], s(m.get("na")), bd(0, 0)), lab_cell("Cl", w[1], s(m.get("cl")), bd(0, 1)),
             lab_cell("BUN", w[2], s(m.get("bun")), bd(0, 2)),
             lab_cell("Glu", w[3], s(m.get("glu")), glu, vmerge="restart")], 280),
        row([lab_cell("K", w[0], s(m.get("k")), bd(1, 0)), lab_cell("CO2", w[1], s(m.get("co2")), bd(1, 1)),
             lab_cell("Cr", w[2], s(m.get("cr")), bd(1, 2)),
             lab_cell("", w[3], "", glu, vmerge="continue")], 280),
    ])


def cbc(c):
    w = [850, 900, 850]
    hgb = {"top": NONE, "bottom": NONE, "left": LAB, "right": LAB}
    hct = {"top": LAB, "bottom": NONE, "left": LAB, "right": LAB}
    return table(w, [
        row([lab_cell("WBC", w[0], s(c.get("wbc")), vmerge="restart"), lab_cell("Hgb", w[1], s(c.get("hgb")), hgb),
             lab_cell("Plt", w[2], s(c.get("plt")), vmerge="restart")], 280),
        row([lab_cell("", w[0], "", vmerge="continue"), lab_cell("Hct", w[1], s(c.get("hct")), hct),
             lab_cell("", w[2], "", vmerge="continue")], 280),
    ])


def pairs(*items):
    runs = "".join(bold(n + ": ", 13) + value(s(v), 14) + run("\t", 13, font=None) for n, v in items)
    return para(runs, before=40, line=190, tabs=[1350])


def middle_column(p):
    v, lab = p.get("vitals") or {}, p.get("labs") or {}
    tmax = table([MW - 400], [row([cell([para(bold("Tmax: ", 17) + value(s(v.get("tmax")), 18, bold=True))],
                                         MW - 400, {k: OUT for k in ("top", "bottom", "left", "right")},
                                         shade="DDDDDD", valign="center")], 300)])
    return [
        para(label("Vitals / Labs")),
        tmax,
        pairs(("T", v.get("t")), ("HR", v.get("hr"))),
        pairs(("BP", v.get("bp")), ("RR", v.get("rr"))),
        pairs(("O2", v.get("o2"))),
        para(line=120), fishbone(p.get("bmp") or {}), para(line=120), cbc(p.get("cbc") or {}),
        pairs(("CRP", lab.get("crp")), ("ESR", lab.get("esr"))),
        pairs(("PCT", lab.get("pct")), ("Lact", lab.get("lactate"))),
        pairs(("LFTs", lab.get("lfts"))),
        pairs(("Levels", lab.get("levels"))),
        para(line=60),
    ]


def right_column(p, warn):
    micro, imaging = lines(p.get("micro")), lines(p.get("imaging"))
    micro_used = printed(micro, "right")
    budget = MICRO_LINES + IMAGING_LINES
    if micro_used + printed(imaging, "right") > budget:
        warn(f"micro + imaging is {micro_used + printed(imaging, 'right') - budget} line(s) over; "
             "the Recs space will shrink")
    imaging_blanks = max(len(imaging), IMAGING_LINES - max(0, micro_used - MICRO_LINES))
    return (
        section("Micro:", "date \u00b7 source \u00b7 organism \u00b7 suscept \u00b7 PENDING", micro, MICRO_LINES, first=True)
        + section("Imaging:", "", imaging, imaging_blanks)
        + [para(label("Recs:"), before=60),
           para(box("Sign off", 11) + box("OPAT", 11) + box("Clinic f/u", 11), before=20),
           para(line=RECS_SPACE)]
    )


def patient(p, warn):
    hw = [900, 3500, 1300, 1600, 3788]
    head = {"top": OUT, "bottom": THIN, "left": OUT, "right": OUT}

    def top(width, runs):
        return cell([para(runs)], width, head, valign="center")

    sex = s(p.get("sex")).strip().upper()[:1]
    sex_mark = FEMALE if sex == "F" else MALE if sex == "M" else f"{FEMALE} {MALE}"
    billing = s(p.get("billing")).strip().upper()
    header = table(hw, [row([
        top(hw[0], bold("Rm: ") + value(s(p.get("room")), 15)),
        top(hw[1], bold("Name: ") + value(s(p.get("name")), 17, bold=True)),
        top(hw[2], bold("Age: ") + value(s(p.get("age")), 15) + run("   " + sex_mark, 15)),
        top(hw[3], bold("Code: ") + value(s(p.get("code")), 13)),
        top(hw[4], bold("Billing:  ") + box("V2", 14, billing == "V2") + box("V3", 14, billing == "V3")
            + box("G", 14, billing == "G")),
    ], 300)])
    side = {"top": NONE, "bottom": OUT, "left": OUT, "right": OUT}
    body = table([LW, MW, RW], [row([
        cell(left_column(p, warn), LW, side),
        cell(middle_column(p), MW, side),
        cell(right_column(p, warn), RW, side),
    ], BODY_HEIGHT)])
    return header + body


# ---------------------------------------------------------------------------
# Package
# ---------------------------------------------------------------------------
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument"


def document_xml(data, pad=True, warn_out=sys.stderr):
    patients = list((data or {}).get("patients") or []) or [{}, {}, {}]
    if pad:
        while len(patients) % 3:
            patients.append({})
    body = []
    for i in range(0, len(patients), 3):
        for j, p in enumerate(patients[i:i + 3]):
            name = p.get("name") or p.get("room") or f"patient {i + j + 1}"

            def warn(msg, name=name):
                print(f"warning: {name}: {msg}", file=warn_out)

            if j:
                body.append(para(line=160, keep_next=False))
            body.append(patient(p, warn))
        last = i + 3 >= len(patients)
        brk = "" if last else '<w:r><w:br w:type="page"/></w:r>'
        body.append(f'<w:p><w:pPr><w:spacing w:line="20"/></w:pPr>{brk}</w:p>')
    sect = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId3"/>'
        f'<w:pgSz w:w="{PAGE_W}" w:h="{PAGE_H}" w:orient="portrait"/>'
        '<w:pgMar w:top="600" w:right="576" w:bottom="400" w:left="576" w:header="250" w:footer="708" w:gutter="0"/>'
        '<w:pgNumType/><w:docGrid w:linePitch="360"/></w:sectPr>'
    )
    return f"{XML}<w:document {W_NS} {R_NS}><w:body>{''.join(body)}{sect}</w:body></w:document>"


def header_xml(data):
    data = data or {}
    date = s(data.get("date")) or "______________"
    attending = s(data.get("attending")) or "______________"
    runs = bold("INFECTIOUS DISEASES \u2014 DAILY ROUNDS", 16) + bold(f"        DATE {date}        ATTENDING {attending}", 16)
    return f"{XML}<w:hdr {W_NS} {R_NS}>{para(runs)}</w:hdr>"


STYLES = (
    f"{XML}<w:styles {W_NS}><w:docDefaults><w:rPrDefault><w:rPr>"
    f'<w:rFonts w:ascii="{FONT}" w:cs="{FONT}" w:eastAsia="{FONT}" w:hAnsi="{FONT}"/>'
    f'<w:sz w:val="{SMALL}"/><w:szCs w:val="{SMALL}"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:before="0"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    "</w:styles>"
)
SETTINGS = (
    f'{XML}<w:settings {W_NS}><w:evenAndOddHeaders w:val="false"/><w:compat>'
    '<w:compatSetting w:val="15" w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word"/>'
    "</w:compat></w:settings>"
)
CONTENT_TYPES = (
    f'{XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{CT}.wordprocessingml.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{CT}.wordprocessingml.styles+xml"/>'
    f'<Override PartName="/word/settings.xml" ContentType="{CT}.wordprocessingml.settings+xml"/>'
    f'<Override PartName="/word/header1.xml" ContentType="{CT}.wordprocessingml.header+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    f'<Override PartName="/docProps/app.xml" ContentType="{CT}.extended-properties+xml"/>'
    "</Types>"
)
ROOT_RELS = (
    f'{XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    f'<Relationship Id="rId3" Type="{REL}/extended-properties" Target="docProps/app.xml"/>'
    "</Relationships>"
)
DOC_RELS = (
    f'{XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{REL}/styles" Target="styles.xml"/>'
    f'<Relationship Id="rId2" Type="{REL}/settings" Target="settings.xml"/>'
    f'<Relationship Id="rId3" Type="{REL}/header" Target="header1.xml"/>'
    "</Relationships>"
)
APP = (
    f'{XML}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
    "<Application>id-inpatient-rounding</Application></Properties>"
)


def core_xml(title):
    # No author or other personal metadata is written.
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f'{XML}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(title)}</dc:title>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        "</cp:coreProperties>"
    )


def write_docx(path, data=None, pad=True):
    parts = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": ROOT_RELS,
        "docProps/app.xml": APP,
        "docProps/core.xml": core_xml("ID daily rounding sheet"),
        "word/_rels/document.xml.rels": DOC_RELS,
        "word/document.xml": document_xml(data, pad),
        "word/styles.xml": STYLES,
        "word/settings.xml": SETTINGS,
        "word/header1.xml": header_xml(data),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml.encode("utf-8"))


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
