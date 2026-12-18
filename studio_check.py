"""Run against a running studio.py with Playwright and Chromium installed."""
import shutil
from playwright.sync_api import sync_playwright
from studio import analyze

sample = analyze([('pkg/a.py', b'from . import b'), ('pkg/b.py', b'import pkg.a'),
                  ('broken.py', b'def :')])
assert sample['skipped'] == ['broken.py']
assert [e['relationship_nature'] for e in sample['edges']] == ['inferred', 'deterministic']
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto('http://127.0.0.1:8765/')
    page.wait_for_selector('#scene circle', timeout=10000)
    print(page.inner_text('#status'))
    page.fill('#q', 'src.api.main')
    page.locator('aside button').first.click(timeout=3000)
    assert 'src/api/main.py' in page.inner_text('#info')
    page.select_option('#mode', 'out')
    assert page.locator('#info button').count()
    page.locator('#info button').first.click()
    page.select_option('#mode', 'impact')
    page.check('#strict')
    assert 'POTENTIALLY AFFECTED' in page.inner_text('#info')
    page.fill("#question", "What does src.api.main import?")
    page.click("#ask button")
    assert "main.py:" in page.inner_text("#answer")
    page.click('#go')
    page.wait_for_function("document.querySelector('#compare').textContent.startsWith('Since')", timeout=10000)
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.body.scrollWidth<=390')
    page.route("**/studio.html", lambda route: route.fulfill(path="public/studio.html", content_type="text/html"))
    page.route("**/api/v1/snapshots/demo/graph", lambda route: route.fulfill(json={
        "snapshot_id": "demo",
        "nodes": [dict(id=k, name=k, type="Function", file_path="demo.py") for k in ("save", "validate")],
        "edges": [dict(source_id="save", target_id="validate", type="CALLS", start_line=8,
                       source_file="demo.py", relationship_nature="deterministic")]}))
    page.goto("http://127.0.0.1:8765/studio.html")
    page.fill("#sid", "demo")
    page.click("#load")
    page.wait_for_selector("#info button", timeout=3000)
    assert "demo.py:8" in page.inner_text("#info")
    assert not errors, errors
    browser.close()
    print('Studio checks passed')
