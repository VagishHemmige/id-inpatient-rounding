# ID Inpatient Rounding (plugin)

This folder is the plugin itself: the part Claude, Codex and Gemini CLI copy
when you install it. It holds one skill, `skills/rounding-sheet/`, plus a
manifest for each app.

The skill builds the Infectious Diseases daily rounding sheet (Word, three
patients per Letter page) or fills it from a patient list. Its script uses
only the Python standard library.

Fill the sheet with real patients only on a tool your institution covers for
protected health information. Personal AI accounts are not covered.

- Website: https://vagishhemmige.github.io/id-inpatient-rounding
- Source and issues: https://github.com/VagishHemmige/id-inpatient-rounding

## License

MIT; see [LICENSE](LICENSE).
