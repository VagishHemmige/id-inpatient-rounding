# ID Inpatient Rounding

Tools for an Infectious Diseases consult service's daily rounds, packaged as a
plugin for Claude, ChatGPT/Codex and Gemini.

The first tool is the **daily rounding sheet**: one Letter page with three
patient blocks (header, typed background, vitals and lab fishbones, micro,
imaging and recs). Print it blank, or ask the assistant to fill one block per
patient from your list. History and physical (H&P) templates are planned next.

**Website:** https://vagishhemmige.github.io/id-inpatient-rounding

> **Patient data.** This repository contains no patient data and must never
> contain any; the sample patients are made up. Fill the sheet with real
> patients only on a tool your institution covers for protected health
> information, such as one under a HIPAA business associate agreement.
> Personal Claude, ChatGPT or Gemini accounts are not covered. See the
> [Patient data](https://vagishhemmige.github.io/id-inpatient-rounding/privacy.html)
> page.

## Get the blank sheet

Download `ID_rounding_sheet.docx` from the
[latest release](https://github.com/VagishHemmige/id-inpatient-rounding/releases/latest).

Or build it yourself with Python 3.8 or later and nothing else installed:

```bash
python3 plugin/skills/rounding-sheet/scripts/rounding_sheet.py --out ID_rounding_sheet.docx
python3 plugin/skills/rounding-sheet/scripts/rounding_sheet.py \
  --data plugin/skills/rounding-sheet/examples/sample_patients.json --out sample.docx
```

## Install the plugin

This repository is its own plugin marketplace.

- **Claude app** (web, desktop, Cowork): Settings → Customize → Plugins → Add → Add marketplace → `VagishHemmige/id-inpatient-rounding`
- **Claude Code:** `claude plugin install id-inpatient-rounding --marketplace VagishHemmige/id-inpatient-rounding`
- **Codex:** `codex plugin marketplace add VagishHemmige/id-inpatient-rounding`, then `codex plugin add id-inpatient-rounding@id-inpatient-rounding`
- **ChatGPT:** ask Plugin Creator to create a plugin from the `plugin/` folder of this repository
- **Gemini (web and Mac app):** upload `plugin/skills/rounding-sheet/` via Customize → Skills → Create → Upload
- **Gemini CLI:** clone this repository and run `gemini extensions install ./plugin`

None of these routes has been tried with this plugin yet. Full steps are on
the [Install page](https://vagishhemmige.github.io/id-inpatient-rounding/install.html).

## What's in the repository

| Path | What it is |
|---|---|
| `plugin/` | The plugin, and the only folder an install copies: the `rounding-sheet` skill (`SKILL.md`, the generator script, the data format and a fictional sample), a manifest for each app, and a copy of the license |
| `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json` | Marketplace files that point Claude and Codex at `plugin/` |
| `tests/` | Tests for the generator, including a fingerprint of the approved blank layout |
| `site/` | Source of the website |
| `copilot/` | Notes for a future Microsoft 365 Copilot version |
| `.github/` | Checks every pull request, publishes the website, and builds release files |

`plugin/skills/rounding-sheet/scripts/rounding_sheet.py` is the source of truth
for the layout, with the parts the planned new-consult sheet will share
(fonts, line heights, lab diagrams, the Word package) in `sheet_common.py`
beside it. Generated `.docx` files are never committed: pushing a version
tag such as `v0.1.0` builds the blank sheet and a fictional sample and attaches
them to a GitHub release.

When the version changes, change it in all four manifests under `plugin/`
(`plugin.json`, `.codex-plugin/plugin.json`, `.claude-plugin/plugin.json` and
`gemini-extension.json`) and in the site pages' "Written for" lines. A check on
every pull request fails if the manifests differ.

## Before you rely on it

The plugin fills a form; it does not check clinical facts. Review a filled
sheet as you would a colleague's handoff. Version 0.1.0 is early and has been
used only by the maintainer.

## License

MIT; see [LICENSE](LICENSE).
