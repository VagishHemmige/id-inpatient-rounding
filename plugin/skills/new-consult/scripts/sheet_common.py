#!/usr/bin/env python3
"""Shared parts for the ID sheets: typography, text measurement, WordprocessingML
helpers, lab diagrams and the Word package.

The daily rounding sheet (rounding-sheet/scripts/rounding_sheet.py) and the
new-consult sheet (new-consult/scripts/new_consult_sheet.py) both use this
module, so they print with the same fonts, line heights, lab diagrams and
package. Each skill carries its own identical copy, because a skill can be
installed on its own; tests/test_shared_copies.py fails if the copies differ,
so change both together. Layout that belongs to one sheet (page grid,
sections, lines per section) stays in that sheet's script.

Standard library only, Python 3.8+. It is imported, not run.
"""

import datetime
import math
import zipfile
from xml.sax.saxutils import escape

# ---------------------------------------------------------------------------
# Units: font sizes in half-points, lengths in twips (1/20 pt, 1/1440 inch).
# ---------------------------------------------------------------------------
FONT = "Arial"
SYMBOL_FONT = "Segoe UI Symbol"
BOX, CHECKED = "\u2610", "\u2612"
FEMALE, MALE = "\u2640\ufe0e", "\u2642\ufe0e"

TEXT = 14  # typed text: 7 pt
LABEL = 15  # section labels: 7.5 pt bold, underlined
HINT = 11  # grey hints: 5.5 pt
TEXT_PITCH = 170  # height of one typed line (8.5 pt)
LABEL_PITCH = 200  # height of a label line (10 pt)
LABEL_GAP = 50  # space above each label after the first
CELL_MARGIN = (20, 70, 20, 50)  # top, left, bottom, right

# Borders: (style, size in eighths of a point, colour)
NONE = ("none", 0, "FFFFFF")
THIN = ("single", 6, "000000")
OUT = ("single", 12, "000000")
LAB = ("single", 8, "333333")
NOB = {"top": NONE, "bottom": NONE, "left": NONE, "right": NONE}

# Arial advance widths (per 1000 em) for printable ASCII, then a few symbols.
# Liberation Sans, which LibreOffice uses for Arial, has the same metrics.
_ASCII_WIDTHS = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]
WIDTHS = {chr(32 + i): w for i, w in enumerate(_ASCII_WIDTHS)}
WIDTHS.update({"\u00b7": 333, "\u2013": 556, "\u2014": 1000, "\u00b0": 400, "\u00b5": 576,
               "\u2265": 549, "\u2264": 549, "\u00d7": 584, "\u2192": 1000})
BOLD_FACTOR = 1.08  # Arial Bold runs about 8% wider


def text_width(text, size, bold=False):
    """Width of text in twips at a font size in half-points."""
    em = sum(WIDTHS.get(c, 600) for c in str(text))
    return em / 1000 * size / 2 * 20 * (BOLD_FACTOR if bold else 1)


def wrapped_lines(text, width, size=TEXT, bold=False):
    """How many lines text takes when Word wraps it at word boundaries."""
    words = str(text).split(" ")
    space = text_width(" ", size, bold)
    count, used = 1, 0.0
    for word in words:
        w = text_width(word, size, bold)
        while w > width:  # a word longer than the line breaks mid-word
            if used:
                count, used = count + 1, 0.0
            w -= width
            count += 1
        need = w if used == 0 else used + space + w
        if need <= width:
            used = need
        else:
            count, used = count + 1, w
    return count


def column_text_width(column_width):
    return column_width - CELL_MARGIN[1] - CELL_MARGIN[3]

# ---------------------------------------------------------------------------
# WordprocessingML helpers
# ---------------------------------------------------------------------------
def run(text, size=TEXT, font=FONT, bold=False, strike=False, color=None, underline=False):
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


def label(t, size=LABEL):
    """Section label: bold and underlined."""
    return run(t, size, bold=True, underline=True)


def bold(t, size=LABEL):
    return run(t, size, bold=True)


def hint(t):
    return run(t, HINT, color="888888")


def value(text="", size=TEXT, bold=False, strike=False):
    return run("" if text is None else text, size, bold=bold, strike=strike)


def box(t, size=13, checked=False):
    return run(CHECKED if checked else BOX, size + 2, font=SYMBOL_FONT) + run(" " + t + "  ", size, bold=True)


def para(runs="", before=0, line=TEXT_PITCH, mark=None, tabs=None, keep_next=True):
    """A paragraph with an exact line height, so its height is known."""
    ppr = "<w:keepNext/>" if keep_next else ""
    if tabs:
        ppr += "<w:tabs>" + "".join(f'<w:tab w:val="left" w:pos="{p}"/>' for p in tabs) + "</w:tabs>"
    ppr += f'<w:spacing w:after="0" w:before="{before}" w:line="{line}" w:lineRule="exact"/>'
    if mark:
        ppr += f"<w:rPr>{mark}</w:rPr>"
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs}</w:p>"


def spacer(height):
    """Empty space of an exact height, used for handwriting room."""
    return para(line=max(20, int(height)))


def text_line(text="", strike=False):
    mark = ("<w:strike/>" if strike else "") + f'<w:sz w:val="{TEXT}"/><w:szCs w:val="{TEXT}"/>'
    return para(value(text, strike=strike), mark=mark)


def borders(b):
    return "<w:tcBorders>" + "".join(
        f'<w:{side} w:val="{b[side][0]}" w:color="{b[side][2]}" w:sz="{b[side][1]}"/>'
        for side in ("top", "left", "bottom", "right")
    ) + "</w:tcBorders>"


def cell(content, width, border=None, shade=None, margins=CELL_MARGIN, valign="top", vmerge=None, span=1):
    top, left, bottom, right = margins
    tcpr = f'<w:tcW w:type="dxa" w:w="{width}"/>'
    if span > 1:
        tcpr += f'<w:gridSpan w:val="{span}"/>'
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
    """A fixed-layout table, so no app resizes its columns to fit text."""
    side = '<w:{0} w:val="single" w:color="auto" w:sz="4"/>'
    return (
        f'<w:tbl><w:tblPr><w:tblW w:type="dxa" w:w="{sum(widths)}"/><w:tblLayout w:type="fixed"/><w:tblBorders>'
        + "".join(side.format(s) for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        + "</w:tblBorders></w:tblPr><w:tblGrid>"
        + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        + "</w:tblGrid>" + "".join(rows) + "</w:tbl>"
    )


def spans(widths, counts):
    """Cell widths for cells spanning the given numbers of grid columns."""
    out, i = [], 0
    for n in counts:
        out.append(sum(widths[i:i + n]))
        i += n
    return out

# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------
def lines(v):
    """A field as a list of text lines."""
    if v is None or v == "":
        return []
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v if str(x) != ""]
    return [x for x in str(v).split("\n") if x != ""]


def s(v):
    return "" if v is None else str(v)


class Column:
    """Paragraphs for one column, with a running height in twips."""

    def __init__(self, width):
        self.width = column_text_width(width)
        self.parts, self.height = [], 0

    def add(self, xml, height):
        self.parts.append(xml)
        self.height += height

    def label(self, title, hint_text="", first=False):
        before = 0 if first else LABEL_GAP
        # The label and its hint wrap together; estimate their combined width.
        width = text_width(title, LABEL, True) + text_width("  ", HINT) + text_width(hint_text, HINT)
        n = max(1, math.ceil(width / self.width))
        runs = label(title) + (run("  ", HINT, font=None) + hint(hint_text) if hint_text else "")
        self.add(para(runs, before=before, line=LABEL_PITCH), before + n * LABEL_PITCH)

    def text(self, items, n_lines, strike_from=None):
        """Text lines, padded with blank lines to n_lines. Returns lines over."""
        used = 0
        for i, t in enumerate(items):
            struck = strike_from is not None and i >= strike_from
            k = wrapped_lines(t, self.width)
            self.add(text_line(t, struck), k * TEXT_PITCH)
            used += k
        for _ in range(used, n_lines):
            self.add(text_line(""), TEXT_PITCH)
        return max(0, used - n_lines)


# ---------------------------------------------------------------------------
# Lab diagrams: BMP fishbone and CBC
# ---------------------------------------------------------------------------
def lab_cell(name, width, text, border=None, vmerge=None):
    content = [para(run(name + " ", HINT, color="777777") + value(text, TEXT), line=TEXT_PITCH)]
    return cell(content, width, border, margins=(0, 30, 0, 20), valign="center", vmerge=vmerge)


FISHBONE_W = [650, 650, 650, 700]
CBC_W = [850, 900, 850]
LAB_ROW = 280  # minimum height of a diagram row


def lab_cell_lines(name, text, width):
    """Lines a diagram cell's label and value take."""
    if not s(text):
        return 1
    room = width - 50 - text_width(name + " ", HINT)  # cell margins 30 + 20
    return wrapped_lines(s(text), max(room, 100))


def diagram_extra_height(rows):
    """Height a diagram grows beyond its minimum, from its wrapped cells.

    rows holds, per row, the line counts of its cells; merged cells that span
    both rows are passed separately as (lines, rows spanned).
    """
    total = 0
    for counts in rows:
        total += max(LAB_ROW, max(counts) * TEXT_PITCH) - LAB_ROW
    return total


def diagram_heights(p, warn):
    """Extra height of the BMP fishbone and CBC when values wrap."""
    m, c = p.get("bmp") or {}, p.get("cbc") or {}
    fw, cw = FISHBONE_W, CBC_W
    bmp_rows = [[lab_cell_lines("Na", m.get("na"), fw[0]), lab_cell_lines("Cl", m.get("cl"), fw[1]),
                 lab_cell_lines("BUN", m.get("bun"), fw[2])],
                [lab_cell_lines("K", m.get("k"), fw[0]), lab_cell_lines("CO2", m.get("co2"), fw[1]),
                 lab_cell_lines("Cr", m.get("cr"), fw[2])]]
    cbc_rows = [[lab_cell_lines("Hgb", c.get("hgb"), cw[1])], [lab_cell_lines("Hct", c.get("hct"), cw[1])]]
    spanning = [lab_cell_lines("Glu", m.get("glu"), fw[3]), lab_cell_lines("WBC", c.get("wbc"), cw[0]),
                lab_cell_lines("Plt", c.get("plt"), cw[2])]
    extra = diagram_extra_height(bmp_rows) + diagram_extra_height(cbc_rows)
    extra += sum(max(0, n * TEXT_PITCH - 2 * LAB_ROW) for n in spanning)
    if any(n > 1 for row_ in bmp_rows + cbc_rows for n in row_) or any(n > 2 for n in spanning):
        warn("a BMP or CBC value is too long for its cell and will wrap; drop standard units, keep signs and dates")
    return extra


def fishbone(m):
    w = FISHBONE_W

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
    w = CBC_W
    hgb = {"top": NONE, "bottom": NONE, "left": LAB, "right": LAB}
    hct = {"top": LAB, "bottom": NONE, "left": LAB, "right": LAB}
    return table(w, [
        row([lab_cell("WBC", w[0], s(c.get("wbc")), vmerge="restart"), lab_cell("Hgb", w[1], s(c.get("hgb")), hgb),
             lab_cell("Plt", w[2], s(c.get("plt")), vmerge="restart")], 280),
        row([lab_cell("", w[0], "", vmerge="continue"), lab_cell("Hct", w[1], s(c.get("hct")), hct),
             lab_cell("", w[2], "", vmerge="continue")], 280),
    ])


# ---------------------------------------------------------------------------
# Package
# ---------------------------------------------------------------------------
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument"


STYLES = (
    f"{XML}<w:styles {W_NS}><w:docDefaults><w:rPrDefault><w:rPr>"
    f'<w:rFonts w:ascii="{FONT}" w:cs="{FONT}" w:eastAsia="{FONT}" w:hAnsi="{FONT}"/>'
    f'<w:sz w:val="{TEXT}"/><w:szCs w:val="{TEXT}"/></w:rPr></w:rPrDefault>'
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


def write_package(path, title, document, header):
    """Write a .docx from the document and header XML, with the shared parts."""
    parts = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": ROOT_RELS,
        "docProps/app.xml": APP,
        "docProps/core.xml": core_xml(title),
        "word/_rels/document.xml.rels": DOC_RELS,
        "word/document.xml": document,
        "word/styles.xml": STYLES,
        "word/settings.xml": SETTINGS,
        "word/header1.xml": header,
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml.encode("utf-8"))
