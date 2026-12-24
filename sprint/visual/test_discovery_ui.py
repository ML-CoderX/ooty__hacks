"""Discovery controls and review workflow in the projector preview."""
from pathlib import Path
import json
import subprocess

from test_preview import browser

HERE = Path(__file__).parent


def test_discovery_review_and_undo(browser, tmp_path):
    html = (HERE / "index.html").read_text(encoding="utf-8")
    payload = {
        "state": "ready",
        "rows": {"r1": {"id": "r1", "name": "Field call", "kind": "audio", "site": "Hill", "time": "10:00", "score": .2, "quality": .8, "media": "about:blank", "plot": "about:blank", "predictions": []}},
        "clusters": [{"id": "UNKNOWN-1", "kind": "audio", "members": ["r1"], "representative": "r1", "sources": 1, "novelty": .8, "reliability": .7, "recurrence": .1, "priority": .6, "confidence": .5, "uncertainty": .5, "reasons": ["Unfamiliar"], "state": "candidate", "links": []}],
        "before": {"candidates": 1, "clusters": 1, "recurring": 0, "known": 0},
        "after": {"candidates": 1, "clusters": 1, "recurring": 0, "known": 0},
        "summary": {"observations": 1}, "learned": 0, "reviews": {}, "issues": []
    }
    fixture = """
    const data = PAYLOAD;
    window.fetch = async (url, options) => {
      if (url.includes('/review')) {
        const {id, decision} = JSON.parse(options.body);
        data.reviews = decision === 'undo' ? {} : {[id]: decision};
        data.learned = decision === 'reference' ? 1 : 0;
      }
      return {ok:true, json:async()=>structuredClone(data)};
    };
    """.replace("PAYLOAD", json.dumps(payload))
    scripts = ""
    for filename in ("preview.js", "discovery.js"):
        script = (HERE / filename).read_text(encoding="utf-8")
        html = html.replace(f'<script src="{filename}" defer></script>', "")
        scripts += f"<script>{script}</script>"
    html = html.replace("</body>", f"<script>{fixture}</script>{scripts}</body>")
    html = html.replace("</body>", """<script>
    setTimeout(async () => {
      try {
        const q = s => document.querySelector(s);
        const check = (v, m) => {if (!v) throw Error(m)};
        q('#discovery-tab').click();
        await new Promise(r=>setTimeout(r,30));
        check(!q('#discovery').hidden && q('#cluster-list').innerText.includes('UNKNOWN-1'), 'ranked cases');
        q('[data-decision="reference"]').click();
        await new Promise(r=>setTimeout(r,30));
        check(q('#review-status').innerText.includes('reference'), 'reference feedback');
        q('#undo-review').click();
        await new Promise(r=>setTimeout(r,30));
        check(q('#review-status').innerText.includes('undone'), 'undo feedback');
        document.body.dataset.result='passed';
      } catch(e) {document.body.dataset.result=e.message}
    }, 50);
    </script></body>""")
    path = tmp_path / "test.html"
    path.write_text(html, encoding="utf-8")
    result = subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=1000", "--dump-dom", path.as_uri()], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    import re
    body = re.search(r"<body[^>]*>", result.stdout)
    assert 'data-result="passed"' in result.stdout, (body.group() if body else result.stderr[-1000:])
