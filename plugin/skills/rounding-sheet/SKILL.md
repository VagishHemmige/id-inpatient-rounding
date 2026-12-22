---
name: rounding-sheet
description: Build or fill the Infectious Diseases daily rounding sheet, a Word file with three patient blocks per Letter page. Use when asked for the ID rounding sheet, a blank rounding template, or to fill today's rounding sheets from a patient list, census or notes.
---

# ID daily rounding sheet

This skill makes the ID consult team's daily rounding sheet as a .docx file.
Each Letter page holds three patient blocks. The layout lives in
`scripts/rounding_sheet.py`, which writes the Word file with the Python
standard library, so the printed sheet comes out the same every time and
nothing needs installing.

## Before you fill anything: patient data

Fill the sheet with real patient information only when this conversation runs
on a tool the user's institution covers for protected health information, such
as one under a HIPAA business associate agreement. If you can't tell, ask
before you use real data. Never save a filled sheet or a patient data file
inside this plugin's folder or any Git repository.

## Blank template

```bash
python3 scripts/rounding_sheet.py --out ID_rounding_sheet.docx
```

## Filled sheet

1. Turn the user's list or notes into a JSON file that follows
   [the data format](references/data-format.md). Write it outside any
   repository, such as the output folder or a temp folder.
   [The sample](examples/sample_patients.json) shows every field with made-up
   values.
2. Keep each field short. The left column fits about 80 characters a line
   and the right column about 55, at 7 pt. Use standard abbreviations rather
   than full sentences. The data format lists how many lines each section
   holds.
3. Run:

   ```bash
   python3 scripts/rounding_sheet.py --data /path/to/patients.json --out /path/to/rounds_YYYY-MM-DD.docx
   ```

4. Read any `warning:` lines. Each names a patient by position in the list
   (patient 1 is the first). There are two kinds:
   - **Space warnings** (a column, section, header field or value is too long).
     Shorten that patient's wording and run again, because an overfull block
     pushes the next block onto another page. Keep dates, specimens,
     negations, comparison signs (`<5` is not `5`), pending versus final
     status and current versus stopped therapy; if it still can't fit faithfully, tell the user which patient
     and section is over instead of dropping content.
   - **Billing warnings** (the billing value isn't V2, V3, G or V2/V3 plus G).
     Don't pick a code to make the warning go away. Leave billing out of the
     JSON, so its boxes print blank, and tell the user it needs their choice.
5. If you can, render the file to PDF or an image and look at it before you
   hand it over (for example `soffice --headless --convert-to pdf`).
6. Give the user the .docx.

Patients fill blocks in the order given, three per page. The last page is
padded with blank blocks for new consults; pass `--no-pad` to skip that.

Don't invent values. A field that isn't in the user's material stays out of
the JSON, and prints blank for handwriting on rounds.

## What gets filled

- Header: room, name, age, sex (`F` or `M` shows one symbol), code status, and
  billing (each of `V2`, `V3` and `G` given is checked, for example `V3+G`).
- Left column (typed background): one-liner, allergies, 24-hour events,
  antimicrobials (current, then prior printed struck through), and lines or
  devices.
- Middle column: Tmax, vitals, BMP fishbone, CBC, CRP, ESR, procalcitonin,
  lactate, ANC, CrCl, LFTs and drug levels.
- Right column: micro and imaging.
- Recs and the sign-off, OPAT and clinic follow-up boxes stay blank for
  handwriting.

## Changing the layout

The sheet's layout constants (lines per section, column grid, page margins)
are at the top of `scripts/rounding_sheet.py`. Fonts, line heights, the lab
diagrams and the Word package are in `scripts/sheet_common.py`, which the
script imports from the same folder; keep the two files together. After a change, rebuild
the blank template, render it, and check that the page still holds three
blocks. In the repository, a layout change also updates the layout fingerprint
in `tests/test_rounding_sheet.py`.
