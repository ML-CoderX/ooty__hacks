(() => {
  "use strict";
  function escapeText(value) {
    return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  }
  function regionStyle(box) {
    if (!Array.isArray(box) || box.length !== 4 || !box.every(n => typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= 1)) return "";
    const [x,y,r,b] = box;
    if (r <= x || b <= y) return "";
    const p = n => Number((n * 100).toFixed(5));
    return 'left:'+p(x)+'%;top:'+p(y)+'%;width:'+p(r-x)+'%;height:'+p(b-y)+'%';
  }
  const group = r => r.kind === "image" ? "image" : r.category === "rain" ? "rain" : "audio";
  function matchingEvents(rows, kind, query) {
    const term = String(query || "").trim().toLowerCase();
    return rows.filter(r => group(r) === kind && [r.name, r.site, r.id].join(" ").toLowerCase().includes(term));
  }
  function nearbyMarkup(items) {
    if (!Array.isArray(items) || !items.length) return "";
    const score = n => typeof n === "number" && Number.isFinite(n) ? n.toFixed(3) : "—";
    return '<h3>Nearby windows</h3><div class="check-list">'+items.map(p=>`<div><span>${escapeText(p.name)}</span><b>${score(p.score)}</b></div>`).join("")+'</div><p class="check-muted">Same recording within ±3 seconds, with double weight for the center window. These scores provide advisory context.</p>';
  }
  if (typeof module !== "undefined" && module.exports) module.exports = {regionStyle, escapeText, matchingEvents, nearbyMarkup};
  if (typeof document === "undefined") return;

  const esc = escapeText;
  const glyph = '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="6"/><path d="m14.5 14.5 6 6M7 10h6m-3-3v6"/></svg>';
  const params = new URLSearchParams(location.search);
  const survey = document.getElementById("survey");
  if (!survey) return;
  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "check-trigger";
  trigger.innerHTML = glyph + " Cross-check";
  document.querySelector(".intro .inline")?.append(trigger);
  const dialog = document.createElement("dialog");
  dialog.id = "cross-check";
  dialog.setAttribute("aria-labelledby", "check-title");
  dialog.innerHTML = `
    <div class="check-shell">
      <header class="check-head"><div><div class="check-kicker">${glyph} Field review</div><h2 id="check-title">Second opinion</h2><p>Inspect the evidence with an independent analysis.</p></div>
      <button type="button" id="check-close" aria-label="Close second opinion">×</button></header>
      <div class="check-controls"><div class="check-tabs" role="group" aria-label="Evidence type">
        <button type="button" data-kind="image">Camera</button><button type="button" data-kind="audio">Audio</button><button type="button" data-kind="rain">Rain</button>
      </div><div class="check-select"><label for="check-search">Find observation</label><input id="check-search" type="search" placeholder="Search filename or site"><select id="check-event" aria-label="Select observation"></select><small id="check-count"></small></div></div>
      <div class="check-grid"><section class="check-evidence"><div class="check-eyebrow">Field evidence</div>
      <div id="check-frame"></div><div id="check-original"></div></section>
      <section class="check-opinion"><div class="check-eyebrow">Independent analysis</div>
      <button type="button" id="check-run">Run cross-check <span aria-hidden="true">↗</span></button>
      <div id="check-results" role="status" aria-live="polite"></div></section></div>
      <footer class="check-foot">Model scores are uncalibrated suggestions. Verify against the original evidence.</footer>
    </div>`;
  document.body.append(dialog);
  const q = s => dialog.querySelector(s);
  let rows = [], run = "", kind = "image", event = "", revision = 0, controller, opener;
  const endpoint = () => "/api/runs/" + encodeURIComponent(run);
  async function json(url, signal) {
    const res = await fetch(url, {signal});
    const data = await res.json();
    if (!res.ok) throw Error(typeof data.detail === "string" ? data.detail : "Analysis is unavailable.");
    return data;
  }
  const score = n => typeof n === "number" && Number.isFinite(n) ? n.toFixed(3) : "—";
  function resetMedia() {
    const audio = q("audio");
    if (audio) { audio.pause(); audio.removeAttribute("src"); audio.load(); }
  }
  function cancel() { revision++; controller?.abort(); controller = null; }
  function options(preferred) {
    const list = matchingEvents(rows, kind, q("#check-search").value);
    const select = q("#check-event");
    const visible = list.slice(0, 150);
    const requested = list.find(r => r.id === preferred);
    if (requested && !visible.includes(requested)) visible.push(requested);
    q("#check-count").textContent = list.length > 150 ? "Showing first 150. Search to narrow results." : list.length+(list.length===1 ? " observation" : " observations");
    select.innerHTML = visible.map(r => `<option value="${esc(r.id)}">${esc(r.name)}${r.kind === "audio" ? " · "+Number(r.start||0).toFixed(1)+"s" : ""}</option>`).join("") || '<option value="">No observations</option>';
    event = list.some(r => r.id === preferred) ? preferred : list[0]?.id || "";
    select.value = event;
    select.disabled = !list.length;
    dialog.querySelectorAll("[data-kind]").forEach(b => {
      b.setAttribute("aria-pressed", String(b.dataset.kind === kind));
      b.disabled = !rows.some(r => group(r) === b.dataset.kind);
    });
    evidence();
  }
  function evidence() {
    cancel(); resetMedia();
    const r = rows.find(x => x.id === event);
    const frame = q("#check-frame");
    frame.innerHTML = "";
    q("#check-original").innerHTML = "";
    q("#check-results").innerHTML = '<p>Run a cross-check to compare independent suggestions.</p>';
    q("#check-run").disabled = !r;
    if (!r) return;
    const id = encodeURIComponent(r.id);
    frame.innerHTML = r.kind === "image"
      ? `<div class="check-photo"><img src="${endpoint()}/image/${id}" alt="Selected camera observation"><div class="check-boxes"></div></div>`
      : `<div class="check-spectrum"><img src="${endpoint()}/plot/${id}?context=false" alt="Spectrogram of selected audio"></div><audio controls preload="metadata" src="${endpoint()}/play/${id}?context=false"></audio>`;
    const suggestions = Array.isArray(r.predictions) ? r.predictions : [];
    q("#check-original").innerHTML = `<h3>Original suggestions</h3><p class="check-source">${esc(r.name)}${r.site ? " · "+esc(r.site) : ""}</p>` + list(suggestions.slice(0,5));
  }
  function list(items) {
    if (!Array.isArray(items) || !items.length) return '<p class="check-muted">No suggestions returned.</p>';
    return '<div class="check-list">'+items.map(p=>`<div><span>${esc(p.name)}</span><b>${score(p.score)}</b></div>`).join("")+'</div>';
  }
  function renderResult(data) {
    let html = `<p class="check-model">${esc(data.model)} · ${esc(data.mode)}</p>`;
    if (data.mode === "unavailable") html += '<p>Independent analysis is unavailable.</p>';
    if (kind === "image" && Array.isArray(data.regions)) {
      const overlay = q(".check-boxes");
      if (overlay) overlay.innerHTML = data.regions.map((r,i) => {
        const style = regionStyle(r.box);
        return style ? `<div class="check-box" style="${style}"><span>${i+1}</span></div>` : "";
      }).join("");
      html += '<h3>Region hypotheses</h3>';
      html += data.regions.map((r,i)=>`<div class="check-region"><strong>${i+1} · ${esc(r.label)}</strong><b>${score(r.score)}</b>${list(r.species)}</div>`).join("") || '<p>No regions returned.</p>';
      html += '<p class="check-muted">Boxes mark candidate regions and do not establish animal counts.</p>';
    } else if (kind !== "image" && data.mode !== "unavailable") {
      for (const [title, items] of [["Sound types",data.predictions],["Animal sounds",data.animals],["Interference",data.interference]]) {
        html += `<h3>${title}</h3>`+list(items);
      }
    }
    if (kind === "image" && data.visual?.length) {
      html += '<details><summary>CLIP · exploratory matches</summary><p class="check-muted">Center crop ranked by cosine similarity across 100 descriptions. First choice matched 2 of 16 FieldPack frames. Even unrelated images have a closest match.</p>'+list(data.visual)+'</details>';
    }
    if (Array.isArray(data.taxa) && data.taxa.length) {
      html += '<details><summary>'+esc(data.scope)+' · group leaders</summary><p class="check-muted">Strongest label per group. Weak scores do not establish presence.</p><div class="check-list">'+data.taxa.map(t=>`<div><span>${esc(t.group)} · ${esc(t.name)}</span><b>${score(t.score)}</b></div>`).join("")+'</div></details>';
    }
    if (kind !== "image") html += nearbyMarkup(data.context);
    if (data.note) html += `<p class="check-muted">${esc(data.note)}</p>`;
    q("#check-results").innerHTML = html;
  }
  q("#check-run").onclick = async () => {
    if (!event) return;
    cancel(); const current = revision; controller = new AbortController();
    q("#check-run").disabled = true;
    q("#check-results").innerHTML = '<p>Analyzing this observation…</p>';
    try {
      const data = await json("/api/second/"+encodeURIComponent(run)+"/"+encodeURIComponent(event), controller.signal);
      if (current === revision) renderResult(data);
    } catch (e) {
      if (current === revision) q("#check-results").textContent = e.message || "Analysis failed.";
    } finally {
      if (current === revision) q("#check-run").disabled = false;
    }
  };
  q("#check-event").onchange = e => { event = e.target.value; evidence(); };
  q("#check-search").oninput = () => options(event);
  dialog.querySelectorAll("[data-kind]").forEach(b => b.onclick = () => { kind = b.dataset.kind; q("#check-search").value = ""; options(); });
  q("#check-close").onclick = () => dialog.close();
  dialog.addEventListener("keydown", e => e.stopPropagation());
  dialog.addEventListener("close", () => { cancel(); resetMedia(); q("#check-frame").innerHTML = ""; opener?.focus(); });
  async function open(id, source) {
    if (dialog.open) return;
    opener = source || trigger;
    run = survey.value;
    if (!run || run === "Loading surveys") return;
    rows = []; event = ""; kind = "image"; q("#check-search").value = "";
    dialog.querySelectorAll("[data-kind],#check-search,#check-event").forEach(el=>el.disabled=true);
    q("#check-event").innerHTML = '<option value="">Loading observations…</option>';
    q("#check-frame").innerHTML = ""; q("#check-original").innerHTML = ""; q("#check-count").textContent = "";
    dialog.showModal();
    dialog.scrollTop = 0;
    q("#check-results").textContent = "Loading observations…";
    q("#check-run").disabled = true;
    cancel(); const current = revision; controller = new AbortController();
    try {
      const signal = controller.signal;
      let data = await json(endpoint(), signal);
      while (current === revision && ["waiting","analysing"].includes(data.state)) {
        q("#check-results").textContent = "Preparing survey · "+data.done+" of "+data.total+" files. This panel will update automatically.";
        await new Promise(resolve=>setTimeout(resolve,900));
        if (current !== revision) return;
        data = await json(endpoint(), signal);
      }
      if (current !== revision) return;
      if (data.state !== "ready" || data.featureOnly) throw Error("Select a completed survey with original photos or recordings.");
      rows = (data.rows || []).filter(r => r.kind === "image" || r.kind === "audio");
      q("#check-search").disabled = false;
      const selected = rows.find(r => r.id === id);
      kind = selected ? group(selected) : rows.some(r=>group(r)==="image") ? "image" : rows.some(r=>group(r)==="audio") ? "audio" : "rain";
      options(id);
    } catch (e) {
      if (current === revision) {
        q("#check-event").innerHTML = '<option value="">No observations</option>';
        q("#check-results").textContent = e.message || "Could not load observations.";
      }
    }
  }
  trigger.onclick = () => open(null, trigger);
  function contextAction() {
    const host = document.querySelector("#detail .heading") || document.querySelector(".camera-scene aside");
    if (!host || host.querySelector(".check-context")) return;
    const media = document.querySelector("#detail .frame img, #detail audio, .camera-scene .enlarge img");
    const match = media?.getAttribute("src")?.match(/\/api\/runs\/([^/]+)\/(?:image|play)\/([^?/#]+)/);
    if (!match || decodeURIComponent(match[1]) !== survey.value) return;
    const button = document.createElement("button");
    button.type = "button"; button.className = "check-trigger check-context";
    button.innerHTML = glyph+" Cross-check this evidence";
    button.onclick = () => open(decodeURIComponent(match[2]), button);
    host.append(button);
  }
  const content = document.getElementById("content");
  if (content) new MutationObserver(contextAction).observe(content, {childList:true,subtree:true});
  contextAction();
  if (params.get("check") === "1") {
    const ready = () => {
      if (!survey.options.length || survey.value === "Loading surveys") return;
      observer.disconnect();
      const wanted = params.get("survey");
      if (wanted && [...survey.options].some(o=>o.value===wanted) && survey.value!==wanted) {
        survey.value = wanted;
        survey.dispatchEvent(new Event("change"));
      }
      open(params.get("event"), trigger);
    };
    const observer = new MutationObserver(ready);
    observer.observe(survey, {childList:true,subtree:true});
    ready();
  }
})();
