"""Run with uv run --with playwright python tests/projector.py."""
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('work/projector')
OUT.mkdir(exist_ok=True,parents=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="chrome", headless=True)
    errors=[]
    for w,h in [(1280,720),(1366,768),(1920,1080),(390,844)]:
        page=browser.new_page(viewport=dict(width=w,height=h),device_scale_factor=0.58 if w>=1200 else 0.8)
        page.set_default_timeout(6000)
        page.on('pageerror',lambda e: errors.append(str(e)))
        def click(act):
            page.locator(f'[data-act="{act}"]:visible').first.click()
        def capture(label):
            page.evaluate("Promise.all([...document.images].filter(i=>!i.loading||i.loading!=='lazy').map(i=>i.decode()))")
            overflow=page.evaluate('document.documentElement.scrollWidth - innerWidth')
            extra=page.evaluate('document.documentElement.scrollHeight - innerHeight')
            if overflow>1: errors.append((w,label,'width',overflow))
            if w>=1200 and label.isdigit() and extra>2:errors.append((w,label,'scroll',extra))
            if w==1280 or w==390:
                page.screenshot(path=OUT/f'{w}-{label}.jpg',quality=87)
        page.goto('http://127.0.0.1:8765/')
        page.locator('#guide').wait_for()
        capture('desk')
        def plain():
            copy=page.locator('body').inner_text()
            for term in ('DINOv2','BirdNET+','SpeciesNet','????','cosine','dataset drop','LOCAL WORKSPACE','Bonus field','site-days','pretrained','No species checklist supplied','1-17367-A-10.wav'):
                if term in copy:
                    errors.append((w,'technical text',term))
        plain()
        click('start')
        page.locator('.level strong').first.wait_for()
        capture('1')
        click('listen')
        page.locator('.playing').first.wait_for()
        click('listen')
        for i in range(2,8):
            click('next')
            page.locator('#tour .chapter b').get_by_text(f'{i} / 7').wait_for()
            if i==2:
                page.locator('#play').click()
                page.wait_for_function("document.querySelector('#audio').currentTime>0")
                click('labels')
                assert page.locator('#audio').evaluate("a=>!a.paused"),'Label switch interrupted playback'
                click('labels')
                page.locator('#play').click()
            if i==4:
                capture('full')
                click('crop')
                capture('crop')
                click('crop')
            if i==5:
                click('shift')
                capture('shift')
                click('shift')
                click('hide')
                click('hide')
            if i==6:
                if 'Rain sample' in page.locator('#content').inner_text():
                    errors.append((w,'blind','Source labels visible before reveal'))
                capture('blind')
                click('reveal')
            capture(str(i))
            plain()
            if i==6:
                click('alltrials')
                page.locator('dialog [data-id="grewar3"]').click()
                page.get_by_role('heading',name='Greenish Warbler').wait_for()
            if i==7:
                with page.expect_download() as download:
                    page.locator('#content a[download]').click()
                assert download.value.suggested_filename=='shola-survey.json'
                page.keyboard.press('ArrowLeft')
                page.get_by_text('6 / 7',exact=True).wait_for()
                page.keyboard.press('ArrowRight')
                page.get_by_text('7 / 7',exact=True).wait_for()
        click('next')
        page.locator('#guide').wait_for()
        click('compare')
        page.locator('dialog .level strong').first.wait_for()
        capture('compare')
        click('close')
        for tab in ['camera','patterns','stats','test','desk']:
            page.locator(f'nav [data-id="{tab}"]').click()
            capture('tab-'+tab)
            plain()
        page.locator('#import').click()
        capture('import')
        plain()
        page.close()
        print(w,'tour complete',flush=True)
    browser.close()
    assert not errors, errors[:10]
