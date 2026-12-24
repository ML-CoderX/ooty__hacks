(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = String(text);
    if (cls) el.className = cls;
    return el;
  };
  async function read(path) {
    const response = await fetch(path);
    if (!response.ok) throw Error("Local data unavailable");
    return response.json();
  }
  function body(id) { return byId(id).querySelector(".ss-panel-body"); }
  function image(src, alt, cls) {
    const img = node("img", undefined, cls);
    img.src = src;
    img.alt = alt;
    return img;
  }
  async function survey() {
    const metrics = byId("overview-metrics");
    try {
      const runs = await read("/api/runs");
      let saved = "";
      try { saved = localStorage.getItem("shola-survey") || ""; } catch {}
      const run = runs.find(r => r.id === saved) || runs.find(r => r.id.startsWith("fieldpack-")) || runs[0];
      if (!run) throw Error("No surveys");
      byId("active-survey").textContent = run.name;
      byId("overview-open").href = "/surveys?survey=" + encodeURIComponent(run.id);
      const detail = await read("/api/runs/" + encodeURIComponent(run.id));
      const rows = detail.rows || [];
      const values = [
        ["Files", detail.files],
        ["Observations", rows.length],
        ["Audio windows", rows.filter(r => r.kind === "audio").length],
        ["Camera frames", rows.filter(r => r.kind === "image").length]
      ];
      metrics.replaceChildren(...values.map(([label, value]) => {
        const item = node("div", undefined, "ss-metric");
        item.append(node("strong", value ?? "—"), node("span", label));
        return item;
      }));
    } catch {
      byId("active-survey").textContent = "Survey unavailable";
      metrics.replaceChildren(node("p", "Open Survey desk to check local surveys."));
    }
  }
  async function listening() {
    const target = body("overview-listening");
    try {
      const data = await read("/api/listening");
      const clip = data.clips[0];
      if (!clip) throw Error();
      const audio = node("audio");
      audio.controls = true;
      audio.preload = "metadata";
      audio.src = clip.audio;
      audio.setAttribute("aria-label", "Play recording " + clip.id);
      target.replaceChildren(image(clip.plot, "Spectrogram of recording " + clip.id, "ss-plot"),
        node("p", "Western Ghats · Recording " + clip.id), audio);
    } catch { target.textContent = "Recording unavailable. Open Listening to retry."; }
  }
  async function wildlife() {
    const target = body("overview-wildlife");
    try {
      const data = await read("/api/evidence");
      const camera = data.case.image;
      if (!camera) throw Error();
      const frame = node("div", undefined, "ss-camera");
      const caption = node("div");
      const score = Number.isFinite(camera.score) ? " · " + (camera.score * 100).toFixed(1) + "%" : "";
      caption.append(node("p", camera.name + score), node("p", camera.provenance?.collection || camera.source_file),
        node("p", data.case.linked ? "Records linked" : "Unlinked observations"));
      frame.append(image(camera.media, "Camera frame: " + camera.name), caption);
      target.replaceChildren(frame);
    } catch { target.textContent = "Camera evidence unavailable. Open Wildlife to retry."; }
  }
  async function discovery() {
    const target = body("overview-discovery");
    try {
      const data = await read("/api/discovery");
      if (data.state !== "ready") {
        target.textContent = data.message || "Registry is building. Open Discovery to follow progress.";
        if (data.state === "building") setTimeout(discovery, 5000);
        return;
      }
      const leads = (data.clusters || []).filter(c => c.state === "candidate").slice(0, 3);
      if (!leads.length) { target.textContent = "No candidate leads in the registry."; return; }
      const list = node("ol");
      for (const [index, lead] of leads.entries()) {
        const item = node("li");
        const link = node("a", lead.id, "ss-lead-link");
        link.href = "/discovery?lead=" + encodeURIComponent(lead.id);
        item.append(link, node("span", (lead.sources === 1 ? "1 source file" : lead.sources + " distinct files") + " · " + Math.round(lead.priority * 100) + "% priority"));
        list.append(item);
      }
      target.replaceChildren(list);
    } catch { target.textContent = "Registry unavailable. Open Discovery to retry."; }
  }
  void survey();
  void listening();
  void wildlife();
  void discovery();
})();
