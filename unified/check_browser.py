"""Exercise second opinions against the isolated browser test server."""
from unified import browser_check as suite


def check(browser, url, width, height):
    if width == 1366:
        return
    page = browser.new_page(viewport={"width":width,"height":height})
    page.set_default_timeout(45000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.url) if r.status>=400 else None)
    page.goto(url+"surveys?check=1&survey=fieldpack-v4&event=bbfe86fc82ae43c1-0")
    panel = page.locator("#cross-check")
    panel.wait_for()
    run = panel.locator("#check-run")
    def inspect(kind):
        panel.locator(f'[data-kind="{kind}"]').click()
        if kind=="image" and "fieldpack" in page.locator("#survey").input_value():
            panel.locator("#check-search").fill("594846bb")
        run.click()
        panel.locator(".check-model").wait_for()
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth+1")
        assert panel.locator("#check-frame img").evaluate("el=>el.decode().then(()=>true)")
        body = panel.locator("#check-results").text_content()
        print(kind, body[:130],flush=True)
        assert "unavailable" not in body.lower(),body
        assert "Insects" in body
        if kind=="image":
            assert "MegaDetector" in body and "CLIP" in body
        else:
            assert "YAMNet" in body and "Sound types" in body and "Nearby windows" in body
            panel.locator("audio").evaluate("a=>a.play()")
            page.wait_for_function("document.querySelector('#check-frame audio').currentTime>0")
        panel.evaluate("el=>el.scrollTop=0")
        page.screenshot(path=suite.OUT/f"check-{kind}-{width}.jpg",quality=88)
        return body
    inspect("image")
    assert panel.locator(".check-box").count()>0
    inspect("audio")
    inspect("rain")
    panel.locator("#check-close").click()
    files = [suite.ROOT/"work/chital-test.jpg",suite.ROOT/"work/insect-dev/1-17585-A-7.wav"]
    if width==1280 and all(f.exists() for f in files):
        page.goto(url+"surveys?import=1")
        page.locator("#batch").fill("Cross-check upload QA")
        page.locator("#files").set_input_files(files)
        page.locator("#send").click()
        page.locator("#modal").wait_for(state="hidden")
        page.wait_for_function("document.querySelector('#survey').selectedOptions[0]?.textContent.includes('Cross-check upload QA')")
        page.locator(".check-trigger:visible").first.click()
        inspect("image")
        assert "Insect" in inspect("audio")
    assert not errors,errors
    page.close()


if __name__=="__main__":
    suite.check = check
    suite.main()
