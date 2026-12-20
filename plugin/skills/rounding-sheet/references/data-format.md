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
      "billing": "V3",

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
      "cbc": { "wbc": 13.4, "hgb": 9.1, "hct": 28, "plt": 214 },
      "labs": { "crp": 112, "esr": 78, "pct": 0.4, "lactate": 1.1, "lfts": "WNL", "levels": "vanc trough 15" },

      "micro": ["date source: organism (suscept) or PENDING"],
      "imaging": ["date study: key finding"]
    }
  ]
}
```

## Space per section

These are the blank lines the template gives each section. Text past them
uses space from elsewhere in the block, and the script warns when the block
would grow.

| Section | Lines | Notes |
| --- | --- | --- |
| One-liner | 2 | Extra lines come out of the 24-hour events space |
| Allergies | 1 | Same |
| 24-hour events | about 10 | Shared with any overflow from the left column |
| Current antimicrobials | 3 | |
| Prior antimicrobials | 1 | Struck through |
| Lines / devices | 1 | |
| Micro + imaging | 9 together | Micro gets 3, imaging 6; micro overflow takes imaging lines |

The left column fits about 95 characters a line and the right column about 75.

`sex` takes `F` or `M`; anything else prints both symbols for circling.
`billing` takes `V2`, `V3` or `G`; anything else leaves all boxes empty.
