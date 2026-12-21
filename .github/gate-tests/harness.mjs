// Runs the review gate's own script, taken from the workflow file, with
// mocked GitHub calls. Nothing here talks to GitHub.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const workflowPath = fileURLToPath(
  new URL("../workflows/chatgpt-review-gate.yaml", import.meta.url)
);

// The block under `script: |`, with its indentation removed. Every line of
// the block is more indented than the `script:` key, or blank.
export function extractScript(yaml) {
  const lines = yaml.split(/\r?\n/);
  const start = lines.findIndex(l => /^\s*script:\s*\|\s*$/.test(l));
  if (start < 0) throw new Error("no `script: |` block in the workflow");
  const keyIndent = lines[start].match(/^\s*/)[0].length;
  const block = [];
  for (const line of lines.slice(start + 1)) {
    if (line.trim() !== "" && line.match(/^\s*/)[0].length <= keyIndent) break;
    block.push(line);
  }
  const indent = Math.min(
    ...block.filter(l => l.trim()).map(l => l.match(/^\s*/)[0].length)
  );
  return block.map(l => l.slice(indent)).join("\n");
}

// GATE_SCRIPT points at a replacement script (used by mutate.mjs).
export function loadScript() {
  if (process.env.GATE_SCRIPT) return readFileSync(process.env.GATE_SCRIPT, "utf8");
  return extractScript(readFileSync(workflowPath, "utf8"));
}

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;

// pr: the object pulls.get returns; comments and events: what the API lists;
// failOn: name of a call that throws, to imitate an API error
// ("createCommitStatus" fails the first status write, "createCommitStatus:2"
// the second, and so on).
// calls records every read with its parameters, so tests can check which
// repository and pull request the script asked for.
export async function runGate({
  script = loadScript(), owner, repo, payload, pr,
  comments = [], events = [], failOn = null
}) {
  const statuses = [];
  const calls = [];
  const log = [];
  const call = (name, value) => async params => {
    calls.push({ name, params });
    if (failOn === name) throw new Error(`mocked failure in ${name}`);
    return value;
  };
  const listComments = call("listComments", structuredClone(comments));
  const listEvents = call("listEvents", structuredClone(events));
  const getPr = call("pulls.get", { data: structuredClone(pr) });
  const github = {
    rest: {
      pulls: { get: getPr },
      issues: { listComments, listEvents },
      repos: {
        createCommitStatus: async s => {
          const n = statuses.length + 1;
          if (failOn === "createCommitStatus" || failOn === `createCommitStatus:${n}`) {
            throw new Error(`mocked failure of status write ${n}`);
          }
          statuses.push(s);
          return { data: {} };
        }
      }
    },
    paginate: async (fn, params) => fn(params)
  };
  const context = {
    payload,
    repo: { owner, repo },
    sha: "0000000000000000000000000000000000000000"
  };
  const core = {
    info: m => log.push(m),
    warning: m => log.push(m),
    setFailed: m => log.push(m)
  };
  let error = null;
  try {
    await new AsyncFunction("github", "context", "core", script)(github, context, core);
  } catch (e) {
    error = e;
  }
  const final = {};
  for (const s of statuses) final[s.context] = s;
  return { statuses, final, calls, log, error };
}
