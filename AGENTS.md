# Instructions for AI agents working in this repository

- **No patient data, ever.** Don't add real names, MRNs, dates of birth,
  rooms or clinical details of real people to any file, commit, issue or pull
  request. Test and example data must be obviously fictional (names such as
  `TESTPATIENT, Alpha`).
- **Don't commit generated files.** `.docx` and `.pdf` are gitignored. Built
  sheets are attached to GitHub releases by `.github/workflows/release.yml`.
- **The script is the source of truth.** Change the layout in
  `plugin/skills/rounding-sheet/scripts/rounding_sheet.py`, render the blank
  sheet and look at it, then update `LAYOUT_SHA256` in
  `tests/test_rounding_sheet.py` with the hash the failing test prints.
- **Standard library only.** The script must run with plain Python 3.8+ so it
  works in Claude, ChatGPT and Gemini sandboxes without installing anything.
- **Versions.** When the version changes, change it in all four manifests
  under `plugin/` and in the site pages' "Written for" lines.
  `python3 .github/scripts/check_versions.py` checks them.
- **Changes go through pull requests** to `main`.
