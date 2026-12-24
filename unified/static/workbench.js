(() => {
  "use strict";
  const view = document.body.dataset.view;
  if (view === "wildlife") {
    const script = document.createElement("script");
    script.src = "/unified/taxa.js";
    document.head.append(script);
  }
  if (view !== "surveys") {
    const tab = {listen: "listen-tab", wildlife: "evidence-tab", discovery: "discovery-tab"}[view];
    if (tab) document.getElementById(tab)?.click();
    if (view === "discovery") {
      const lead = new URLSearchParams(location.search).get("lead");
      if (lead) {
        const selectLead = () => {
          const button = [...document.querySelectorAll("[data-cluster]")].find(b => b.dataset.cluster === lead);
          if (!button) return;
          observer.disconnect();
          button.click();
          button.scrollIntoView({block: "nearest"});
        };
        const observer = new MutationObserver(selectLead);
        observer.observe(document.getElementById("discovery"), {childList: true, subtree: true});
        selectLead();
      }
    }
    return;
  }
  const survey = document.getElementById("survey");
  const params = new URLSearchParams(location.search);
  const tools = document.createElement("div");
  tools.className = "ss-survey-tools";
  const send = document.createElement("button");
  send.type = "button";
  send.textContent = "Send to Discovery";
  const status = document.createElement("span");
  status.setAttribute("role", "status");
  tools.append(send, status);
  document.querySelector(".intro").after(tools);
  let initialized = false, tourStarted = false, importOpened = false, runList = [], selected = "", revision = 0;
  const storage = {
    get() { try { return localStorage.getItem("shola-survey") || ""; } catch { return ""; } },
    set(id) { try { localStorage.setItem("shola-survey", id); } catch {} }
  };
  function refreshTools() {
    const run = runList.find(r => r.id === survey.value);
    const eligible = run && /^[a-f0-9]{32}$/i.test(run.id) && run.state === "ready" && !run.simulated && !run.featureOnly;
    tools.hidden = !eligible;
    tools.style.display = eligible ? "" : "none";
    if (!eligible) status.textContent = "";
  }
  async function update() {
    const current = ++revision;
    try {
      const res = await fetch("/api/runs");
      if (!res.ok) return;
      const runs = await res.json();
      if (current !== revision) return;
      runList = runs;
      const options = [...survey.options].map(o => o.value);
      if (!runs.length || !options.includes(runs[0].id)) return;
      if (!initialized) {
        initialized = true;
        const wanted = params.has("tour") ? runs.find(r => r.id.startsWith("fieldpack-"))?.id : (params.get("survey") || storage.get());
        if (wanted && options.includes(wanted) && survey.value !== wanted) {
          survey.value = wanted;
          survey.dispatchEvent(new Event("change"));
        }
      }
      selected = survey.value;
      refreshTools();
      if (params.has("import") && !importOpened) {
        importOpened = true;
        document.getElementById("import").click();
      }
      if (params.has("tour") && !tourStarted && !document.getElementById("guide").hidden) {
        tourStarted = true;
        document.getElementById("guide").click();
      }
    } catch {}
  }
  survey.addEventListener("change", () => {
    selected = survey.value;
    storage.set(selected);
    status.textContent = "";
    refreshTools();
  });
  send.addEventListener("click", async () => {
    const id = survey.value;
    send.disabled = true;
    status.textContent = "Sending survey…";
    try {
      const res = await fetch("/api/unified/attach/" + encodeURIComponent(id), {method: "POST"});
      const data = await res.json();
      if (!res.ok) throw Error(typeof data.detail === "string" ? data.detail : "Could not send survey.");
      location.href = "/discovery";
    } catch (error) {
      status.textContent = error.message || "Could not send survey.";
      send.disabled = false;
    }
  });
  new MutationObserver(() => { void update(); }).observe(survey, {childList: true});
  new MutationObserver(() => { if (params.has("tour") && !tourStarted) void update(); })
    .observe(document.getElementById("guide"), {attributes: true, attributeFilter: ["hidden"]});
  void update();
  setInterval(() => { void update(); }, 4000);
})();
