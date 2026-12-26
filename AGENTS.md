# Instructions for AI agents working in this repository

- **No patient data, ever.** Don't add real names, MRNs, dates of birth,
  rooms or clinical details of real people to any file, commit, issue or pull
  request. Test and example data must be obviously fictional (names such as
  `TESTPATIENT, Alpha`).
  `python3 .github/scripts/check_no_patient_data.py` runs in CI on every
  commit of a pull request; run it before pushing. If it flags fictional
  data, make the example more obviously fictional rather than weakening it.
- **Don't commit generated files.** `.docx` and `.pdf` are gitignored. Built
  sheets are attached to GitHub releases by `.github/workflows/release.yml`.
- **The script is the source of truth.** Change the layout in
  `plugin/skills/rounding-sheet/scripts/rounding_sheet.py` (fonts, line
  heights, lab diagrams and the Word package are shared in `sheet_common.py`
  beside it), render the blank sheet and look at it, then update
  `LAYOUT_SHA256` in `tests/test_rounding_sheet.py` with the hash the failing test prints.
  The new-consult sheet works the same way with
  `plugin/skills/new-consult/scripts/new_consult_sheet.py` and
  `tests/test_new_consult_sheet.py`. Each skill has its own copy of
  `sheet_common.py`; change every copy together (`tests/test_shared_copies.py`
  checks).
- **Standard library only.** The script must run with plain Python 3.8+ so it
  works in Claude, ChatGPT and Gemini sandboxes without installing anything.
- **Versions.** When the version changes, change it in all four manifests
  under `plugin/` and in the site pages' "Written for" lines.
  `python3 .github/scripts/check_versions.py` checks them.
- **Changes go through pull requests** to `main`.

## Documents

- When recreating an existing document, match its appearance, dimensions,
  typography, spacing, alignment and pagination as closely as possible,
  unless the change deliberately revises the layout.
- Generate documents from code so they can be rebuilt. Keep one source of
  truth for shared components.
- Render every generated document and look at it. Code that runs without
  errors doesn't prove the document is right.
- Check blank and filled documents, including realistic amounts of clinical
  information and unusually long entries.
- Consider printing, handwriting space, legibility, and use on screens and
  tablets.
- Keep the website and documentation in step with what the plugin actually
  does. Label features as implemented, tested, experimental or planned.

## Testing

- Use realistic fictional cases that match the length and complexity of real
  inpatient records.
- Cover ordinary workflows and hard cases: incomplete records, conflicting
  information, multiple organisms, changing antimicrobial regimens, pending
  results and long stays.
- Test over time where it matters. A workflow that works on hospital day 1
  can fail after a week of accumulated information.
- Judge clinical accuracy, information lost, usability, time, number of
  interactions and how much manual correction is needed.
- Test single components and whole workflows. When using separate agents to
  play users or reviewers, give each only what its role would know.
- Record reproducible failures, and separate plugin defects from limits of the
  model or platform.
- Installing and using the plugin on each platform is the real test. Don't
  claim a platform works just because the code or manifest looks compatible.

## Pull requests

- Identify assistant authorship in the PR body with one line of its own,
  `<!-- pr-author: claude -->` (or `chatgpt`, `gemini`), so the other
  assistants review the PR. A PR the maintainer writes carries no author line.
- Use the family name, not the tool's: `claude` for Claude and Claude Code,
  `chatgpt` for ChatGPT and Codex, `gemini` for Gemini and Antigravity.

## Review gate

`.github/workflows/chatgpt-review-gate.yaml` sets three statuses on each
pull request's head commit: `ChatGPT review`, `Gemini review` and
`Claude review`. Each stays pending until that assistant's review of that
exact commit is posted as a PR comment by an account with write access. The
assistant named in the `pr-author` line is exempt ("Exempt: written by ...").
Every push needs new reviews.

A review comment counts only if its first line is the heading and one line of
its own, starting at column one, is exactly the marker. SHAs are the full 40
characters.

| Assistant | First line | Marker line |
|---|---|---|
| ChatGPT | `**ChatGPT review · …**`, `**ChatGPT re-review** · …`, `**ChatGPT follow-up · …**` or `**Automated ChatGPT review**` (bold or a Markdown heading) | `<!-- id-rounding-review:<head sha>:<base sha> -->` |
| Gemini (Antigravity) | `Automated review by Antigravity (Gemini)` (may be bold, italic or quoted with `>`) | `<!-- antigravity-pr-review:VagishHemmige/id-inpatient-rounding:<PR number>:<head sha> -->` |
| Claude | `Automated review by Claude` (may be bold, italic or quoted with `>`) | `<!-- claude-pr-review:VagishHemmige/id-inpatient-rounding:<PR number>:<head sha> -->` |

For example, a Claude review of PR 21 at head `0123…cdef` starts with
`> *Automated review by Claude*` and contains the line
`<!-- claude-pr-review:VagishHemmige/id-inpatient-rounding:21:0123456789abcdef0123456789abcdef01234567 -->`.
A reply that quotes a review, a review of an earlier commit, or a marker
inside a fenced code block or indented (as under a list item) doesn't count.
After a PR is retargeted (even away and back to the same base), only reviews
posted later count; push a new commit to get fresh ones.
The workflow's header comment is the full specification and
`.github/gate-tests/` tests it (`node --test .github/gate-tests/gate.test.mjs`).

## Code Review Rules

These apply to automatic reviews by Codex, and to any agent asked to review a
pull request.

- Skip a pull request whose body names you in its `pr-author` line (see
  Pull requests above): self-review is not independent review. Review every
  other pull request, including those with no author line.
- Use the review rules on the target branch. A pull request that changes these
  rules is reviewed under the ones already on the target branch.
- Review the whole change the first time. On later commits, look at what is
  new, what it affects downstream, and whether earlier findings were fixed.
  Don't repeat a finding that is unchanged since your last review.
- Consider clinical correctness, fidelity to the source, privacy, patient
  separation, usability, document layout, maintainability, cross-platform
  support, tests, documentation and packaging, as they apply.
- Check each finding against the code. Where you can, run the tests and look
  at the generated documents, using fictional data only.
- Separate defects the change introduces from earlier limitations, deliberate
  design decisions and unfinished work. Match the depth of review to the size
  and risk of the change; an intermediate pull request doesn't have to be
  release-ready.
- For each finding give its severity, location, consequence and a suggested
  fix. Keep important defects apart from optional improvements.
- Say what you checked and what you couldn't verify.
- Make sure the commit you reviewed is still the latest before you post.
- Only comment. Don't push commits, approve, merge or close pull requests. The
  maintainer decides which findings to act on.
