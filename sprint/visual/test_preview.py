"""Exercise the projector preview's public controls in an installed browser."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


HERE = Path(__file__).parent


@pytest.fixture
def browser():
    candidates = [
        os.getenv("SHOLA_TEST_BROWSER"),
        shutil.which("chromium"),
        shutil.which("google-chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    pytest.skip("An installed Chromium browser is required for preview tests")


LISTENING = {
    "clips": [
        {"id": "0184", "audio": "about:blank", "plot": "about:blank", "db": [16.7, 19.9]},
        {"id": "0185", "audio": "about:blank", "plot": "about:blank", "db": [7.0, -2.0]},
        {"id": "0186", "audio": "about:blank", "plot": "about:blank", "db": [-1.5, 3.0]},
    ],
    "intervals": [[1, 3.2], [6.2, 8.2]],
    "duration": 10,
}


def check_controls(browser, tmp_path, script, evidence_script="null"):
    document = (HERE / "index.html").read_text(encoding="utf-8")
    css = (HERE / "style.css").read_text(encoding="utf-8")
    app = (HERE / "preview.js").read_text(encoding="utf-8")
    fixtures = f"""
        const fixtureEvidence = {evidence_script};
        window.fetch = async (path) => ({{
            ok: true,
            json: async () => path.startsWith('/api/listening')
                ? {json.dumps(LISTENING)}
                : fixtureEvidence(new URL(path, 'http://localhost').searchParams),
        }});
    """
    assertions = f"""
        const q = (selector) => document.querySelector(selector);
        const check = (pass, message) => {{ if (!pass) throw new Error(message); }};
        const settle = () => new Promise((resolve) => setTimeout(resolve, 30));
        async function test() {{
            try {{
                await settle();
                {script}
                document.body.dataset.testResult = 'passed';
            }} catch (error) {{
                document.body.dataset.testResult = error.message;
            }}
        }}
        test();
    """
    document = document.replace('<link rel="stylesheet" href="style.css">', f"<style>{css}</style>")
    document = document.replace(
        '<script src="preview.js" defer></script>',
        f"<script>{fixtures}</script>",
    ).replace("</body>", f"<script>{app}</script><script>{assertions}</script></body>")
    source = tmp_path / "preview.html"
    source.write_text(document, encoding="utf-8")
    result = subprocess.run(
        [
            browser, "--headless", "--disable-gpu", "--disable-background-networking",
            "--disable-crash-reporter", "--no-first-run",
            f"--user-data-dir={tmp_path / 'profile'}", "--window-size=1280,720",
            "--virtual-time-budget=1000", "--dump-dom", source.as_uri(),
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
    )
    if "crash server failed to launch" in result.stderr and os.environ.get("LOCALAPPDATA", "").find("#!sandbox") >= 0:
        pytest.skip("The Windows application sandbox prevents Chromium from launching")
    assert result.returncode == 0, result.stderr
    test_results = [line for line in result.stdout.splitlines() if "data-test-result=" in line]
    assert test_results and 'data-test-result="passed"' in test_results[0], test_results or result.stderr


def test_listening_challenge_reveals_and_resets(browser, tmp_path):
    check_controls(browser, tmp_path, """
        check(q('#answer').hidden, 'Answer visible initially');
        check(!document.body.innerText.includes('+16.7'), 'dB values shown before reveal');
        q('[data-clip="0185"]').click();
        check(q('[data-clip="0185"]').getAttribute('aria-pressed') === 'true', 'Clip B did not select');
        const plot = q('[data-clip="0186"]').closest('.clip-row').querySelector('.spectrogram');
        const bounds = plot.getBoundingClientRect();
        plot.dispatchEvent(new MouseEvent('click', {clientX: bounds.left + bounds.width / 2}));
        check(q('[data-clip="0186"]').getAttribute('aria-pressed') === 'true', 'Plot click did not select clip');
        check(Math.abs(Number(q('#seek').value) - 5) < 0.1, 'Plot click did not seek to 5 s');
        q('[data-clip="0184"]').click();
        check(Math.abs(Number(q('#seek').value) - 5) < 0.1, 'Align position was lost during switch');
        q('#reveal').click();
        check(!q('#answer').hidden && q('#answer').innerText.includes('+16.7'), 'Reveal did not show signed dB');
        check(q('#answer').innerText.includes('−2.0'), 'Reveal did not show negative dB');
        q('#reset').click();
        check(q('#answer').hidden && Number(q('#seek').value) === 0, 'Reset did not restore blind state');
    """)


def test_wildlife_case_withholds_link_and_simulation_responds(browser, tmp_path):
    check_controls(browser, tmp_path, """
        q('#evidence-tab').click();
        await settle();
        check(q('#listening').hidden && !q('#evidence').hidden, 'Evidence tab did not open');
        check(q('#case-status').innerText.includes('Unlinked'), 'Conflicting records were not withheld');
        check(q('#case-audio').innerText.includes('India'), 'Audio origin missing');
        check(q('#case-image').innerText.includes('United States'), 'Camera origin missing');
        check(q('#coverage-list').innerText.includes('Mammalia'), 'Taxon coverage missing');
        check(q('#drill-status').innerText.includes('Linked'), 'Baseline drill did not link');
        q('#clock-shift').click();
        await settle();
        check(q('#drill-status').innerText.includes('Unlinked'), 'Clock shift did not remove link');
        check(q('#drill-detail').innerText.includes('120 s'), 'Shifted gap missing');
        q('#hide-camera').click();
        await settle();
        check(q('#drill-status').innerText.includes('Camera unavailable'), 'Missing camera state absent');
        check(q('#case-status').innerText.includes('Unlinked'), 'Drill changed recorded case');
    """, """
        (query) => {
            const audio = { name: 'Coyote', score: 0.42, time: '2018-12-02T13:20:39',
                site: 'India', taxon: 'Mammalia', media: 'about:blank', plot: 'about:blank' };
            const image = { ...audio, time: '2014-06-07T19:36:00', site: 'United States' };
            const shift = Number(query.get('shift'));
            const hide = query.get('hide') === '1';
            return {
                case: { audio, image, reasons: ['Site mismatch', 'Time mismatch'], linked: false },
                drill: { audio, image: hide ? null : {...image, site: 'India'}, linked: !shift && !hide,
                    reasons: hide ? ['Camera unavailable'] : shift ? ['Outside time window'] : [],
                    delta_seconds: hide ? null : shift, simulated: true },
                coverage: [{ taxon: 'Mammalia', windows: 5 }],
            };
        }
    """)
