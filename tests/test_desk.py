from fastapi.testclient import TestClient
from app import create_app

def test_auditable_demo_controls(tmp_path):
    with TestClient(create_app(tmp_path,demo=False)) as c:
        js=c.get('/assets/desk.js').text
        assert 'r.start===39' not in js
        assert 'annotationBoxes(' in js and 'pairs(' in js
        for control in ('Start tour','Patterns','Overlap','Left half','Hide camera','Annotation agreement','Feature table','Hide labels'):
            assert control in js
        assert 'javascript' in c.get('/assets/signals.mjs').headers['content-type']
        assert 'tour' in c.get('/').text
