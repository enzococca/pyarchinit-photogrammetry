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
