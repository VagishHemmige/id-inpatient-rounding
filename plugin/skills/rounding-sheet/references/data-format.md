# Data format for a filled sheet

One JSON file holds one day's list. Every field is optional. A text field can
be a string, a string with `\n` line breaks, or an array of lines.

```json
{
  "date": "2026-12-21",
  "attending": "Dr. Example",
  "patients": [
    {
      "room": "901A",
      "name": "LAST, First",
      "age": 64,
      "sex": "M",
      "code": "Full",
      "billing": "V3+G",

      "one_liner": "host / immune status, reason for consult",
      "allergies": "drug (reaction)",
      "events": ["24-hour events, one per line"],
      "antimicrobials": {
        "current": ["drug dose route freq, start date, day #"],
        "prior": ["drug start–stop (prints struck through)"]
      },
      "lines_devices": "type, site, date in",

      "vitals": { "tmax": "38.9", "t": "37.1", "hr": 88, "bp": "132/74", "rr": 16, "o2": "97% RA" },
      "bmp": { "na": 136, "k": 4.8, "cl": 99, "co2": 24, "bun": 41, "cr": 6.2, "glu": 182 },
      "cbc": { "wbc": 13.4, "hgb": 9.1, "hct": 28, "plt": 214, "anc": 11.2 },
      "labs": { "crp": 112, "esr": 78, "pct": 0.4, "lactate": 1.1, "crcl": 92, "lfts": "WNL", "levels": "vanc AUC 480" },

      "micro": ["date source: organism (suscept) or PENDING"],
      "imaging": ["date study: key finding"]
    }
  ]
}
```

## Space per section

Typed text is 7 pt and every line has a fixed height, so the script knows how
much each section holds. It estimates line wrapping from Arial's character
widths: the left column holds about 80 characters a line, the right column
about 55.

| Section | Lines | When it's over |
| --- | --- | --- |
| One-liner | 2 | Extra lines come out of the 24-hour events space |
| Allergies | 1 | Same |
| 24-hour events | about 7 | Handwriting space; shrinks to 2 lines to make room for the rest of the column |
| Antimicrobials | 7 | Current first, then prior (struck through), then blank lines. Extra lines come out of the events space |
| Lines / devices | 1 | Same |
| Micro | 6 | Extra lines take imaging's blank lines, then Recs space |
| Imaging | 3 | Extra lines come out of Recs space |
| Recs | the rest, about 10 | Handwriting space; shrinks to 4 lines |
| LFTs, Levels | 2 each | Warns past 2 |
| Paired vitals and labs | one short value each | Warns when a value would push the label beside it out of line |

When a column runs out of space, the script prints a warning such as
`warning: patient 2: micro + imaging is about 3 line(s) too long`. Warnings
name patients by their position in the list only, never by name or room.

`sex` takes `F` or `M`; anything else prints both symbols for circling.
`billing` takes `V2`, `V3` or `G`, or V2 or V3 plus G: `"V3+G"`, `"V3, G"` or
`["V3", "G"]`. Anything else, such as `"V3 no G"` or `"V2+V3"`, checks no box
and warns, so a negation or typo never becomes a checked box.

Keep BMP and CBC values compact: each sits in a small diagram cell, and a
wrapped cell makes the block taller. Drop only what the cell already implies,
such as the standard unit (`"cr": 1.23`, not `"1.23 mg/dL"`). Keep anything
that changes the meaning: comparison signs (`"plt": "<5"` is not `"plt": 5`),
a non-standard unit, or a date when the value isn't today's. If a value can't
fit without losing that, leave it long, accept the warning, and tell the user
which patient and value is over.

The script also warns when a header field (room, name, age, code status) or a
paired lab value is too long for its cell, because a wrapped cell makes the
block taller.
