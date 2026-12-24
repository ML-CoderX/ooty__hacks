"use strict";

const byId = (id) => document.getElementById(id);
const elements = {
  clips: byId("clips"),
  plotGuide: byId("plot-guide"),
  play: byId("play"),
  seek: byId("seek"),
  audio: byId("audio"),
  currentClip: byId("current-clip"),
  position: byId("position"),
  reveal: byId("reveal"),
  reset: byId("reset"),
  answer: byId("answer"),
  prompt: byId("prompt"),
  audioStatus: byId("audio-status"),
};
const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const listening = { data: null, index: 0, cursor: 0, revealed: false, playRequest: 0 };

function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}

async function readJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

function setCursor(seconds) {
  const duration = listening.data.duration;
  listening.cursor = Math.min(duration, Math.max(0, seconds));
  elements.clips.style.setProperty("--playhead", `${listening.cursor / duration * 100}%`);
  elements.seek.value = listening.cursor;
  elements.position.value = `${listening.cursor.toFixed(1)} s`;
}

function applyAudioPosition() {
  if (elements.audio.readyState >= HTMLMediaElement.HAVE_METADATA) {
    elements.audio.currentTime = Math.min(listening.cursor, elements.audio.duration);
  }
}

function seekTo(seconds) {
  setCursor(seconds);
  applyAudioPosition();
}

function updatePlayButton() {
  const playing = !elements.audio.paused && !elements.audio.ended;
  elements.play.firstElementChild.textContent = playing ? "❚❚" : "▶";
  elements.play.setAttribute("aria-label", playing ? "Pause recording" : "Play recording");
}

async function playCurrent() {
  const request = ++listening.playRequest;
  elements.audioStatus.textContent = "";
  try {
    await elements.audio.play();
  } catch (error) {
    if (request === listening.playRequest && error.name !== "AbortError") {
      elements.audioStatus.textContent = "This recording could not play. Try another clip.";
    }
  }
  updatePlayButton();
}

function pauseAudio() {
  listening.playRequest += 1;
  elements.audio.pause();
  updatePlayButton();
}

function selectClip(index, seconds = listening.cursor) {
  const previous = elements.audio.getAttribute("src");
  const playing = !elements.audio.paused;
  listening.index = index;
  const clip = listening.data.clips[index];
  const label = `Clip ${letters[index]}`;
  elements.currentClip.textContent = listening.revealed ? clip.id : label;
  for (const [rowIndex, row] of Array.from(elements.clips.children).entries()) {
    row.classList.toggle("is-active", rowIndex === index);
    row.firstElementChild.setAttribute("aria-pressed", String(rowIndex === index));
  }
  setCursor(seconds);
  if (previous !== clip.audio) {
    elements.audioStatus.textContent = "";
    elements.audio.src = clip.audio;
    if (playing) void playCurrent();
  } else {
    applyAudioPosition();
  }
}

function renderClips() {
  const { clips, duration } = listening.data;
  for (const [index, clip] of clips.entries()) {
    const label = `Clip ${letters[index]}`;
    const row = node("div", "clip-row");
    const choice = node("button", "", label);
    choice.type = "button";
    choice.dataset.clip = clip.id;
    choice.addEventListener("click", () => selectClip(index));
    const plot = node("button", "spectrogram");
    plot.type = "button";
    plot.setAttribute("aria-label", `Spectrogram for ${label}. Select and use arrow keys to seek.`);
    const image = node("img");
    image.src = clip.plot;
    image.alt = "";
    plot.append(image);
    plot.addEventListener("click", (event) => {
      const bounds = plot.getBoundingClientRect();
      const seconds = event.detail || event.clientX
        ? (event.clientX - bounds.left) / bounds.width * duration
        : listening.cursor;
      selectClip(index, seconds);
    });
    plot.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      selectClip(index, listening.cursor + (event.key === "ArrowRight" ? 0.5 : -0.5));
    });
    row.append(choice, plot);
    elements.clips.append(row);
  }
  for (let tick = 0; tick <= 5; tick += 1) {
    byId("timeline").append(node("span", "", `${duration * tick / 5} s`));
  }
}

function signed(value) {
  if (value === null || !Number.isFinite(value)) return "—";
  const sign = value < 0 ? "−" : value > 0 ? "+" : "";
  return `${sign}${Math.abs(value).toFixed(1)}`;
}

function renderAnswer() {
  const { clips, duration, intervals } = listening.data;
  const readings = clips.flatMap((clip) => clip.db).filter(Number.isFinite);
  const low = Math.floor(Math.min(-5, ...readings) / 5) * 5;
  const high = Math.ceil(Math.max(5, ...readings) / 5) * 5;
  const onScale = (value) => (value - low) / (high - low) * 100;
  const scores = clips.filter((clip) => clip.db.every(Number.isFinite));
  scores.sort((first, next) => Math.min(...next.db) - Math.min(...first.db));
  const best = scores[0];
  const result = best
    ? `Start with ${best.id} for review.`
    : "Compare the available intervals.";
  const title = node("h3", "answer-title", result);
  const explanation = node("p", "answer-copy", "Marked band power relative to background in the same excerpt. The contrast alone cannot identify a species or count encounters.");
  const chart = node("div", "db-chart");
  chart.setAttribute("aria-label", "Signed band contrast with a shared decibel scale");
  chart.style.setProperty("--zero", `${onScale(0)}%`);
  for (const [index, clip] of clips.entries()) {
    const row = node("div", "db-row");
    const tracks = node("div", "db-pair");
    const values = node("div", "db-values");
    for (const [intervalIndex, value] of clip.db.entries()) {
      const track = node("div", "db-track");
      if (Number.isFinite(value)) {
        const bar = node("span", "db-bar");
        bar.style.setProperty("--start", `${onScale(Math.min(0, value))}%`);
        bar.style.setProperty("--width", `${Math.abs(onScale(value) - onScale(0))}%`);
        track.append(bar);
      }
      track.setAttribute("aria-hidden", "true");
      tracks.append(track);
      const reading = node("span", "", signed(value));
      reading.setAttribute("aria-label", Number.isFinite(value)
        ? `Interval ${intervalIndex + 1}: ${signed(value)} dB`
        : `Interval ${intervalIndex + 1}: insufficient reference audio`);
      values.append(reading);
    }
    row.append(node("span", "", clip.id), tracks, values);
    chart.append(row);
    const clipRow = elements.clips.children[index];
    clipRow.firstElementChild.textContent = clip.id;
    const plot = clipRow.querySelector(".spectrogram");
    for (const [start, end] of intervals) {
      const marker = node("span", "interval");
      marker.style.left = `${start / duration * 100}%`;
      marker.style.width = `${(end - start) / duration * 100}%`;
      plot.append(marker);
    }
  }
  const axis = node("div", "db-axis");
  const ticks = node("div", "db-ticks");
  ticks.append(node("span", "", signed(low)), node("span", "db-axis-zero", "0"), node("span", "", signed(high)));
  axis.append(ticks, node("span", "db-unit", "dB"));
  chart.append(axis);
  const legend = node("div", "db-legend");
  for (const [start, end] of intervals) legend.append(node("span", "", `${start.toFixed(1)}–${end.toFixed(1)} s`));
  elements.answer.replaceChildren(title, explanation, chart, legend);
}

function reveal() {
  if (listening.revealed) return;
  listening.revealed = true;
  renderAnswer();
  selectClip(listening.index);
  elements.answer.hidden = false;
  elements.prompt.hidden = true;
  elements.reveal.setAttribute("aria-expanded", "true");
  elements.reveal.firstChild.textContent = "Evidence revealed ";
  elements.reveal.disabled = true;
  elements.reset.focus();
}

function reset() {
  pauseAudio();
  listening.revealed = false;
  elements.answer.hidden = true;
  elements.answer.replaceChildren();
  elements.prompt.hidden = false;
  elements.reveal.setAttribute("aria-expanded", "false");
  elements.reveal.firstChild.textContent = "Reveal evidence ";
  elements.reveal.disabled = false;
  for (const [index, row] of Array.from(elements.clips.children).entries()) {
    row.firstElementChild.textContent = `Clip ${letters[index]}`;
    for (const marker of row.querySelectorAll(".interval")) marker.remove();
  }
  selectClip(0, 0);
  elements.reveal.focus();
}

elements.play.addEventListener("click", () => {
  if (elements.audio.paused) {
    if (listening.cursor >= listening.data.duration) seekTo(0);
    void playCurrent();
  } else pauseAudio();
});
elements.seek.addEventListener("input", () => seekTo(Number(elements.seek.value)));
elements.reveal.addEventListener("click", reveal);
elements.reset.addEventListener("click", reset);
elements.audio.addEventListener("loadedmetadata", applyAudioPosition);
elements.audio.addEventListener("timeupdate", () => {
  if (!elements.audio.paused && !elements.audio.seeking && elements.audio.readyState >= HTMLMediaElement.HAVE_METADATA) {
    setCursor(elements.audio.currentTime);
  }
});
elements.audio.addEventListener("ended", () => {
  setCursor(listening.data.duration);
  updatePlayButton();
});
elements.audio.addEventListener("play", updatePlayButton);
elements.audio.addEventListener("pause", updatePlayButton);

const tabs = [byId("listen-tab"), byId("evidence-tab"), byId("discovery-tab")];
for (const [index, tab] of tabs.entries()) {
  tab.addEventListener("click", () => selectTab(index));
  tab.addEventListener("keydown", (event) => {
    const destinations = { ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length, Home: 0, End: tabs.length - 1 };
    if (!(event.key in destinations)) return;
    event.preventDefault();
    selectTab(destinations[event.key]);
    tabs[destinations[event.key]].focus();
  });
}

function selectTab(index) {
  for (const [tabIndex, tab] of tabs.entries()) {
    const active = tabIndex === index;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    byId(tab.getAttribute("aria-controls")).hidden = !active;
  }
  if (index !== 0) pauseAudio();
  if (index !== 2) for (const media of byId("discovery").querySelectorAll("audio")) media.pause();
  if (index === 2) byId("discovery-tab").dispatchEvent(new Event("discovery-open"));
  if (index === 1) {
    pauseAudio();
    if (!evidence.loaded && !evidence.pending) void loadEvidence();
  } else {
    for (const media of byId("evidence").querySelectorAll("audio")) media.pause();
  }
}

const evidence = {
  loaded: false,
  pending: false,
  request: 0,
  shift: byId("clock-shift"),
  hide: byId("hide-camera"),
  status: byId("evidence-state"),
};

function fact(term, value) {
  const row = node("div");
  row.append(node("dt", "", `${term} `), node("dd", "", value || "Unavailable"));
  return row;
}

function renderSource(target, source, isAudio) {
  const label = node("p", "overline", isAudio ? "Field audio" : "Camera-trap image");
  const title = node("h2", "", source.name);
  const media = node("img", "evidence-image");
  media.src = isAudio ? source.plot : source.media;
  media.alt = isAudio ? "Spectrogram of the field recording" : `Field camera photograph from ${source.site}`;
  const facts = node("dl", "facts");
  const score = Number.isFinite(source.score) ? source.score.toFixed(3) : "Unavailable";
  facts.append(fact("Site", source.site), fact("Time", source.time), fact("Taxon", source.taxon), fact("Model score", score));
  target.replaceChildren(label, title, media);
  if (isAudio) {
    const audio = node("audio");
    audio.controls = true;
    audio.preload = "metadata";
    audio.src = source.media;
    audio.setAttribute("aria-label", "Play field audio");
    audio.addEventListener("play", pauseAudio);
    target.append(audio);
  }
  target.append(facts);
}

function writeReasons(target, reasons) {
  byId(target).replaceChildren(...(reasons || []).map((reason) => node("li", "", reason)));
}

function renderDrill(record) {
  const hasCamera = Boolean(record.image);
  byId("drill-status").textContent = hasCamera
    ? (record.linked ? "Linked in simulation" : "Unlinked in simulation")
    : "Camera unavailable";
  byId("drill-status").parentElement.classList.toggle("is-linked", record.linked);
  const gap = Number.isFinite(record.delta_seconds) ? `${Math.abs(record.delta_seconds)} s apart` : "Time gap unavailable";
  const audio = `Audio: ${record.audio.time || "Time unavailable"}`;
  const image = hasCamera ? `Camera: ${record.image.time || "Time unavailable"}` : "Audio evidence only";
  byId("drill-detail").textContent = `${audio}  ·  ${image}  ·  ${gap}`;
  writeReasons("drill-reasons", record.reasons);
}

async function loadEvidence() {
  const request = ++evidence.request;
  evidence.pending = true;
  const shift = evidence.shift.checked ? 120 : 0;
  const hide = Number(evidence.hide.checked);
  evidence.status.textContent = evidence.loaded ? "" : "Loading field records…";
  byId("drill-status").parentElement.setAttribute("aria-busy", "true");
  try {
    const data = await readJson(`/api/evidence?shift=${shift}&hide=${hide}`);
    if (request !== evidence.request) return;
    if (!evidence.loaded) {
      renderSource(byId("case-audio"), data.case.audio, true);
      renderSource(byId("case-image"), data.case.image, false);
      byId("case-status").textContent = data.case.linked ? "Records linked" : "Unlinked observations";
      writeReasons("case-reasons", data.case.reasons);
      const coverage = data.coverage.map(({ taxon, windows }) => {
        const item = node("li");
        item.append(node("span", "", taxon), node("b", "", windows));
        return item;
      });
      byId("coverage-list").replaceChildren(...coverage);
      byId("case").hidden = false;
      evidence.shift.disabled = false;
      evidence.hide.disabled = false;
      evidence.loaded = true;
    }
    renderDrill(data.drill);
    evidence.status.textContent = "";
  } catch {
    if (request !== evidence.request) return;
    evidence.status.textContent = "Could not update field records. Choose a view or change a drill control to retry.";
  } finally {
    if (request === evidence.request) {
      evidence.pending = false;
      byId("drill-status").parentElement.removeAttribute("aria-busy");
    }
  }
}

evidence.shift.addEventListener("change", loadEvidence);
evidence.hide.addEventListener("change", loadEvidence);

async function loadListening() {
  try {
    listening.data = await readJson("/api/listening");
    renderClips();
    elements.seek.max = listening.data.duration;
    selectClip(0);
    for (const control of [elements.play, elements.seek, elements.reveal, elements.reset]) {
      control.disabled = false;
    }
  } catch {
    elements.audioStatus.textContent = "Could not load recordings. Reload the field lab to try again.";
  }
}

void loadListening();


