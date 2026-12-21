// Mutation check: removes or weakens each safeguard in the gate's script in
// turn and confirms that gate.test.mjs then fails. A mutation whose text is
// no longer in the script is reported as an error, so this list has to be
// updated when the script changes. Run with
//   node .github/gate-tests/mutate.mjs
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { extractScript, workflowPath } from "./harness.mjs";

const mutations = [
  ["comments from untrusted accounts count",
    "trusted.has(c.author_association) &&", ""],
  ["ChatGPT review of any commit counts",
    "lines.some(l => headMarker.test(l))", "lines.some(l => anyMarker.test(l))"],
  ["this repository's ChatGPT headings rejected",
    "|ChatGPT (review|re-review|follow-up)(?![A-Za-z])", ""],
  ["ChatGPT heading matches longer words",
    "ChatGPT (review|re-review|follow-up)(?![A-Za-z])", "ChatGPT (review|re-review|follow-up)"],
  ["ChatGPT review needs no heading",
    "(heading.test(firstOf(lines)) || anyMarker.test(lines[0])) &&", ""],
  ["Gemini and Claude reviews need no heading",
    "return headingPattern.test(firstOf(lines)) &&", "return true &&"],
  ["Gemini and Claude markers match any PR, repository or commit",
    "lines.some(l => l.toLowerCase() === marker)",
    "lines.some(l => l.toLowerCase().startsWith(marker.split(\":\")[0]))"],
  ["Claude heading matches longer words",
    "Automated review by Claude(?![A-Za-z])", "Automated review by Claude"],
  ["Claude review checked against Gemini's marker",
    "\"claude-pr-review\"", "\"antigravity-pr-review\""],
  ["reviews before a retarget count",
    "Date.parse(c.created_at) > since", "true"],
  ["closed PRs publish statuses",
    "if (pr.state !== \"open\") {", "if (false) {"],
  ["no pending reset at the start",
    "await setStatus(r.context, \"pending\", `Checking ${short}`);", ""],
  ["statuses set on context.sha",
    "const sha = pr.head.sha;", "const sha = context.sha;"],
  ["author line honoured from untrusted PR openers",
    "if (!trusted.has(pr.author_association)) {", "if (false) {"],
  ["several author lines allowed",
    "if (found.length > 1) {", "if (false) {"],
  ["review markers read inside fenced code",
    "unfencedLines(body).map(l => l.trimEnd())", "body.split(/\\r?\\n/).map(l => l.trimEnd())"],
  ["indented marker lines count",
    "unfencedLines(body).map(l => l.trimEnd())", "unfencedLines(body).map(l => l.trim())"],
  ["author line read inside fenced code",
    "fence = open[1] ?? open[2];", ""],
  ["a closing fence may have text after it",
    "const fenceClose = /^ {0,3}(`{3,}|~{3,})\\s*$/;",
    "const fenceClose = /^ {0,3}(`{3,}|~{3,})/;"],
  ["a shorter fence closes a longer one",
    "close[1].length >= fence.length", "true"],
  ["an opening backtick fence may contain backticks",
    "(`{3,})[^`]*", "(`{3,}).*"],
  ["only letters are read as a name",
    "pr-author\\s*:(.*?)-->", "pr-author\\s*:\\s*([A-Za-z]*)\\s*-->"],
  ["only known names are counted",
    "if (m) found.push(m[1].trim().toLowerCase());",
    "if (m && [\"claude\", \"chatgpt\", \"gemini\"].includes(m[1].trim().toLowerCase())) found.push(m[1].trim().toLowerCase());"],
  ["author line read from indented code",
    "/^ {0,3}<!--\\s*pr-author", "/^\\s*<!--\\s*pr-author"],
  ["author line need not stand alone",
    "-->\\s*$/i", "-->/i"],
  ["exemption reported as a review",
    "description = `Exempt: written by ${r.name}`;", "description = `Reviewed ${short}`;"],
  ["author's own review overrides the exemption",
    "if (r.key === author.key) {",
    "if (r.key === author.key && !reviewedBy(reviewTests[r.key])) {"]
];

const testFile = fileURLToPath(new URL("./gate.test.mjs", import.meta.url));
const original = extractScript(readFileSync(workflowPath, "utf8"));
const dir = mkdtempSync(join(tmpdir(), "gate-mutants-"));
const run = scriptPath => spawnSync(process.execPath, ["--test", testFile], {
  env: { ...process.env, GATE_SCRIPT: scriptPath }, encoding: "utf8"
});

let problems = 0;
const basePath = join(dir, "original.js");
writeFileSync(basePath, original);
if (run(basePath).status !== 0) {
  console.error("gate.test.mjs fails on the unmutated script; fix that first");
  process.exit(1);
}
for (const [label, find, replace] of mutations) {
  const count = original.split(find).length - 1;
  if (count !== 1) {
    console.error(`ERROR  ${label}: text found ${count} times`);
    problems++;
    continue;
  }
  const path = join(dir, "mutant.js");
  writeFileSync(path, original.replace(find, replace));
  const caught = run(path).status !== 0;
  console.log(`${caught ? "caught " : "MISSED "} ${label}`);
  if (!caught) problems++;
}
rmSync(dir, { recursive: true, force: true });
console.log(`${mutations.length - problems} of ${mutations.length} mutations caught`);
process.exit(problems ? 1 : 0);
