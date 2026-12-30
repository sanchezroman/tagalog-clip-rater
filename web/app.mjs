import {
  isCriterionComplete,
  isClipComplete,
  normalizeReason,
  decideChange,
  queueKey,
  setPending,
  takeNextPending,
} from "./core.mjs";

const byId = (id) => document.getElementById(id);

const els = {
  clipsPath: byId("clipsPath"),
  saveStatus: byId("saveStatus"),
  refreshBtn: byId("refreshBtn"),
  exportBtn: byId("exportBtn"),
  banners: byId("banners"),
  clipCount: byId("clipCount"),
  clipList: byId("clipList"),
  clipEmpty: byId("clipEmpty"),
  playerPanel: byId("playerPanel"),
  clipTitle: byId("clipTitle"),
  playBtn: byId("playBtn"),
  replayBtn: byId("replayBtn"),
  progressFill: byId("progressFill"),
  timeLabel: byId("timeLabel"),
  audio: byId("audio"),
  audioError: byId("audioError"),
  scoringCards: byId("scoringCards"),
  exportResult: byId("exportResult"),
  workspaceEmpty: byId("workspaceEmpty"),
};

const state = {
  rubric: null,
  clips: [],
  stats: { total: 0, complete: 0, started: 0 },
  clipsDir: "",
  warning: null,
  starterWording: false,
  loadError: null,
  selectedId: null,
};

// In-memory drafts: clipId -> { criterionId: { score, reason } }.
const drafts = new Map();

// Pending saves: `${clipId}\u0000${criterionId}` -> { clipId, criterionId, action, score?, reason? }.
const pending = new Map();
let saveTimer = null;
let retryTimer = null;
let flushPromise = null;

function nowStamp() {
  return new Date().toTimeString().slice(0, 8);
}

function setSaveStatus(text, isError = false) {
  els.saveStatus.textContent = text;
  els.saveStatus.classList.toggle("error", isError);
}

function savedEntryFor(clipId, criterionId) {
  const clip = state.clips.find((c) => c.id === clipId);
  return clip && clip.scores ? clip.scores[criterionId] : undefined;
}

function recomputeStats() {
  let complete = 0;
  let started = 0;
  for (const clip of state.clips) {
    const scores = clip.scores || {};
    if (Object.keys(scores).length) started += 1;
    if (isClipComplete(state.rubric, scores)) complete += 1;
  }
  state.stats = { ...state.stats, complete, started };
  renderHeader();
  renderClipList();
}

function updateSaved(clipId, criterionId, body) {
  const clip = state.clips.find((c) => c.id === clipId);
  if (!clip) return;
  clip.scores = clip.scores || {};
  clip.scores[criterionId] = {
    score: body.score,
    reason: body.reason,
    rubric_hash: body.rubric_hash,
    updated_at: body.updated_at,
  };
  recomputeStats();
}

function removeSaved(clipId, criterionId) {
  const clip = state.clips.find((c) => c.id === clipId);
  if (!clip || !clip.scores) return;
  delete clip.scores[criterionId];
  recomputeStats();
}

function queueFor(clipId, criterionId, entry) {
  const key = queueKey(clipId, criterionId);
  const saved = savedEntryFor(clipId, criterionId);
  const decision = decideChange(saved, entry);
  if (decision.action === "none") {
    pending.delete(key);
    if (pending.size === 0 && !flushPromise) setSaveStatus("");
    return;
  }
  const change =
    decision.action === "put"
      ? { clipId, criterionId, action: "put", score: decision.score, reason: decision.reason }
      : { clipId, criterionId, action: "delete" };
  setPending(pending, change);
  setSaveStatus("Saving…");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => flushQueue(), 500);
}

async function sendChange(change, keepalive = false) {
  try {
    if (change.action === "put") {
      const response = await fetch("/api/score", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          clip_id: change.clipId,
          criterion_id: change.criterionId,
          score: change.score,
          reason: change.reason,
        }),
        keepalive,
      });
      if (!response.ok) return null;
      return { action: "put", body: await response.json() };
    }
    const params = new URLSearchParams({
      clip_id: change.clipId,
      criterion_id: change.criterionId,
    });
    const response = await fetch("/api/score?" + params.toString(), {
      method: "DELETE",
      keepalive,
    });
    if (!response.ok) return null;
    return { action: "delete" };
  } catch {
    return null;
  }
}

function applySaved(change, result) {
  if (result.action === "put") {
    updateSaved(change.clipId, change.criterionId, result.body);
  } else {
    removeSaved(change.clipId, change.criterionId);
  }
}

async function drainQueue(keepalive) {
  if (keepalive) {
    const changes = Array.from(pending.values());
    pending.clear();
    const results = await Promise.all(changes.map((change) => sendChange(change, true)));
    results.forEach((result, index) => {
      if (result) applySaved(changes[index], result);
    });
    return;
  }
  while (pending.size > 0) {
    const next = takeNextPending(pending);
    if (!next) break;
    const { key, change } = next;
    const result = await sendChange(change);
    if (!result) {
      if (!pending.has(key)) pending.set(key, change);
      setSaveStatus("Save failed — retrying", true);
      clearTimeout(retryTimer);
      retryTimer = setTimeout(() => flushQueue(), 1500);
      return;
    }
    applySaved(change, result);
  }
  if (pending.size === 0) {
    setSaveStatus(`Saved ${nowStamp()}`);
  }
}

function flushQueue(keepalive = false) {
  if (flushPromise) return flushPromise;
  clearTimeout(saveTimer);
  flushPromise = drainQueue(keepalive).finally(() => {
    flushPromise = null;
  });
  return flushPromise;
}

function show(el, visible) {
  el.classList.toggle("hidden", !visible);
}

function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const total = Math.floor(seconds);
  const minutes = Math.floor(total / 60);
  const secs = total % 60;
  return `${minutes}:${String(secs).padStart(2, "0")}`;
}

function criteria() {
  return state.rubric && Array.isArray(state.rubric.criteria) ? state.rubric.criteria : [];
}

function renderHeader() {
  els.clipsPath.textContent = state.clipsDir || "";
  els.clipCount.textContent = state.clips.length ? String(state.clips.length) : "";
  els.exportBtn.textContent = `Export report (${state.stats.complete} complete)`;
  els.exportBtn.disabled = state.stats.started === 0 || !state.rubric;
}

function renderBanners() {
  els.banners.replaceChildren();
  const add = (text, kind) => {
    const banner = document.createElement("div");
    banner.className = `banner ${kind}`;
    banner.textContent = text;
    els.banners.append(banner);
  };
  if (state.loadError) add(state.loadError, "error");
  if (state.starterWording) {
    add(
      "Starter rubric wording is still in place. Edit rubric.json to put the definitions in your own words.",
      "starter"
    );
  }
  if (state.warning) add(state.warning, "warn");
  show(els.banners, els.banners.children.length > 0);
}

function renderClipList() {
  els.clipList.replaceChildren();
  show(els.clipEmpty, false);
  if (!state.rubric) {
    els.clipEmpty.textContent = "Fix the rubric error above, then press Refresh.";
    show(els.clipEmpty, true);
    return;
  }
  if (state.clips.length === 0) {
    els.clipEmpty.textContent = "No clips in this folder.";
    show(els.clipEmpty, true);
    return;
  }
  const allCriteria = criteria();
  for (const clip of state.clips) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "clip-row" + (clip.id === state.selectedId ? " selected" : "");
    button.addEventListener("click", () => selectClip(clip.id));

    const name = document.createElement("span");
    name.className = "clip-name";
    name.textContent = clip.name;

    const scores = clip.scores || {};
    const done = allCriteria.filter((c) => isCriterionComplete(scores[c.id])).length;
    const complete = isClipComplete(state.rubric, scores);
    const badge = document.createElement("span");
    badge.className = "clip-badge" + (complete ? " complete" : "");
    badge.textContent = `${done}/${allCriteria.length}`;
    if (complete) {
      const tick = document.createElement("span");
      tick.className = "tick";
      tick.setAttribute("aria-label", "complete");
      badge.append(tick);
    }

    button.append(name, badge);
    item.append(button);
    els.clipList.append(item);
  }
}

function updateTime() {
  const duration = Number.isFinite(els.audio.duration) ? els.audio.duration : 0;
  const current = Number.isFinite(els.audio.currentTime) ? els.audio.currentTime : 0;
  els.timeLabel.textContent = `${formatTime(current)} / ${duration ? formatTime(duration) : "--:--"}`;
  els.progressFill.style.width = duration ? `${Math.min(100, (current / duration) * 100)}%` : "0%";
}

function ensureDraft(clip) {
  if (!drafts.has(clip.id)) {
    const draft = {};
    const saved = clip.scores || {};
    for (const criterion of criteria()) {
      const entry = saved[criterion.id];
      draft[criterion.id] = {
        score: entry && Number.isInteger(entry.score) ? entry.score : null,
        reason: entry && typeof entry.reason === "string" ? entry.reason : "",
      };
    }
    drafts.set(clip.id, draft);
  }
  return drafts.get(clip.id);
}

function cardStatusFor(entry) {
  if (entry.score == null) return { text: "Not scored", className: "" };
  if (!normalizeReason(entry.reason)) return { text: "Reason required", className: "needs" };
  return { text: "Ready", className: "ready" };
}

function refreshCard(card, criterion, entry) {
  const valueLabel = card.querySelector(".score-value");
  const slider = card.querySelector('input[type="range"]');
  const hint = card.querySelector(".reason-hint");
  const status = card.querySelector(".card-status");
  const definitions = card.querySelectorAll(".definitions li");

  if (entry.score == null) {
    valueLabel.textContent = "Not scored";
    valueLabel.classList.add("unscored");
    slider.value = "3";
  } else {
    valueLabel.textContent = `${entry.score} / 5`;
    valueLabel.classList.remove("unscored");
    slider.value = String(entry.score);
  }
  definitions.forEach((item) => {
    item.classList.toggle("active", Number(item.dataset.level) === entry.score);
  });
  const missingReason = entry.score != null && !normalizeReason(entry.reason);
  hint.textContent = missingReason ? "Reason required" : "";
  const statusInfo = cardStatusFor(entry);
  status.textContent = statusInfo.text;
  status.className = `card-status ${statusInfo.className}`.trim();
}

function renderCards() {
  els.scoringCards.replaceChildren();
  const clip = state.clips.find((c) => c.id === state.selectedId);
  if (!clip || !state.rubric) return;
  const draft = ensureDraft(clip);

  for (const criterion of criteria()) {
    const entry = draft[criterion.id];
    const card = document.createElement("section");
    card.className = "card";
    card.dataset.criterion = criterion.id;

    const head = document.createElement("div");
    head.className = "card-head";
    const title = document.createElement("h2");
    title.className = "card-title";
    title.textContent = criterion.name;
    const status = document.createElement("span");
    status.className = "card-status";
    head.append(title, status);

    const grid = document.createElement("div");
    grid.className = "card-grid";

    const controls = document.createElement("div");
    controls.className = "score-controls";

    const sliderRow = document.createElement("div");
    sliderRow.className = "slider-row";
    const slider = document.createElement("input");
    slider.type = "range";
    slider.min = "1";
    slider.max = "5";
    slider.step = "1";
    slider.setAttribute("aria-label", `${criterion.name} score`);
    const valueLabel = document.createElement("span");
    valueLabel.className = "score-value";
    sliderRow.append(slider, valueLabel);

    const ticks = document.createElement("div");
    ticks.className = "scale-ticks";
    for (let level = 1; level <= 5; level++) {
      const tick = document.createElement("span");
      tick.textContent = String(level);
      ticks.append(tick);
    }

    const reasonInput = document.createElement("input");
    reasonInput.type = "text";
    reasonInput.className = "reason-input";
    reasonInput.maxLength = 200;
    reasonInput.placeholder = "One-line reason for this score";
    reasonInput.value = entry.reason;
    reasonInput.setAttribute("aria-label", `${criterion.name} reason`);

    const hint = document.createElement("div");
    hint.className = "reason-hint";

    controls.append(sliderRow, ticks, reasonInput, hint);

    const definitions = document.createElement("ul");
    definitions.className = "definitions";
    for (const level of ["1", "2", "3", "4", "5"]) {
      const item = document.createElement("li");
      item.dataset.level = level;
      const lvl = document.createElement("span");
      lvl.className = "lvl";
      lvl.textContent = level;
      const text = document.createElement("span");
      text.className = "def-text";
      text.textContent = criterion.definitions[level];
      item.append(lvl, text);
      definitions.append(item);
    }

    grid.append(controls, definitions);
    card.append(head, grid);

    slider.addEventListener("input", () => {
      entry.score = Number(slider.value);
      refreshCard(card, criterion, entry);
      queueFor(clip.id, criterion.id, entry);
    });
    const commitUnscored = () => {
      if (entry.score != null) return;
      entry.score = Number(slider.value);
      refreshCard(card, criterion, entry);
      queueFor(clip.id, criterion.id, entry);
    };
    slider.addEventListener("pointerup", commitUnscored);
    slider.addEventListener("keyup", (event) => {
      if (
        ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"].includes(
          event.key
        )
      ) {
        commitUnscored();
      }
    });
    reasonInput.addEventListener("input", () => {
      entry.reason = reasonInput.value;
      refreshCard(card, criterion, entry);
      queueFor(clip.id, criterion.id, entry);
    });
    reasonInput.addEventListener("blur", () => {
      flushQueue();
    });

    refreshCard(card, criterion, entry);
    els.scoringCards.append(card);
  }
}

function selectClip(id, force = false) {
  if (!force && state.selectedId === id) return;
  const clip = state.clips.find((c) => c.id === id);
  if (!clip) return;
  state.selectedId = id;

  els.audio.pause();
  els.audio.src = "/api/audio/" + encodeURIComponent(clip.id);
  els.audio.load();
  els.playBtn.textContent = "Play";
  els.timeLabel.textContent = "0:00 / 0:00";
  els.progressFill.style.width = "0%";
  show(els.audioError, false);

  show(els.playerPanel, true);
  els.clipTitle.textContent = clip.name;

  renderClipList();
  renderCards();
}

function renderWorkspace() {
  if (!state.rubric) {
    show(els.playerPanel, false);
    show(els.exportResult, false);
    els.scoringCards.replaceChildren();
    els.workspaceEmpty.textContent = "Fix the rubric error above, then press Refresh.";
    show(els.workspaceEmpty, true);
    return;
  }
  if (state.clips.length === 0) {
    show(els.playerPanel, false);
    show(els.exportResult, false);
    els.scoringCards.replaceChildren();
    els.workspaceEmpty.textContent = `No .wav, .mp3 or .m4a files in ${state.clipsDir}. Add files and press Refresh.`;
    show(els.workspaceEmpty, true);
    return;
  }
  show(els.workspaceEmpty, false);
  selectClip(state.selectedId, true);
}

function renderAll() {
  renderHeader();
  renderBanners();
  renderClipList();
  renderWorkspace();
}

async function loadState(keepSelection = false) {
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    if (!response.ok) {
      let message = `Could not load state (HTTP ${response.status}).`;
      try {
        const body = await response.json();
        if (body && body.error) message = body.error;
      } catch {
        // keep the HTTP fallback message
      }
      state.loadError = message;
      state.rubric = null;
      state.clips = [];
      state.stats = { total: 0, complete: 0, started: 0 };
      state.selectedId = null;
      state.starterWording = false;
      state.warning = null;
      renderAll();
      return;
    }
    const data = await response.json();
    state.loadError = null;
    pending.clear();
    clearTimeout(saveTimer);
    clearTimeout(retryTimer);
    drafts.clear();
    state.rubric = data.rubric;
    state.clips = Array.isArray(data.clips) ? data.clips : [];
    state.stats = data.stats || { total: 0, complete: 0, started: 0 };
    state.clipsDir = data.clips_dir || "";
    state.warning = data.warning || null;
    state.starterWording = !!data.starter_wording;
    if (!keepSelection || !state.clips.some((c) => c.id === state.selectedId)) {
      state.selectedId = state.clips.length ? state.clips[0].id : null;
    }
    renderAll();
  } catch {
    state.loadError = "Could not reach the local server. Is app.py still running?";
    state.rubric = null;
    state.clips = [];
    state.stats = { total: 0, complete: 0, started: 0 };
    state.selectedId = null;
    renderAll();
  }
}

els.playBtn.addEventListener("click", () => {
  if (els.audio.paused) {
    els.audio.play().catch(() => {});
  } else {
    els.audio.pause();
  }
});

els.replayBtn.addEventListener("click", () => {
  try {
    els.audio.currentTime = 0;
  } catch {
    // metadata may not be loaded yet
  }
  els.audio.play().catch(() => {});
});

els.audio.addEventListener("play", () => {
  els.playBtn.textContent = "Pause";
});

els.audio.addEventListener("pause", () => {
  els.playBtn.textContent = "Play";
});

els.audio.addEventListener("ended", () => {
  els.playBtn.textContent = "Play";
});

els.audio.addEventListener("timeupdate", updateTime);
els.audio.addEventListener("loadedmetadata", updateTime);

els.audio.addEventListener("error", () => {
  show(els.audioError, true);
  els.audioError.textContent =
    "This file could not be played in the browser. Try Edge or Chrome, or convert it to wav.";
});

function showExportMessage(text) {
  els.exportResult.replaceChildren();
  const line = document.createElement("div");
  line.textContent = text;
  els.exportResult.append(line);
  show(els.exportResult, true);
}

function renderExportResult(result) {
  els.exportResult.replaceChildren();
  const partial = Math.max(0, result.included - result.complete);
  const summary = document.createElement("div");
  summary.textContent = `${result.included} clip${result.included === 1 ? "" : "s"} exported (${result.complete} complete, ${partial} partial), ${result.skipped} not started`;
  els.exportResult.append(summary);

  const links = document.createElement("div");
  const addLink = (label, name) => {
    const link = document.createElement("a");
    link.href = "/exports/" + encodeURIComponent(name);
    link.textContent = `${label} (${name})`;
    link.setAttribute("download", name);
    if (name.endsWith(".html")) link.target = "_blank";
    links.append(link);
  };
  addLink("Download CSV", result.csv);
  addLink("Open HTML report", result.html);
  els.exportResult.append(links);
  show(els.exportResult, true);
}

els.exportBtn.addEventListener("click", async () => {
  els.exportBtn.disabled = true;
  try {
    const response = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    let body = {};
    try {
      body = await response.json();
    } catch {
      body = {};
    }
    if (!response.ok) {
      showExportMessage(body.error || `Export failed (HTTP ${response.status}).`);
      return;
    }
    renderExportResult(body);
  } catch {
    showExportMessage("Export failed — is the server still running?");
  } finally {
    renderHeader();
  }
});

els.refreshBtn.addEventListener("click", async () => {
  await flushQueue();
  if (pending.size === 0) loadState(true);
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") flushQueue();
});

window.addEventListener("pagehide", () => {
  flushQueue(true);
});

loadState();
