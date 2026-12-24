"""Compose the local workbenches with the shared Shola Signal navigation."""
from html import escape
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
VIEWS = {
    "overview": ("/", "Overview"),
    "surveys": ("/surveys", "Survey desk"),
    "listen": ("/listen", "Listening"),
    "wildlife": ("/wildlife", "Wildlife"),
    "discovery": ("/discovery", "Discovery"),
    "ghost-population": ("/ghost-population", "Ghost Population"),
}
MARK = '<svg viewBox="0 0 44 44" width="36" height="36" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M4 20v5m6-10v15m6-21v26m6-21v17m6-24v30m6-22v14m6-10v6"/></svg>'


def shell(view: str) -> str:
    links = "".join(
        f'<a href="{path}"' + (' aria-current="page"' if name == view else '') + f'>{label}</a>'
        for name, (path, label) in VIEWS.items()
    )
    action = ('<button id="import" class="ss-import" type="button">Import survey</button>'
              if view == "surveys" else '<a class="ss-import" href="/surveys?import=1">Import survey</a>')
    return f'<header class="ss-header"><div class="ss-bar"><a class="ss-brand" href="/">{MARK}<span>Shola Signal</span></a><nav class="ss-nav" aria-label="Main navigation">{links}</nav>{action}</div></header>'


def page(view: str) -> str:
    if view not in VIEWS:
        raise ValueError("Unknown view")
    if view == "overview":
        return overview()
    if view == "ghost-population":
        return ghost_population()
    if view == "surveys":
        html = (ROOT / "web/index.html").read_text(encoding="utf-8")
        html = html.replace("</head>", '<link rel="stylesheet" href="/unified/check.css"></head>')
        html = html.replace("</body>", '<script src="/unified/check.js" defer></script></body>')
        html = re.sub(r"<header>.*?</header>", shell(view) + '<div class="ss-survey-tabs"><nav id="nav" aria-label="Survey views"></nav></div>', html, count=1, flags=re.S)
    else:
        html = (ROOT / "sprint/visual/index.html").read_text(encoding="utf-8")
        html = html.replace('href="style.css"', 'href="/lab/style.css"').replace('href="discovery.css"', 'href="/lab/discovery.css"')
        html = html.replace('src="preview.js"', 'src="/lab/preview.js"').replace('src="discovery.js"', 'src="/lab/discovery.js"')
        tabs = '<div class="ss-internal-tabs" hidden><button id="listen-tab" role="tab" aria-selected="true" aria-controls="listening"></button><button id="evidence-tab" role="tab" aria-selected="false" aria-controls="evidence"></button><button id="discovery-tab" role="tab" aria-selected="false" aria-controls="discovery"></button></div>'
        html = re.sub(r'<header class="masthead">.*?</header>', shell(view) + tabs, html, count=1, flags=re.S)
    html = html.replace("</head>", '<link rel="stylesheet" href="/unified/shell.css"></head>')
    html = html.replace("<body>", f'<body class="ss-page" data-view="{escape(view)}">')
    return html.replace("</body>", '<script src="/unified/workbench.js" defer></script></body>')


def overview() -> str:
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Shola Signal · Field intelligence</title><link rel="stylesheet" href="/unified/shell.css"></head>
<body class="ss-page ss-overview" data-view="overview">{shell("overview")}
<main class="ss-main">
<section class="ss-hero" aria-labelledby="overview-title">
  <div class="ss-hero-copy"><h1 id="overview-title">Listen to the forest.</h1><p>Explore recordings, camera evidence and emerging signals from the Western Ghats.</p>
  <div class="ss-actions"><a class="ss-primary" href="/surveys?tour=1">Start field tour</a><a class="ss-link" id="overview-open" href="/surveys">Open survey</a></div></div>
</section>
<section class="ss-survey-summary" aria-label="Active survey">
  <div class="ss-survey-name"><span>Active survey</span><h2 id="active-survey">Loading survey…</h2></div>
  <div class="ss-metrics" id="overview-metrics" aria-label="Survey metrics" aria-live="polite"><p>Loading survey metrics…</p></div>
</section>
<section class="ss-feature" aria-labelledby="overview-occupancy">
  <div><h2 id="overview-occupancy">Ghost Population</h2><p>Compare estimated species presence across four survey waves.</p></div>
  <a class="ss-secondary" href="/ghost-population">View occupancy</a>
</section>
<section class="ss-examples" aria-labelledby="overview-examples">
  <div class="ss-section-heading"><h2 id="overview-examples">FieldPack examples</h2><a class="ss-link" href="/surveys?check=1&amp;survey=fieldpack-v4&amp;event=bbfe86fc82ae43c1-0">Cross-check field evidence</a></div>
  <div class="ss-evidence-grid"><section class="ss-panel" id="overview-listening"><h3>Listening station</h3><div class="ss-panel-body">Loading recordings…</div><a href="/listen">Open listening</a></section>
  <section class="ss-panel" id="overview-wildlife"><h3>Wildlife evidence</h3><div class="ss-panel-body">Loading field evidence…</div><a href="/wildlife">Inspect wildlife</a></section>
  <section class="ss-panel" id="overview-discovery"><h3>Discovery leads</h3><div class="ss-panel-body">Loading registry…</div><a href="/discovery">Open discovery</a></section></div>
</section>
<p id="model-status" role="status"></p></main><script src="/unified/overview.js" defer></script><script src="/unified/models.js" defer></script></body></html>'''


def ghost_population() -> str:
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ghost Population · Shola Signal</title>
<link rel="stylesheet" href="/unified/shell.css"><link rel="stylesheet" href="/unified/ghost-population.css"></head>
<body class="ss-page ss-ghost" data-view="ghost-population">{shell("ghost-population")}
<main class="ss-main">
  <header class="ghost-heading">
    <div><h1>Ghost Population</h1><p>Species occupancy estimates from synthetic survey data.</p></div>
    <button id="ghost-run" class="ss-primary" type="button">Run model offline</button>
  </header>
  <p id="ghost-status" role="status">Preparing occupancy predictions…</p>
  <noscript><p>Enable JavaScript to run the model and browse predictions.</p></noscript>
  <section id="ghost-results" aria-labelledby="ghost-table-title" hidden>
    <div class="ghost-controls">
      <div class="ghost-controls-heading">
        <h2 id="ghost-table-title">Occupancy by survey wave</h2>
        <div class="ghost-controls-meta"><p id="ghost-summary"></p><button id="ghost-reset" class="ss-secondary" type="button" disabled>Reset filters</button></div>
      </div>
      <div class="ghost-filters">
        <label>Cohort <select id="ghost-cohort"><option value="BLIND">BLIND sites</option><option value="CAL">CAL sites</option><option value="">All sites</option></select></label>
        <label>Region <select id="ghost-region"><option value="">All regions</option></select></label>
        <label>Site <select id="ghost-site"><option value="">All sites</option></select></label>
        <label>Species <select id="ghost-species"><option value="">All species</option></select></label>
      </div>
      <p id="ghost-cal-note" hidden>CAL sites were used to train the installed model.</p>
    </div>
    <div class="ghost-table-scroll" tabindex="0" role="region" aria-labelledby="ghost-table-title">
      <table class="ghost-table" aria-labelledby="ghost-table-title">
        <thead><tr id="ghost-columns"><th scope="col" class="ghost-site-column">Site</th><th scope="col" class="ghost-species-column">Species</th></tr></thead>
        <tbody id="ghost-rows"></tbody>
      </table>
    </div>
    <footer class="ghost-footer">
      <span id="ghost-count" aria-live="polite"></span>
      <div class="ghost-pagination" id="ghost-pagination" role="group" aria-label="Prediction pages">
        <button class="ss-secondary" type="button" id="ghost-prev">Previous</button><button class="ss-secondary" type="button" id="ghost-next">Next</button>
      </div>
    </footer>
  </section>
</main><script src="/unified/ghost-population.js" defer></script></body></html>'''
