// Tests for .github/workflows/chatgpt-review-gate.yaml. Run with
//   node --test .github/gate-tests/
// The three constants below hold this repository's own values. Copies in
// the sibling repositories may differ in other ways too, to suit their needs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runGate } from "./harness.mjs";

const OWNER = "VagishHemmige";
const REPO = "id-inpatient-rounding";
const CHATGPT_MARKER = "id-rounding-review";

const HEAD = "5d42290cc2f57165f7cc3d1ac7a1bb44e18f62c6";
const EARLIER = "b5553dd090bb695e60a87f715c6b13c452f27fa8";
const NUMBER = 138;
const CONTEXTS = ["ChatGPT review", "Gemini review", "Claude review"];

const raw = JSON.parse(
  readFileSync(new URL("./fixtures/comments.json", import.meta.url), "utf8")
);
const fixture = name => {
  const c = raw[name];
  const body = c.body.join("\n")
    .replaceAll("usrds-automated-review", CHATGPT_MARKER)
    .replaceAll("VagishHemmige/usRds", `${OWNER}/${REPO}`);
  return { author_association: c.author_association, created_at: c.created_at, body };
};
const edit = (c, change) => ({ ...c, ...change });
const allHead = () => ["chatgpt_head", "gemini_head", "claude_head"].map(fixture);

const makePr = ({ body = "", state = "open", association = "OWNER", sha = HEAD } = {}) => ({
  number: NUMBER, state, body, author_association: association, head: { sha }
});
const prPayload = pr => ({ pull_request: { number: pr.number } });

async function gate({ pr = makePr(), comments = [], events = [], payload, failOn } = {}) {
  return runGate({
    owner: OWNER, repo: REPO, pr, comments, events, failOn,
    payload: payload ?? prPayload(pr)
  });
}
const states = r => Object.fromEntries(
  CONTEXTS.map(c => [c, r.final[c] && [r.final[c].state, r.final[c].description]])
);
const reviewed = ["success", "Reviewed 5d42290"];
const waiting = ["pending", "Waiting for the review of 5d42290"];
const exempt = name => ["success", `Exempt: written by ${name}`];

// Reviews of the head ------------------------------------------------------

test("three reviews of the head commit: all three succeed", async () => {
  const r = await gate({ comments: allHead() });
  assert.equal(r.error, null);
  assert.deepEqual(states(r), {
    "ChatGPT review": reviewed, "Gemini review": reviewed, "Claude review": reviewed
  });
});

test("no reviews: all three wait", async () => {
  const r = await gate();
  assert.deepEqual(states(r), {
    "ChatGPT review": waiting, "Gemini review": waiting, "Claude review": waiting
  });
});

test("statuses are set on the PR's head commit, not the base", async () => {
  const r = await gate({ comments: allHead() });
  assert.ok(r.statuses.length > 0);
  assert.ok(r.statuses.every(s => s.sha === HEAD));
});

test("ChatGPT review with a Markdown heading, or the marker first, counts", async () => {
  const hashed = edit(fixture("chatgpt_head"), {
    body: fixture("chatgpt_head").body.replace("**Automated ChatGPT review**", "## Automated ChatGPT review (gpt)")
  });
  const markerFirst = edit(fixture("chatgpt_head"), {
    body: fixture("chatgpt_head").body.split("\n").slice(2).join("\n")
  });
  assert.equal(states(await gate({ comments: [hashed] }))["ChatGPT review"][0], "success");
  assert.equal(states(await gate({ comments: [markerFirst] }))["ChatGPT review"][0], "success");
});

test("reviews of an earlier head do not count", async () => {
  const r = await gate({ comments: ["chatgpt_earlier", "gemini_earlier"].map(fixture).concat(
    edit(fixture("claude_head"), { body: fixture("claude_head").body.replaceAll(HEAD, EARLIER) })
  ) });
  assert.deepEqual(states(r), {
    "ChatGPT review": waiting, "Gemini review": waiting, "Claude review": waiting
  });
});

test("Claude review counts only for the current head", async () => {
  const pr = makePr({ sha: EARLIER });
  const r = await gate({ pr, comments: [fixture("claude_head")] });
  assert.equal(r.final["Claude review"].state, "pending");
  assert.equal(r.final["Claude review"].sha, EARLIER);
});

test("a reply carrying markers but no heading does not count", async () => {
  const r = await gate({ comments: [fixture("reply_with_markers")] });
  assert.deepEqual(states(r), {
    "ChatGPT review": waiting, "Gemini review": waiting, "Claude review": waiting
  });
});

test("a reply quoting the reviews does not count", async () => {
  const r = await gate({ comments: [fixture("reply_quoting_reviews")] });
  assert.deepEqual(states(r), {
    "ChatGPT review": waiting, "Gemini review": waiting, "Claude review": waiting
  });
});

test("a marker naming another PR or another repository does not count", async () => {
  for (const [from, to] of [
    [`${REPO}:${NUMBER}:`, `${REPO}:${NUMBER + 1}:`],
    [`${OWNER}/${REPO}:`, `${OWNER}/otherRepo:`]
  ]) {
    const comments = ["gemini_head", "claude_head"].map(fixture)
      .map(c => edit(c, { body: c.body.replace(from, to) }));
    const r = await gate({ comments });
    assert.equal(r.final["Gemini review"].state, "pending", to);
    assert.equal(r.final["Claude review"].state, "pending", to);
  }
});

test("Gemini and Claude markers match ignoring case", async () => {
  const comments = ["gemini_head", "claude_head"].map(fixture)
    .map(c => edit(c, { body: c.body.replace(`${OWNER}/${REPO}`, `${OWNER}/${REPO}`.toLowerCase()) }));
  const r = await gate({ comments });
  assert.equal(r.final["Gemini review"].state, "success");
  assert.equal(r.final["Claude review"].state, "success");
});

test("Claude heading: plain, bold, italic or quoted; not a longer word", async () => {
  const base = fixture("claude_head");
  const withFirst = first => edit(base, { body: [first, ...base.body.split("\n").slice(1)].join("\n") });
  for (const first of [
    "Automated review by Claude",
    "**Automated review by Claude**",
    "_Automated review by Claude (Opus)_",
    "> *Automated review by Claude — AI-assisted review note*"
  ]) {
    const r = await gate({ comments: [withFirst(first)] });
    assert.equal(r.final["Claude review"].state, "success", first);
  }
  for (const first of ["Automated review by Claudette", "Review by Claude", "> > *Automated review by Claude*"]) {
    const r = await gate({ comments: [withFirst(first)] });
    assert.equal(r.final["Claude review"].state, "pending", first);
  }
});

test("comments from untrusted accounts do not count", async () => {
  for (const association of ["CONTRIBUTOR", "NONE", "FIRST_TIME_CONTRIBUTOR"]) {
    const comments = allHead().map(c => edit(c, { author_association: association }));
    const r = await gate({ comments });
    assert.deepEqual(states(r), {
      "ChatGPT review": waiting, "Gemini review": waiting, "Claude review": waiting
    }, association);
  }
});

test("after a retarget, only reviews posted later count", async () => {
  const before = [{ event: "base_ref_changed", created_at: "2026-11-30T00:10:00Z" }];
  const after = [{ event: "base_ref_changed", created_at: "2026-11-29T23:50:00Z" }];
  assert.deepEqual(Object.values(states(await gate({ comments: allHead(), events: before }))),
    [waiting, waiting, waiting]);
  assert.deepEqual(Object.values(states(await gate({ comments: allHead(), events: after }))),
    [reviewed, reviewed, reviewed]);
});

// Events and payloads ---------------------------------------------------------

test("closed PR: no status at all, not even pending", async () => {
  for (const state of ["closed"]) {
    const r = await gate({ pr: makePr({ state }), comments: allHead() });
    assert.equal(r.error, null);
    assert.deepEqual(r.statuses, []);
  }
});

test("issue_comment and workflow_dispatch payloads find the PR", async () => {
  for (const payload of [
    { issue: { number: NUMBER, pull_request: {} }, comment: { id: 1 } },
    { inputs: { pr: String(NUMBER) } }
  ]) {
    const r = await gate({ payload, comments: allHead() });
    assert.equal(r.error, null);
    assert.deepEqual(Object.values(states(r)), [reviewed, reviewed, reviewed]);
  }
});

test("every read names this repository and this PR, for every payload", async () => {
  for (const payload of [
    { pull_request: { number: NUMBER } },
    { issue: { number: NUMBER, pull_request: {} } },
    { inputs: { pr: String(NUMBER) } }
  ]) {
    const r = await gate({ payload, comments: allHead() });
    assert.deepEqual(r.calls.map(c => c.name), ["pulls.get", "listComments", "listEvents"]);
    for (const { name, params } of r.calls) {
      assert.equal(params.owner, OWNER, name);
      assert.equal(params.repo, REPO, name);
      assert.equal(params.pull_number ?? params.issue_number, NUMBER, name);
    }
    assert.ok(r.statuses.every(s => s.owner === OWNER && s.repo === REPO));
  }
});

// Pending first -----------------------------------------------------------------

test("each run sets all three statuses to pending before any result", async () => {
  const r = await gate({ comments: allHead() });
  assert.deepEqual(r.statuses.slice(0, 3).map(s => [s.context, s.state]),
    CONTEXTS.map(c => [c, "pending"]));
  assert.equal(r.statuses.length, 6);
});

test("a run that fails after the reset leaves no success behind", async () => {
  for (const failOn of ["listComments", "listEvents"]) {
    const r = await gate({ comments: allHead(), failOn, pr: makePr({ body: "<!-- pr-author: claude -->" }) });
    assert.ok(r.error, failOn);
    assert.deepEqual(CONTEXTS.map(c => r.final[c]?.state), ["pending", "pending", "pending"], failOn);
  }
});

test("a run that fails before the reset changes nothing (documented limit)", async () => {
  // Earlier statuses on the commit, successes included, are left as they were.
  for (const failOn of ["pulls.get", "createCommitStatus"]) {
    const r = await gate({ comments: allHead(), failOn });
    assert.ok(r.error, failOn);
    assert.deepEqual(r.statuses, [], failOn);
  }
});

test("a pending write that fails leaves only the earlier contexts reset", async () => {
  // The contexts not yet reset keep their previous state (documented limit).
  for (const [n, reset] of [[2, ["ChatGPT review"]], [3, ["ChatGPT review", "Gemini review"]]]) {
    const r = await gate({ comments: allHead(), failOn: `createCommitStatus:${n}` });
    assert.ok(r.error, String(n));
    assert.deepEqual(r.statuses.map(s => [s.context, s.state]),
      reset.map(c => [c, "pending"]), String(n));
  }
});

// Author line -------------------------------------------------------------------

test("each author is exempted from its own review only", async () => {
  for (const [key, name, context] of [
    ["claude", "Claude", "Claude review"],
    ["chatgpt", "ChatGPT", "ChatGPT review"],
    ["gemini", "Gemini", "Gemini review"]
  ]) {
    const r = await gate({ pr: makePr({ body: `Summary.\n\n<!-- pr-author: ${key} -->\n` }) });
    for (const c of CONTEXTS) {
      assert.deepEqual(states(r)[c], c === context ? exempt(name) : waiting, `${key}: ${c}`);
    }
  }
});

test("an exemption is never reported as a review", async () => {
  // Claude wrote the PR and a Claude review of the head exists too.
  const r = await gate({ pr: makePr({ body: "<!-- pr-author: claude -->" }), comments: allHead() });
  assert.deepEqual(states(r), {
    "ChatGPT review": reviewed, "Gemini review": reviewed, "Claude review": exempt("Claude")
  });
  for (const s of r.statuses) {
    assert.ok(!(s.description.startsWith("Exempt") && s.state !== "success"));
    assert.ok(!(s.context === "Claude review" && s.description.startsWith("Reviewed")));
  }
});

test("no author line: nobody is exempt", async () => {
  const r = await gate({ pr: makePr({ body: "Written by the maintainer.\n" }), comments: [fixture("chatgpt_head")] });
  assert.deepEqual(states(r), {
    "ChatGPT review": reviewed, "Gemini review": waiting, "Claude review": waiting
  });
});

test("an edit that changes the author line changes the exemption", async () => {
  const comments = [fixture("gemini_head")];
  const first = await gate({ pr: makePr({ body: "<!-- pr-author: claude -->" }), comments });
  assert.deepEqual(states(first)["Claude review"], exempt("Claude"));
  assert.deepEqual(states(first)["ChatGPT review"], waiting);
  const second = await gate({ pr: makePr({ body: "<!-- pr-author: chatgpt -->" }), comments });
  assert.deepEqual(states(second), {
    "ChatGPT review": exempt("ChatGPT"), "Gemini review": reviewed, "Claude review": waiting
  });
  const removed = await gate({ pr: makePr({ body: "No author line now." }), comments });
  assert.deepEqual(states(removed)["ChatGPT review"], waiting);
});

test("author line: letter case and spacing are flexible", async () => {
  for (const line of ["<!-- PR-Author: Claude -->", "<!--pr-author:claude-->", "   <!--  pr-author :  CLAUDE  -->  "]) {
    const r = await gate({ pr: makePr({ body: `Text\n${line}\nMore` }) });
    assert.deepEqual(states(r)["Claude review"], exempt("Claude"), line);
  }
});

test("author line ignored: untrusted opener, two lines, unknown name, code, prose", async () => {
  const cases = [
    [{ association: "CONTRIBUTOR", body: "<!-- pr-author: claude -->" }, "untrusted"],
    [{ association: "NONE", body: "<!-- pr-author: chatgpt -->" }, "untrusted"],
    [{ body: "<!-- pr-author: claude -->\n<!-- pr-author: gemini -->" }, "two names"],
    [{ body: "<!-- pr-author: claude -->\n<!-- pr-author: claude -->" }, "same twice"],
    [{ body: "<!-- pr-author: copilot -->" }, "unknown"],
    [{ body: "<!-- pr-author: gpt-4 -->" }, "unknown, not letters"],
    [{ body: "<!-- pr-author: claude -->\n<!-- pr-author: gpt-4 -->" }, "known and unknown"],
    [{ body: "<!-- pr-author: claude_code -->\n<!-- pr-author: claude -->" }, "unknown first"],
    [{ body: "<!-- pr-author: claude code -->" }, "unknown, two words"],
    [{ body: "<!-- pr-author: -->" }, "empty"],
    [{ body: "```\n<!-- pr-author: claude -->\n```" }, "fenced"],
    [{ body: "~~~~md\n<!-- pr-author: claude -->\n```\n~~~~" }, "tilde fence"],
    [{ body: "```\nexample\n```md\n<!-- pr-author: claude -->\n```" }, "info string does not close"],
    [{ body: "````\n```\n<!-- pr-author: claude -->\n````" }, "shorter fence does not close"],
    [{ body: "```\n<!-- pr-author: claude -->" }, "unclosed fence"],
    [{ body: "    <!-- pr-author: claude -->" }, "indented code"],
    [{ body: "The line is `<!-- pr-author: claude -->`." }, "inline"],
    [{ body: "> <!-- pr-author: claude -->" }, "quoted"],
    [{ body: "<!-- pr-author: claude --> and more" }, "not alone"]
  ];
  for (const [prArgs, label] of cases) {
    const r = await gate({ pr: makePr(prArgs) });
    assert.deepEqual(Object.values(states(r)), [waiting, waiting, waiting], label);
  }
});

test("a line with inline triple backticks does not open a fence", async () => {
  const body = "```inline code``` starts this line.\n\n<!-- pr-author: claude -->";
  const r = await gate({ pr: makePr({ body }) });
  assert.deepEqual(states(r)["Claude review"], exempt("Claude"));
});

test("a fenced block that mentions the line does not hide the real one", async () => {
  const body = "Format:\n```\n<!-- pr-author: chatgpt -->\n```\n\n<!-- pr-author: claude -->";
  const r = await gate({ pr: makePr({ body }) });
  assert.deepEqual(states(r)["Claude review"], exempt("Claude"));
  assert.deepEqual(states(r)["ChatGPT review"], waiting);
});

// This repository's review formats -----------------------------------------------

test("this repository's ChatGPT review and follow-up headings count", async () => {
  for (const name of ["idr_chatgpt_review", "idr_chatgpt_followup"]) {
    const r = await gate({ comments: [fixture(name)] });
    assert.deepEqual(states(r)["ChatGPT review"], reviewed, name);
  }
});

test("ChatGPT heading: not a longer word, not another assistant's", async () => {
  const base = fixture("idr_chatgpt_review");
  const withFirst = first => edit(base, { body: [first, ...base.body.split("\n").slice(1)].join("\n") });
  for (const first of [
    "**ChatGPT reviewer notes**",
    "**ChatGPT follow-ups**",
    "ChatGPT review · head `5d42290`",
    "**Claude review · head `5d42290`**"
  ]) {
    const r = await gate({ comments: [withFirst(first)] });
    assert.equal(r.final["ChatGPT review"].state, "pending", first);
  }
});

test("an Antigravity review without its marker does not count", async () => {
  const r = await gate({ comments: [fixture("idr_antigravity_unmarked")] });
  assert.deepEqual(states(r)["Gemini review"], waiting);
});

// Fenced code and retarget round trips --------------------------------------------

const markersOf = () => allHead().map(c => c.body.split("\n").find(l => l.startsWith("<!--")));
const headingsOf = () => allHead().map(c => c.body.split("\n")[0]);

test("a format example with its marker in fenced code does not count", async () => {
  const markers = markersOf();
  const comments = headingsOf().map((h, i) => ({
    author_association: "OWNER", created_at: "2026-11-29T23:59:00Z",
    body: `${h.replace("review", "review format example")}\n\nPost it like this:\n\n\`\`\`md\n${markers[i]}\n\`\`\`\n`
  }));
  const tilde = headingsOf().map((h, i) => ({
    author_association: "OWNER", created_at: "2026-11-29T23:59:00Z",
    body: `${h}\n\n~~~\n${markers[i]}\n~~~\n`
  }));
  for (const set of [comments, tilde]) {
    assert.deepEqual(Object.values(states(await gate({ comments: set }))),
      [waiting, waiting, waiting]);
  }
});

test("a real marker after a code sample still counts", async () => {
  const comments = allHead().map(c => {
    const lines = c.body.split("\n");
    const marker = lines.find(l => l.startsWith("<!--"));
    const rest = lines.filter(l => l !== marker);
    return edit(c, { body: [rest[0], "", "```r", "x <- 1", "```", ...rest.slice(1), "", marker].join("\n") });
  });
  assert.deepEqual(Object.values(states(await gate({ comments }))),
    [reviewed, reviewed, reviewed]);
});

test("retarget away and back: earlier reviews no longer count (documented)", async () => {
  const events = [
    { event: "base_ref_changed", created_at: "2026-11-30T00:10:00Z" },
    { event: "base_ref_changed", created_at: "2026-11-30T00:20:00Z" }
  ];
  assert.deepEqual(Object.values(states(await gate({ comments: allHead(), events }))),
    [waiting, waiting, waiting]);
  const later = allHead().map(c => edit(c, { created_at: "2026-11-30T00:30:00Z" }));
  assert.deepEqual(Object.values(states(await gate({ comments: later, events }))),
    [reviewed, reviewed, reviewed]);
});

test("an example indented under a list item does not count", async () => {
  // Fences and marker indented four spaces: code to Markdown, not a review.
  const markers = markersOf();
  const indented = headingsOf().map((h, i) => ({
    author_association: "OWNER", created_at: "2026-11-29T23:59:00Z",
    body: `${h}\n\n1. Post the marker like this:\n\n    \`\`\`md\n    ${markers[i]}\n    \`\`\`\n`
  }));
  const bare = headingsOf().map((h, i) => ({
    author_association: "OWNER", created_at: "2026-11-29T23:59:00Z",
    body: `${h}\n\n- Example:\n\n    ${markers[i]}\n`
  }));
  for (const set of [indented, bare]) {
    assert.deepEqual(Object.values(states(await gate({ comments: set }))),
      [waiting, waiting, waiting]);
  }
});

test("a heading with leading spaces and a marker with trailing spaces count", async () => {
  const comments = allHead().map(c => {
    const lines = c.body.split("\n");
    return edit(c, { body: ["  " + lines[0], ...lines.slice(1).map(l => l.startsWith("<!--") ? l + "  " : l)].join("\n") });
  });
  assert.deepEqual(Object.values(states(await gate({ comments }))),
    [reviewed, reviewed, reviewed]);
});

test("every ChatGPT heading used in this repository counts", async () => {
  // First lines of ChatGPT comments on PRs #16 and #19, shas shortened.
  const base = fixture("idr_chatgpt_review");
  const withFirst = first => edit(base, { body: [first, ...base.body.split("\n").slice(1)].join("\n") });
  for (const first of [
    "**ChatGPT review · head `5d42290` against main `faee580`**",
    "**ChatGPT review** · head `5d42290` · main `faee580`",
    "**ChatGPT re-review** · head `5d42290` · main `faee580`",
    "**ChatGPT follow-up · `5d42290` against main `faee580`**",
    "**ChatGPT follow-up · head `5d42290` against main `faee580`**",
    "**ChatGPT follow-up · additional filename case on `5d42290` against main `faee580`**"
  ]) {
    const r = await gate({ comments: [withFirst(first)] });
    assert.deepEqual(states(r)["ChatGPT review"], reviewed, first);
  }
});
