"""The page of a site shows the plan and its list of layers before the drawings arrive: a host that is slow to give
a GeoJSON (the rate-limited r2.dev address took 8 to 37 s for 5.7 MB) leaves the page usable meanwhile, and the
drawings appear when they come; a drawing that cannot be read is said in the notice and stops nothing. Driven in a
headless Chromium (skipped when none is found)."""
from __future__ import annotations

import contextlib
import threading
import time

import pytest

from test_site_looks import STONES, _gear, _set, _style, looks_site  # noqa: F401 - the fixture of the site

DELAY = 4.0


@contextlib.contextmanager
def _slow_server(folder, delay=DELAY, missing=()):
    """A server of ``folder`` that answers a GeoJSON after ``delay`` seconds, and 404 for the names in
    ``missing``."""
    from functools import partial

    from pyarchinit_photogrammetry.io import site as site_mod

    class Slow(site_mod._Handler):
        quiet = True
        ranges = True

        def do_GET(self):  # noqa: N802 - the name of the http.server method
            name = self.path.split("?")[0].rsplit("/", 1)[-1]
            if name in missing:
                self.send_error(404)
                return
            if name.endswith(".geojson"):
                time.sleep(delay)
            super().do_GET()

    httpd = site_mod._Server(("127.0.0.1", 0), partial(Slow, directory=str(folder)))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)


def _browser(tmp_path):
    from test_site import Browser, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    return Browser(executable, tmp_path / "profilo", size=(1200, 760))


SHOWN = ("document.querySelectorAll('#layers .layer-line').length > 0 && !!window.ppgSite"
         " && document.querySelector('#map canvas') !== null")


def _drawings(browser):
    return browser.js("ppgSite.state.entries.find((e) => e.def.id === 'drawings').layer.getSource()"
                      ".getFeatures().length")


def test_the_plan_and_its_list_come_before_the_drawings(looks_site, tmp_path):  # noqa: F811 - the fixture
    browser = _browser(tmp_path)
    try:
        with _slow_server(looks_site) as port:
            start = time.monotonic()
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/a/"})
            browser.wait(SHOWN, 30)
            shown = time.monotonic() - start
            assert shown < DELAY - 1, f"the page waited for the drawings ({shown:.1f} s)"
            assert _drawings(browser) == 0
            rows = browser.js("[...document.querySelectorAll('#layers label.layer')].map((r) => r.dataset.layer)")
            assert "drawings" in rows and "units" in rows
            loading = "[...document.querySelectorAll('#layers .loading')].length"
            assert browser.js(loading) >= 2  # the units and the drawings, on their way
            # a look chosen while the drawings are on their way applies when they come
            _gear(browser, STONES)
            _set(browser, STONES, "width", 5)
            browser.wait("document.documentElement.dataset.state === 'ready'", 30)
            ready = time.monotonic() - start
            assert ready >= DELAY
            assert _drawings(browser) == 22 and browser.js(loading) == 0
            assert _style(browser, "Pietre")[1] == 5
            # a click on a unit gives its attributes, as before
            browser.js("""(() => {
              const e = ppgSite.state.entries.find((x) => x.def.id === 'units');
              const ext = e.layer.getSource().getExtent();
              ppgSite.map.getView().fit(ext, {padding: [150, 150, 150, 150]});
              ppgSite.map.renderSync();
            })()""")
            where = browser.js("""(() => {
              const e = ppgSite.state.entries.find((x) => x.def.id === 'units');
              const ext = e.layer.getSource().getExtent();
              const p = ppgSite.map.getPixelFromCoordinate([(ext[0] + ext[2]) / 2, ext[1] + (ext[3] - ext[1]) * 0.2]);
              const r = document.getElementById('map').getBoundingClientRect();
              return [r.left + p[0], r.top + p[1]];
            })()""")
            browser.js("ppgSite.state.last = null")
            browser.click(*where)
            browser.wait("ppgSite.state.last !== null", 10)
            assert "12" in browser.js("JSON.stringify(ppgSite.state.last.features.map((f) => f.properties))")
            assert not browser.errors, browser.errors
            print(f"page usable after {shown:.2f} s, drawings after {ready:.2f} s (GeoJSON delayed {DELAY} s)")
    finally:
        browser.close()


def test_what_is_done_before_the_drawings_arrive_holds_after(looks_site, tmp_path):  # noqa: F811 - the fixture
    """A unit selected (a record) before the units arrive is drawn over them and in view when they come; the panel of
    the looks of a group opened before its drawings arrive gives then the controls of their kinds; the page is
    ready when the drawings are read though another tab is shown meanwhile."""
    import json
    import shutil

    site = tmp_path / "sito"
    shutil.copytree(looks_site / "a", site / "a")
    units = site / "a" / "data" / "units.geojson"
    data = json.loads(units.read_text(encoding="utf-8"))
    for feature in data["features"]:
        feature["properties"]["record"] = "r12"
    units.write_text(json.dumps(data), encoding="utf-8")
    browser = _browser(tmp_path)
    try:
        with _slow_server(site) as port:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/a/"})
            browser.wait(SHOWN, 30)
            browser.js("ppgSite.selectRecord(ppgSite.site.chunks[0], 'r12')")
            _gear(browser, STONES)
            controls = "[...document.querySelectorAll('.tune-panel [data-look]')].map((x) => x.dataset.look)"
            assert "radius" in browser.js(controls)  # no drawing read yet: every control
            browser.wait("document.documentElement.dataset.state === 'ready'", 30)
            assert browser.js("ppgSite.state.highlight.getSource().getFeatures().length") == 1
            assert browser.js(controls) == ["opacity", "colour", "width", "fill", "fillOpacity", "reset"]
            # another tab shown while the drawings come: the page is ready all the same
            browser.call("Page.reload")
            browser.wait(SHOWN, 30)
            browser.js("ppgSite.setTab('sections')")
            browser.wait("document.documentElement.dataset.state === 'ready'", DELAY + 10)
            assert not browser.errors, browser.errors
    finally:
        browser.close()


@pytest.mark.parametrize("base,expected", [
    ("https://pub-1.r2.dev", "https://pub-1.r2.dev/data/x.jpg"),
    ("https://dati.example.org:8443/rilievo/", "https://dati.example.org:8443/rilievo/data/x.jpg"),
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000/data/x.jpg"),  # a publication staged on this computer
    ("http://dati.example.org", "data/x.jpg"), ("https://user@dati.example.org", "data/x.jpg"),
    ("https://dati.example.org/a'b", "data/x.jpg"), ("https://dati.example.org/a?b", "data/x.jpg"),
    ("javascript:alert(1)", "data/x.jpg"), (None, "data/x.jpg"),
])
def test_the_address_of_the_data_follows_the_rule_of_the_publisher(looks_site, tmp_path, base, expected):  # noqa: F811
    """The page takes a ``data_base`` by the rule the publisher writes it with (``site_publish.DATA_URL``), and the
    loopback address of a publication staged for a check; anything else leaves the pictures beside the page."""
    import json

    from pyarchinit_photogrammetry.io import site_publish as sp
    from test_site import _serving

    if base and base.startswith("https://"):
        assert bool(sp.DATA_URL.match(base.rstrip("/"))) is (expected != "data/x.jpg")
    browser = _browser(tmp_path)
    try:
        with _serving(looks_site) as port:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/a/"})
            browser.wait("document.documentElement.dataset.state === 'ready'", 30)
            got = browser.js(f"(ppgSite.state.site.data_base = {json.dumps(base)}, ppgSite.dataUrl('data/x.jpg'))")
            assert got == expected
    finally:
        browser.close()


def test_drawings_that_cannot_be_read_stop_nothing(looks_site, tmp_path):  # noqa: F811 - the fixture
    browser = _browser(tmp_path)
    try:
        with _slow_server(looks_site, delay=0.0, missing=("drawings.geojson",)) as port:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/a/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 30)
            assert browser.js("document.documentElement.dataset.state") == "ready"
            notice = browser.js("document.getElementById('notice').hidden ? '' : "
                                "document.getElementById('notice').textContent")
            assert "Disegni" in notice or "Drawings" in notice, notice
            assert browser.js("ppgSite.state.entries.find((e) => e.def.id === 'units').layer.getSource()"
                              ".getFeatures().length") == 1
            assert browser.js("[...document.querySelectorAll('#layers .loading')].length") == 0
            # the error of the browser for the missing file is the only one
            assert all("404" in e or "drawings.geojson" in e for e in browser.errors), browser.errors
    finally:
        browser.close()


def test_the_pictures_of_a_table_come_from_the_bucket(tmp_path, monkeypatch):
    """Published with the data in R2: the table of a plugin stays on Pages (text read whole), its pictures go to the
    bucket with the other binary data; the page shows them from the address of the data (``data_base``), not from
    its own. The publication runs on the fake wrangler; the page is then served as Pages would (the staged folder)
    beside a server of what went to the bucket."""
    import shutil

    import numpy as np
    from PIL import Image
    from shapely.geometry import box
    from test_site import _serving
    from test_site_rasters import H, W, X0, Y0, _write

    import pyarchinit_photogrammetry as ppg
    import wrangler_fake as fake
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.io import site_plugins
    from pyarchinit_photogrammetry.io import site_publish as sp

    picture = tmp_path / "anfora.png"
    Image.new("RGB", (40, 30), (200, 80, 40)).save(picture)
    doc = ppg.Document()
    ch = doc.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    doc.save(tmp_path / "progetto" / "scavo.ppg")
    ch._set_product("dem", _write(ch.own_product_path("dem"), np.full((H, W), 100.25), nodata=-9999.0))
    ch.meta.setdefault("drawings", {})["units"] = [
        UnitPolygon(box(X0 + 1, Y0 - 3.5, X0 + 2.5, Y0 - 2.5), us="12", area="1").to_dict()]
    doc.save()
    entry = site_plugins.register(lambda chunk: [{"kind": "table", "id": "catalogo", "title": "Catalogo",
                                                  "rows": [{"n": 1, "image": str(picture)}]}], owner="prova")
    try:
        built = doc.export_site(tmp_path / "sito", products=["units"], language=["it"])
    finally:
        site_plugins.unregister(entry)
    site = built.parent

    home = tmp_path / "fake"
    home.mkdir()
    fake.environment(monkeypatch, home)
    p = sp.plan(site, "scavo", bucket="scavo-dati", data="r2")
    sp.publish(p, public=True)
    cloud = fake.cloud(home)
    objects = set(cloud["buckets"]["scavo-dati"]["objects"])
    deployed = set(cloud["projects"]["scavo"]["deployments"][-1]["files"])
    pictures = [k for k in objects if k.endswith(".jpg")]
    assert pictures and "data/plugins/prova/catalogo.json" in deployed and not set(pictures) & deployed

    bucket = tmp_path / "bucket"
    for e in p.r2_files:
        (bucket / e.path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(site / e.path, bucket / e.path)
    browser = _browser(tmp_path)
    try:
        with _serving(bucket) as r2:
            staged = sp.stage(p, f"http://127.0.0.1:{r2}", where=tmp_path)
            with _serving(staged) as port:
                browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
                browser.wait("document.documentElement.dataset.state === 'ready'", 30)
                browser.js("document.querySelector(\"button[data-tab='x:prova:catalogo']\").click()")
                browser.wait("document.documentElement.dataset.extra === 'prova:catalogo'", 20)
                browser.wait("[...document.querySelectorAll('#extra img')].every((i) => i.complete)", 20)
                shown = browser.js("[...document.querySelectorAll('#extra img')]"
                                   ".map((i) => [i.src, i.naturalWidth])")
                assert len(shown) == 1 and shown[0][0].startswith(f"http://127.0.0.1:{r2}/data/"), shown
                assert shown[0][1] > 0, shown
                assert not browser.errors, browser.errors
    finally:
        browser.close()
