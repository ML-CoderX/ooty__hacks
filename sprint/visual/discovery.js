(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const make = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = String(text);
    return n;
  };
  const pct = n => Number.isFinite(n) ? Math.round(n * 100) + "%" : "Unavailable";
  let data = null, selected = null, member = null, filter = "candidate", busy = false, building = false, lastReview = null, timer;
  const status = text => { el("discovery-status").textContent = text; };
  async function request(url, options) {
    const res = await fetch(url, options);
    if (!res.ok) throw Error("Request failed (" + res.status + ")");
    return res.json();
  }
  async function load() {
    if (busy) return;
    busy = true;
    try {
      const result = await request("/api/discovery");
      if (result.state === "building") {
        building = true;
        status(result.message || "Building the signal registry…");
        clearTimeout(timer);
        timer = setTimeout(load, 2000);
      } else if (result.state === "ready") {
        building = false;
        apply(result);
        status((result.issues || []).join(" · "));
      } else { building = false; status(result.message || "Registry unavailable."); }
    } catch {
      status("Could not load the registry. " + (building ? "Retrying shortly." : "Reopen Discovery to retry."));
      if (building) { clearTimeout(timer); timer = setTimeout(load, 5000); }
    }
    finally { busy = false; if (data) renderDetail(); }
  }
  function apply(result) {
    data = result;
    lastReview = Object.keys(data.reviews || {}).at(-1) || null;
    if (!visible().some(c => c.id === selected)) selected = visible()[0]?.id;
    const cluster = current();
    if (!cluster?.members.includes(member)) member = cluster?.representative;
    el("discovery-content").hidden = false;
    render();
  }
  function current() { return data?.clusters.find(c => c.id === selected); }
  function visible() {
    return (data?.clusters || []).filter(c => filter === "all" ||
      (filter === "candidate" && c.state === "candidate") ||
      (filter === "repeat" && c.state === "candidate" && c.sources > 1) ||
      (filter === "single" && c.state === "candidate" && c.sources <= 1) ||
      (filter === "reference" && c.state === "reference"));
  }
  function select(id) {
    selected = id;
    member = current()?.representative;
    render();
  }
  function render() {
    const s = data.summary || {};
    el("discovery-summary").replaceChildren(...[
      ["Observations", s.observations], ["Known", s.known], ["Background", s.background],
      ["Ambiguous", s.ambiguous], ["Unfamiliar", s.unfamiliar]
    ].map(([label, value]) => {
      const card = make("div", "summary-stat");
      card.append(make("strong", "", value ?? "—"), make("span", "", label));
      return card;
    }));
    const list = visible();
    const buttons = list.map(c => {
      const b = make("button", "cluster-choice");
      b.dataset.cluster = c.id;
      b.setAttribute("aria-pressed", String(c.id === selected));
      b.append(make("strong", "", c.id), make("span", "", c.kind + " · " + c.sources + " source" + (c.sources === 1 ? "" : "s") + " · " + c.state), make("b", "", pct(c.priority)));
      b.onclick = () => select(c.id);
      return b;
    });
    el("cluster-list").replaceChildren(...(buttons.length ? buttons : [make("p", "", "No signals match this filter.")]));
    const map = make("div", "map-plot");
    map.setAttribute("role", "group");
    map.setAttribute("aria-label", "Signals by novelty and reliability");
    const range = key => {
      const values = list.map(c => c[key]).filter(Number.isFinite);
      const lo = values.length ? Math.min(...values) : 0;
      const hi = values.length ? Math.max(...values) : 1;
      const pad = Math.max(.06, (hi - lo) * .12);
      return [Math.max(0, lo - pad), Math.min(1, hi + pad)];
    };
    const [x0, x1] = range("reliability"), [y0, y1] = range("novelty");
    const occupied = [];
    for (const c of list) {
      const b = make("button", "map-point");
      const x = 7 + 86 * ((c.reliability || 0) - x0) / (x1 - x0 || 1);
      const y = 9 + 82 * ((c.novelty || 0) - y0) / (y1 - y0 || 1);
      let px = x, py = y;
      for (let step = 0; step < 24; step++) {
        const angle = step * 2.4, radius = step * .75;
        px = Math.max(3, Math.min(97, x + Math.cos(angle) * radius));
        py = Math.max(5, Math.min(95, y + Math.sin(angle) * radius * 1.5));
        if (!occupied.some(p => Math.hypot((p.x-px)*2.8, (p.y-py)*1.4) < 11)) break;
      }
      occupied.push({x:px, y:py});
      b.style.left = px + "%";
      b.style.bottom = py + "%";
      b.style.setProperty("--point-size", Math.min(25, 10 + 3 * Math.sqrt(c.sources || 1)) + "px");
      b.title = c.id + " · " + pct(c.priority) + " priority · " + pct(c.recurrence) + " recurrence";
      b.setAttribute("aria-label", b.title);
      b.setAttribute("aria-pressed", String(c.id === selected));
      b.onclick = () => select(c.id);
      map.append(b);
    }
    const axes = make("div", "map-axes");
    axes.append(make("span", "", pct(x0)), make("span", "", pct(x1)));
    const yrange = make("div", "map-y-range");
    yrange.append(make("span", "", pct(y1)), make("span", "", pct(y0)));
    el("signal-map").replaceChildren(yrange, map, axes);
    renderDetail();
    renderImpact();
  }
  function renderDetail() {
    const box = el("case-detail"), c = current();
    box.querySelectorAll("audio").forEach(a => a.pause());
    box.replaceChildren();
    document.querySelectorAll("[data-decision]").forEach(b => { b.disabled = !c || busy || building; });
    el("undo-review").disabled = !lastReview || busy || building;
    el("evidence-files").disabled = busy || building;
    if (!c) { box.append(make("p", "", "Select a signal to inspect.")); return; }
    const row = data.rows[member];
    box.append(make("h3", "case-id", c.id), make("p", "case-warning", "Potential unfamiliar signal · " + c.state));
    if (row) {
      const media = make("div", "discovery-media");
      if (row.kind === "audio") {
        media.classList.add("audio-media");
        if (row.plot) { const img = make("img"); img.src = row.plot; img.alt = "Field recording spectrogram"; media.append(img); }
        if (row.media) {
          const a = make("audio"); a.controls = true; a.preload = "metadata"; a.src = row.media;
          const layers = make("div", "member-choices layer-choices");
          const hint = make("p", "case-meta", "Estimated components, not identified callers.");
          const message = make("p", "case-meta");
          message.setAttribute("role", "status");
          a.addEventListener("error", () => { message.textContent = "This component is unavailable or silent."; });
          ["Original", "Layer 1", "Layer 2"].forEach((label, index) => {
            const b = make("button", "quiet", label);
            b.setAttribute("aria-pressed", String(index === 0));
            b.onclick = () => {
              a.pause();
              a.src = index === 0 ? row.media : "/api/discovery/layers/" + encodeURIComponent(row.id) + "/" + index;
              message.textContent = "";
              layers.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
            };
            layers.append(b);
          });
          media.append(a, layers, hint, message);
        }
      } else if (row.media) { const img = make("img"); img.src = row.media; img.alt = "Field camera evidence"; media.append(img); }
      box.append(media, make("strong", "", row.name), make("p", "case-meta", [row.site, row.time, row.kind].filter(Boolean).join(" · ")));
      const choices = make("div", "member-choices");
      choices.setAttribute("aria-label", "Inspect examples");
      c.members.forEach((id, i) => {
        const b = make("button", "quiet", "Example " + (i + 1));
        b.setAttribute("aria-pressed", String(id === member));
        b.onclick = () => { member = id; renderDetail(); };
        choices.append(b);
      });
      box.append(choices);
      if (row.predictions?.length) box.append(make("p", "case-meta", "Model suggestions: " + row.predictions.map(p => p.name + " " + pct(p.score)).join(" · ")));
    }
    const metrics = make("div", "case-metrics");
    for (const [label, value] of [["Priority", c.priority], ["Novelty", c.novelty], ["Recurrence", c.recurrence], ["Reliability", c.reliability]]) {
      const item = make("div");
      item.append(make("strong", "", pct(value)), make("span", "", label));
      metrics.append(item);
    }
    box.append(metrics, make("p", "case-meta", "Uncertainty " + pct(c.uncertainty) + " · Confidence " + pct(c.confidence) + ". Scores are uncalibrated review aids."));
    const reasons = make("ul", "case-reasons");
    (c.reasons || []).forEach(r => reasons.append(make("li", "", r)));
    box.append(reasons);
    if (c.links?.length) {
      const related = make("div", "member-choices");
      related.append(make("span", "case-meta", "Nearby context"));
      for (const id of c.links) {
        const row = data.rows[id];
        const b = make("button", "quiet", row?.name || id);
        b.onclick = () => {
          const group = data.clusters.find(g => g.members.includes(id));
          if (!group) return;
          filter = "all";
          document.querySelectorAll("[data-filter]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.filter === "all")));
          selected = group.id; member = id; render();
        };
        related.append(b);
      }
      box.append(related);
    }
    if (c.proximity) {
      const proximity = typeof c.proximity === "object"
        ? Object.entries(c.proximity).map(([name, value]) => name + " " + pct(value)).join(" · ")
        : pct(c.proximity);
      box.append(make("p", "case-meta", "Reference proximity: " + proximity));
    }
    box.append(make("p", "case-meta", "Separate files can contain the same encounter."));
  }
  function renderImpact() {
    const table = make("table", "impact-table");
    const head = make("tr");
    ["Measure", "Before", "After"].forEach(t => head.append(make("th", "", t)));
    const thead = make("thead"); thead.append(head); table.append(thead);
    const body = make("tbody");
    for (const [key, label] of [["candidates", "Candidates"], ["clusters", "Clusters"], ["recurring", "Recurring"], ["known", "Known"], ["reassessed", "Reassessed non-seed"]]) {
      const r = make("tr");
      r.append(make("th", "", label), make("td", "", key === "reassessed" ? 0 : data.before?.[key] ?? "—"), make("td", "", key === "reassessed" ? data.reassessed ?? 0 : data.after?.[key] ?? "—"));
      body.append(r);
    }
    table.append(body);
    el("impact-table").replaceChildren(table);
    el("impact-note").textContent = (data.learned ?? 0) + " expert decisions saved. Reassessed counts changed observations beyond the reviewed examples. Known observations remain part of the record.";
  }
  async function review(decision, id = member) {
    if (busy || building || !id) return;
    busy = true;
    document.querySelectorAll("[data-decision], #undo-review").forEach(b => b.disabled = true);
    try {
      const result = await request("/api/discovery/review", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({id, decision})});
      lastReview = decision === "undo" ? null : id;
      apply(result);
      el("review-status").textContent = decision === "undo" ? "Review undone." : "Saved as " + decision + ". Review impact updated.";
    } catch { el("review-status").textContent = "Review could not be saved. Try again."; }
    finally { busy = false; renderDetail(); }
  }
  document.querySelectorAll("[data-filter]").forEach(b => b.onclick = () => {
    filter = b.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    const list = visible();
    if (!list.some(c => c.id === selected)) { selected = list[0]?.id; member = current()?.representative; }
    if (data) render();
  });
  document.querySelectorAll("[data-decision]").forEach(b => b.onclick = () => review(b.dataset.decision));
  el("undo-review").onclick = () => review("undo", lastReview);
  el("evidence-files").onchange = async event => {
    if (busy || building || !event.target.files.length) return;
    const form = new FormData();
    for (const file of event.target.files) form.append("files", file);
    busy = true;
    status("Importing evidence…");
    try {
      const result = await request("/api/discovery/import", {method:"POST", body:form});
      if (result.state === "building") {
        building = true;
        status(result.message || "Building the updated registry…");
        clearTimeout(timer);
        timer = setTimeout(load, 2000);
      } else {
        apply(result);
        status("Evidence imported. " + (result.issues || []).join(" · "));
      }
    } catch { status("Import failed. Check the files and try again."); }
    finally { busy = false; event.target.value = ""; if (data) renderDetail(); }
  };
  el("discovery-tab").addEventListener("click", () => { if (!data) void load(); });
  el("discovery-tab").addEventListener("discovery-open", () => { if (!data || building) void load(); });
  el("discovery-tab").addEventListener("keydown", event => {
    if (["Home", "End", "ArrowLeft", "ArrowRight"].includes(event.key)) setTimeout(() => {
      if (!el("discovery").hidden && !data) void load();
    }, 0);
  });
})();
