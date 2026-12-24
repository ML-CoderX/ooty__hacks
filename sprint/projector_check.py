"""Browser smoke test for the actual isolated preview, against local audio and camera traps."""
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "captures"
OUT.mkdir(exist_ok=True)
URL = "http://127.0.0.1:8877/"


def check(browser, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: errors.append(str(response.status) + " " + response.url)
            if response.status >= 400 and "favicon" not in response.url else None)
    page.on("request", lambda request: errors.append(request.url)
            if not request.url.startswith((URL, "data:", "blob:")) else None)

    def capture(view):
        page.evaluate("Promise.all([...document.images].filter(i => i.src && i.offsetWidth).map(i=>i.decode()))")
        page.screenshot(path=OUT / f"{view}-{width}.jpg", quality=91, full_page=True)
        dx, dy = page.evaluate("[document.documentElement.scrollWidth - innerWidth,document.documentElement.scrollHeight - innerHeight]")
        print(width, view, "overflow", dx, dy, flush=True)
        if dx > 1 or (width >= 1280 and dy > 1):
            errors.append((view, dx, dy))

    page.goto(URL)
    page.wait_for_selector('[data-clip="0184"]')
    assert not page.locator("#answer").is_visible()
    capture("listening")
    page.locator("#play").click()
    page.wait_for_function("document.querySelector('#audio').currentTime > 0.1")
    page.locator('[data-clip="0185"]').click()
    page.wait_for_function("document.querySelector('#audio').currentSrc.includes('0185')")
    page.locator("#reveal").click()
    page.wait_for_selector("#answer")
    assert "16.7" in page.locator("#answer").inner_text()
    capture("reveal")
    page.locator("#reset").click()
    assert not page.locator("#answer").is_visible()
    page.locator("#evidence-tab").click()
    page.wait_for_selector("#case img")
    page.wait_for_function("!document.getElementById('clock-shift').disabled")
    assert page.locator("#audio").evaluate("e=>e.paused")
    capture("evidence")
    for selector in ("clock-shift", "hide-camera"):
        before = page.locator("#drill-status").inner_text()
        page.locator(f"label:has(#{selector})").click()
        page.wait_for_function("v=>document.getElementById('drill-status').innerText !== v", arg=before)
        print(selector, page.locator("#drill-status").inner_text(), flush=True)
    page.close()
    return errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        failures = []
        for size in [(1280, 720), (1366, 768), (1920, 1080), (390, 844)]:
            failures.extend(check(browser, *size))
        browser.close()
        assert not failures, failures
