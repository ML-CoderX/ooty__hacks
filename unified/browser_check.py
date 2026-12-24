"""Browser integration check using disposable survey and discovery stores."""
import os
import io
import math
import struct
import wave
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "unified/captures"


def inspect(page, label, width):
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1, label
    page.evaluate("Promise.all([...document.images].filter(i => i.offsetWidth && i.loading !== 'lazy').map(i => i.decode()))")
    if width in (1280, 390):
        page.screenshot(path=OUT / f"{label}-{width}.jpg", quality=88, full_page=True)


def check(browser, url, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(45000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("request", lambda r: errors.append(r.url) if not r.url.startswith((url, "data:", "blob:")) else None)
    page.goto(url)
    page.locator("#overview-metrics .ss-metric, #overview-metrics > *").first.wait_for()
    page.locator("#overview-listening img").wait_for()
    page.locator("#overview-wildlife img").wait_for()
    page.locator("#overview-discovery li").first.wait_for()
    inspect(page, "overview", width)
    lead = page.locator("#overview-discovery a").nth(1)
    lead_id = lead.inner_text()
    lead.click()
    page.locator("#discovery-content").wait_for()
    page.locator("#case-detail h3").get_by_text(lead_id, exact=True).wait_for()
    page.locator('.ss-nav a[href="/"]').click()
    page.get_by_role("link", name="Start field tour").click()
    page.locator(".level strong").first.wait_for()
    inspect(page, "tour", width)

    def action(name):
        page.locator(f'[data-act="{name}"]:visible').first.click()

    action("listen")
    page.locator(".playing").first.wait_for()
    action("listen")
    for step in range(2, 8):
        action("next")
        page.get_by_text(f"{step} / 7", exact=True).first.wait_for()
        if width >= 1280:
            assert page.evaluate("document.documentElement.scrollHeight - innerHeight") <= 2, f"Tour step {step} scrolls"
        if step == 2:
            page.locator("#play").click()
            page.wait_for_function("document.querySelector('#audio').currentTime > 0")
            action("labels")
            assert page.locator("#audio").evaluate("a => !a.paused")
            action("labels")
            page.locator("#play").click()
        if step == 4:
            action("crop")
            action("crop")
        if step == 5:
            action("shift")
            action("shift")
            action("hide")
            action("hide")
        if step == 6:
            assert "Rain sample" not in page.locator("#content").inner_text()
            action("reveal")
            action("alltrials")
            page.locator('dialog [data-id="grewar3"]').click()
            page.get_by_role("heading", name="Greenish Warbler").wait_for()
        if step == 7:
            with page.expect_download() as download:
                page.locator("#content a[download]").click()
            assert download.value.suggested_filename == "shola-survey.json"
            page.keyboard.press("ArrowLeft")
            page.get_by_text("6 / 7", exact=True).first.wait_for()
            page.keyboard.press("ArrowRight")
            page.get_by_text("7 / 7", exact=True).first.wait_for()
    action("next")
    page.locator("#guide").wait_for()
    inspect(page, "surveys", width)
    for route in ("listen", "wildlife", "discovery"):
        page.locator(f'.ss-nav a[href="/{route}"]').click()
        if route == "listen":
            page.locator("#play:not([disabled])").wait_for()
            inspect(page, route, width)
            page.locator("#play").click()
            page.wait_for_function("document.querySelector('#audio').currentTime > 0")
            page.locator("#play").click()
        elif route == "wildlife":
            page.locator("#clock-shift:not([disabled])").wait_for()
            inspect(page, route, width)
            page.locator("label:has(#clock-shift)").click()
            page.locator("label:has(#clock-shift)").click()
            page.locator("label:has(#hide-camera)").click()
            page.locator("label:has(#hide-camera)").click()
        else:
            page.locator("#discovery-content").wait_for()
            inspect(page, route, width)
            for name in ("all", "repeat", "single", "reference", "candidate"):
                button = page.locator(f'[data-filter="{name}"]')
                button.click()
                assert button.get_attribute("aria-pressed") == "true"
            page.locator('[data-decision="reference"]').click()
            page.wait_for_function("document.querySelector('#review-status').textContent.includes('Saved as reference')")
            page.locator("#undo-review").click()
            page.wait_for_function("document.querySelector('#review-status').textContent.includes('Review undone')")
            with page.expect_download() as download:
                page.locator(".report-link").click()
            assert download.value.suggested_filename.endswith(".md")
            inspect(page, route, width)
    page.goto(url + "surveys?import=1")
    page.locator("#uploader").wait_for()
    page.locator("#files").set_input_files({"name": "metadata.csv", "mimeType": "text/csv",
                                          "buffer": b"filename,site,timestamp,habitat\n"})
    assert page.locator("#send").is_enabled()
    page.locator('[data-act="close"]').click()
    inspect(page, "import", width)
    if width == 390:
        wav = io.BytesIO()
        with wave.open(wav, "wb") as stream:
            stream.setparams((1, 2, 32000, 0, "NONE", "not compressed"))
            stream.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 1200 * n / 32000)))
                                        for n in range(64000)))
        page.locator("#import").click()
        page.locator("#batch").fill("Browser QA audio survey")
        page.locator("#files").set_input_files([
            {"name": "qa-tone.wav", "mimeType": "audio/wav", "buffer": wav.getvalue()},
            {"name": "sites.csv", "mimeType": "text/csv",
             "buffer": b"filename,site,timestamp,habitat\nqa-tone.wav,Site-A,2025-06-01T06:30:00+05:30,forest\n"},
        ])
        page.locator("#send").click()
        page.locator("#modal").wait_for(state="hidden")
        page.wait_for_function("document.querySelector('#survey').selectedOptions[0]?.textContent.includes('Browser QA audio survey')")
        page.locator(".ss-survey-tools button:visible").click(timeout=180000)
        page.wait_for_url("**/discovery", timeout=180000)
        page.locator("#discovery-content").wait_for(timeout=180000)
        registry = page.request.get(url + "api/discovery").json()
        observation = next(r["id"] for r in registry["rows"].values() if r["name"] == "qa-tone.wav")
        cluster = next(c["id"] for c in registry["clusters"] if observation in c["members"])
        page.locator('[data-filter="all"]').click()
        page.locator(f'[data-cluster="{cluster}"]').click()
        assert "qa-tone.wav" in page.locator("#case-detail").inner_text()
    assert not errors, errors
    context.close()


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shola-unified-qa-") as temp:
        home = Path(temp)
        shutil.copytree(ROOT / "sprint/discovery/local/vectors", home / "discovery/vectors")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}/"
        env = dict(os.environ, SHOLA_DISCOVERY_HOME=str(home / "discovery"),
                   SHOLA_UNIFIED_HOME=str(home / "surveys"), PYTHONDONTWRITEBYTECODE="1")
        process = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "unified.server:create_app",
                                    "--factory", "--host", "127.0.0.1", "--port", str(port),
                                    "--no-access-log"], cwd=ROOT, env=env)
        try:
            for _ in range(180):
                if process.poll() is not None:
                    raise RuntimeError("Server exited")
                try:
                    with urllib.request.urlopen(url, timeout=2):
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise RuntimeError("Server did not start")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
                try:
                    for size in ((1280, 720), (1366, 768), (390, 844)):
                        check(browser, url, *size)
                        print(f"Unified {size}: passed", flush=True)
                finally:
                    browser.close()
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
