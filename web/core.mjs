// Pure helpers shared by the page and the Node tests.

export function normalizeReason(s) {
  return String(s ?? "").split(/\s+/).filter(Boolean).join(" ");
}

export function isCriterionComplete(entry) {
  return (
    !!entry &&
    Number.isInteger(entry.score) &&
    entry.score >= 1 &&
    entry.score <= 5 &&
    typeof entry.reason === "string" &&
    entry.reason.trim().length > 0
  );
}

export function isClipComplete(rubric, clipScores) {
  if (!rubric || !Array.isArray(rubric.criteria) || rubric.criteria.length === 0) return false;
  if (!clipScores || typeof clipScores !== "object") return false;
  return rubric.criteria.every((c) => isCriterionComplete(clipScores[c.id]));
}

export function clipAverage(rubric, clipScores) {
  if (!isClipComplete(rubric, clipScores)) return null;
  const total = rubric.criteria.reduce((sum, c) => sum + clipScores[c.id].score, 0);
  return Math.round((total / rubric.criteria.length) * 100) / 100;
}

export function completeClipCount(rubric, clips) {
  if (!Array.isArray(clips)) return 0;
  return clips.filter((clip) => isClipComplete(rubric, (clip && clip.scores) || {})).length;
}

export function startedClipCount(clips) {
  if (!Array.isArray(clips)) return 0;
  return clips.filter(
    (clip) => clip && clip.scores && typeof clip.scores === "object" && Object.keys(clip.scores).length > 0
  ).length;
}

// Decide what a draft means relative to what is already saved.
export function decideChange(savedEntry, draftEntry) {
  const reason = normalizeReason(draftEntry && draftEntry.reason);
  const score = draftEntry && draftEntry.score;
  if (score != null && reason) return { action: "put", score, reason };
  if (savedEntry) return { action: "delete" };
  return { action: "none" };
}

// Pending-save queue helpers: one entry per (clip, criterion), latest wins.
export function queueKey(clipId, criterionId) {
  return `${clipId}\u0000${criterionId}`;
}

export function setPending(map, change) {
  map.set(queueKey(change.clipId, change.criterionId), change);
}

export function takeNextPending(map) {
  const first = map.entries().next();
  if (first.done) return null;
  map.delete(first.value[0]);
  return { key: first.value[0], change: first.value[1] };
}
