"""Exercise Discovery in Chrome using an isolated local survey store."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import json

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sprint" / "captures"


def get_data(url):
    with urllib.request.urlopen(url + "api/discovery", timeout=30) as response:
        return json.load(response)


def ready(url):
    for _ in range(180):
        try:
            data = get_data(url)
            if data["state"] == "ready":
                return data
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("Discovery did not become ready")


def check(browser, url, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(30000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: errors.append(f"{response.status} {response.url}")
            if response.status >= 400 else None)
    page.goto(url)
    page.locator("#discovery-tab").click()
    page.locator("#discovery-content").wait_for(state="visible")
    assert page.locator("#cluster-list button").count() > 0
    page.evaluate("Promise.all([...document.querySelectorAll('#discovery img')].map(i => i.decode()))")
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
    page.screenshot(path=OUT / f"discovery-{width}.jpg", quality=91, full_page=True)
    for name in ("all", "repeat", "single", "reference", "candidate"):
        button = page.locator(f'[data-filter="{name}"]')
        button.click()
        assert button.get_attribute("aria-pressed") == "true"
    # Select a real audio observation through its visible registry entry.
    data = get_data(url)
    audio_cluster = next(c for c in data["clusters"] if c["state"] == "candidate"
                         and data["rows"][c["representative"]]["kind"] == "audio")
    page.locator(f'[data-cluster="{audio_cluster["id"]}"]').click()
    audio = page.locator("#case-detail audio")
    audio.evaluate("a => a.play()")
    page.wait_for_function("document.querySelector('#case-detail audio').currentTime > 0.1")
    audio.evaluate("a => a.pause()")
    before = get_data(url)
    page.locator('[data-decision="reference"]').click()
    page.wait_for_function("document.querySelector('#review-status').textContent.includes('Saved as reference')")
    after = get_data(url)
    assert after["summary"]["known"] >= before["summary"]["known"]
    assert len(after["reviews"]) == len(before["reviews"]) + 1
    with page.expect_download() as download:
        page.locator(".report-link").click()
    assert download.value.suggested_filename.endswith(".md")
    assert "Discovery survey report" in Path(download.value.path()).read_text(encoding="utf-8")
    page.locator("#undo-review").click()
    page.wait_for_function("document.querySelector('#review-status').textContent.includes('Review undone')")
    restored = get_data(url)
    assert restored["summary"] == before["summary"]
    assert restored["reviews"] == before["reviews"]
    assert not errors, errors
    context.close()


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shola-discovery-qa-") as temp:
        shutil.copytree(ROOT / "sprint/discovery/local/vectors", Path(temp) / "vectors")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}/"
        env = dict(os.environ, SHOLA_DISCOVERY_HOME=temp, PYTHONDONTWRITEBYTECODE="1")
        process = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "sprint.preview:app",
                                    "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
                                   cwd=ROOT, env=env)
        try:
            ready(url)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
                try:
                    for size in ((1280, 720), (1366, 768), (390, 844)):
                        check(browser, url, *size)
                        print(f"Discovery {size}: passed", flush=True)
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
