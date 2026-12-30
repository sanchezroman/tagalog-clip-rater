import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

import {
  normalizeReason,
  isCriterionComplete,
  isClipComplete,
  clipAverage,
  completeClipCount,
  startedClipCount,
  decideChange,
  queueKey,
  setPending,
  takeNextPending,
} from "../web/core.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const parity = JSON.parse(readFileSync(path.join(here, "parity_cases.json"), "utf8"));
const rubric = { version: 1, criteria: parity.criteria };

test("normalizeReason trims and collapses whitespace", () => {
  assert.equal(normalizeReason("  hello \n\t world  "), "hello world");
  assert.equal(normalizeReason(null), "");
  assert.equal(normalizeReason("   "), "");
});

test("isCriterionComplete requires an integer score 1-5 and a non-empty reason", () => {
  assert.equal(isCriterionComplete({ score: 4, reason: "ok" }), true);
  const bad = [
    { score: 0, reason: "ok" },
    { score: 6, reason: "ok" },
    { score: 4.5, reason: "ok" },
    { score: "4", reason: "ok" },
    { score: true, reason: "ok" },
    { score: 4, reason: "" },
    { score: 4, reason: "   " },
    null,
    undefined,
    {},
  ];
  for (const value of bad) {
    assert.equal(isCriterionComplete(value), false, JSON.stringify(value));
  }
});

test("parity cases match the Python report", () => {
  for (const c of parity.cases) {
    assert.equal(isClipComplete(rubric, c.scores), c.complete, c.name);
    assert.equal(clipAverage(rubric, c.scores), c.average, c.name);
  }
});

test("counts started and complete clips", () => {
  const partial = {
    id: "a",
    scores: {
      naturalness: { score: 4, reason: "ok" },
      clarity: { score: 2, reason: "ok" },
    },
  };
  const empty = { id: "b", scores: {} };
  const missing = { id: "c" };
  assert.equal(startedClipCount([partial, empty, missing]), 1);
  assert.equal(completeClipCount(rubric, [partial, empty, missing]), 0);

  const fullScores = Object.fromEntries(
    rubric.criteria.map((c) => [c.id, { score: 4, reason: "ok" }])
  );
  const full = { id: "d", scores: fullScores };
  assert.equal(completeClipCount(rubric, [partial, full]), 1);
  assert.equal(clipAverage(rubric, fullScores), 4);
});

test("handles empty rubric and null inputs", () => {
  assert.equal(isClipComplete({ criteria: [] }, { a: { score: 4, reason: "ok" } }), false);
  assert.equal(isClipComplete(null, null), false);
  assert.equal(clipAverage(null, null), null);
  assert.equal(completeClipCount(rubric, null), 0);
  assert.equal(startedClipCount(null), 0);
});

test("decideChange covers put, delete and none", () => {
  assert.deepEqual(decideChange(undefined, { score: 4, reason: "  ok  " }), {
    action: "put",
    score: 4,
    reason: "ok",
  });
  assert.deepEqual(decideChange(undefined, { score: 4, reason: "   " }), { action: "none" });
  assert.deepEqual(decideChange(undefined, { score: null, reason: "ok" }), { action: "none" });
  assert.deepEqual(decideChange({ score: 4, reason: "ok" }, { score: 4, reason: "" }), {
    action: "delete",
  });
  assert.deepEqual(decideChange({ score: 4, reason: "ok" }, { score: null, reason: "ok" }), {
    action: "delete",
  });
  assert.deepEqual(decideChange({ score: 4, reason: "ok" }, { score: 5, reason: "new" }), {
    action: "put",
    score: 5,
    reason: "new",
  });
});

test("pending queue keeps the latest value per criterion", () => {
  const map = new Map();
  setPending(map, { clipId: "a", criterionId: "naturalness", action: "put", score: 3, reason: "first" });
  setPending(map, { clipId: "a", criterionId: "naturalness", action: "put", score: 4, reason: "latest" });
  setPending(map, { clipId: "a", criterionId: "clarity", action: "delete" });
  assert.equal(map.size, 2);

  const first = takeNextPending(map);
  assert.equal(first.key, queueKey("a", "naturalness"));
  assert.deepEqual(first.change, {
    clipId: "a",
    criterionId: "naturalness",
    action: "put",
    score: 4,
    reason: "latest",
  });
  const second = takeNextPending(map);
  assert.equal(second.change.action, "delete");
  assert.equal(second.change.criterionId, "clarity");
  assert.equal(takeNextPending(map), null);
  assert.equal(map.size, 0);
});
