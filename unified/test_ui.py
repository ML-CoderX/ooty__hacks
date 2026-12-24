from html.parser import HTMLParser

from unified.ui import page


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


def test_every_page_has_shared_navigation_and_current_location():
    views = {"overview": "/", "surveys": "/surveys", "listen": "/listen", "wildlife": "/wildlife",
             "discovery": "/discovery", "ghost-population": "/ghost-population"}
    for view, path in views.items():
        html = page(view)
        links = Links(html).links
        assert set(views.values()) <= {a.get("href") for a in links}
        assert any(a.get("href") == path and a.get("aria-current") == "page" for a in links)
        assert "Shola Signal" in html

def test_native_workbenches_keep_original_controls_and_local_assets():
    surveys = page("surveys")
    for marker in ['id="survey"', 'id="nav"', 'id="modal"', 'id="guide"', 'src="/assets/desk.js"']:
        assert marker in surveys
    for view in ("listen", "wildlife", "discovery"):
        html = page(view)
        for marker in ['id="listening"', 'id="evidence"', 'id="discovery"', '/lab/preview.js', '/lab/discovery.js']:
            assert marker in html
        assert f'data-view="{view}"' in html


def test_overview_provides_tour_and_live_evidence_regions():
    html = page("overview")
    for marker in ['/surveys?tour=1', '/surveys?import=1', 'id="overview-metrics"', 'id="overview-listening"', 'id="overview-wildlife"', 'id="overview-discovery"', 'id="model-status"']:
        assert marker in html

def test_overview_identifies_fieldpack_examples():
    html = page("overview")
    assert "FieldPack examples" in html
    assert "/surveys?check=1" in html
