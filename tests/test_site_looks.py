"""The looks a viewer chooses for the layers of a site's page (opacity of every layer; colour, line width, point size
and fill of the drawings and of each group of them), kept in the browser for that site where storage answers, driven
in a headless Chromium (skipped when none is found); and the words of the page in both languages."""
from __future__ import annotations

import json
import re
import shutil

import numpy as np
import pytest

from pyarchinit_photogrammetry.io import site

APP = site.VIEWER / "app"
UNITS = "data/units.geojson"
STONES = "data/drawings.geojson|Pietre"


def _words() -> dict[str, set[str]]:
    """The keys of ``WORDS`` in i18n.js, by language (the texts taken out first: a colon inside one is no key)."""
    source = (APP / "i18n.js").read_text(encoding="utf-8")
    block = source[source.index("export const WORDS"):source.index("};", source.index("export const WORDS"))]
    block = re.sub(r"'(?:[^'\\]|\\.)*'", "''", block)
    parts = re.split(r"^\s{2}(it|en): \{", block, flags=re.M)
    return {parts[i]: set(re.findall(r"(\w+)\s*:", parts[i + 1])) for i in range(1, len(parts), 2)}


def test_every_word_of_the_page_is_in_both_languages():
    words = _words()
    assert set(words) == {"it", "en"}
    assert words["it"] == words["en"], words["it"] ^ words["en"]
    used = set()
    for name in ("main.js", "records.js", "extras.js", "paradata.js"):
        used |= set(re.findall(r"\bword\('(\w+)'\)", (APP / name).read_text(encoding="utf-8")))
    assert used - words["it"] == set()
    looks = {"layerStyle", "opacity", "colour", "lineWidth", "pointSize", "fill", "fillOpacity", "reset"}
    assert looks <= used and looks <= words["it"]


# ------------------------------------------------------------------------------------------------ the page
@pytest.fixture(scope="module")
def looks_site(tmp_path_factory):
    """A site with a DEM, a unit and drawings in three groups (20 stones with labels, a line, a point), copied into
    two folders ``a`` and ``b`` of one served folder: the same site at two addresses of one origin."""
    from shapely.geometry import box
    from test_site_rasters import H, W, X0, Y0, _write

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.core import free_drawings

    base = tmp_path_factory.mktemp("looks")
    doc = ppg.Document()
    ch = doc.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    doc.save(base / "progetto" / "scavo.ppg")
    ch._set_product("dem", _write(ch.own_product_path("dem"), np.full((H, W), 100.25), nodata=-9999.0))
    ch.meta.setdefault("drawings", {})["units"] = [
        UnitPolygon(box(X0 + 1, Y0 - 3.5, X0 + 2.5, Y0 - 2.5), us="12", area="1").to_dict()]
    for i in range(20):
        x, y = X0 + 0.5 + 0.25 * i, Y0 - 2.2
        free_drawings.add(ch, "polygon", [[x, y, 100.3], [x + 0.15, y, 100.3], [x + 0.15, y + 0.15, 100.3],
                                          [x, y + 0.15, 100.3]], layer="Pietre", name=f"P{i}")
    free_drawings.add(ch, "line", [[X0 + 0.5, Y0 - 0.5, 100.3], [X0 + 5.5, Y0 - 0.6, 100.3]], layer="Curve",
                      name="c1")
    free_drawings.add(ch, "point", [[X0 + 3, Y0 - 3.8, 100.3]], layer="Punti", name="q1")
    doc.save()
    built = doc.export_site(base / "serve" / "a", products=["dem", "units", "drawings"], language=["it", "en"])
    shutil.copytree(built.parent, base / "serve" / "b")
    return base / "serve"


def _page(tmp_path, served, port, path="a/", block_storage=False):
    from test_site import Browser, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    browser = Browser(executable, tmp_path / "profilo", size=(1200, 760))
    if block_storage:  # a private window, storage blocked: every use of it throws
        browser.call("Page.addScriptToEvaluateOnNewDocument", {"source": (
            "Object.defineProperty(window, 'localStorage',"
            " {get() { throw new DOMException('no', 'SecurityError'); }});")})
    _open(browser, f"http://127.0.0.1:{port}/{path}")
    return browser


def _open(browser, url=None):
    if url:
        browser.call("Page.navigate", {"url": url})
    else:
        browser.call("Page.reload")
    browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
    assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors


def _gear(browser, key):
    return browser.js(f"(() => {{ const b = document.querySelector('#layers button.tune[data-look=\"{key}\"]');"
                      f" b.click(); return b.getAttribute('aria-expanded'); }})()")


def _set(browser, key, name, value, commit=True):
    """``value`` given to the control ``name`` of the open panel of ``key`` (``commit``: let go, as at the end of a
    drag), then a frame of the page."""
    browser.js(f"""(() => {{
      const input = document.querySelector('.tune-panel[data-look="{key}"] [data-look="{name}"]');
      if (input.type === 'checkbox') input.checked = {json.dumps(value)};
      else {{ input.value = {json.dumps(str(value))}; input.dispatchEvent(new Event('input', {{bubbles: true}})); }}
      if ({json.dumps(commit)} || input.type === 'checkbox') {{
        input.dispatchEvent(new Event('change', {{bubbles: true}}));
      }}
    }})()""")
    _frame(browser)


def _frame(browser):
    browser.js("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))")


def _style(browser, group):
    """[stroke colour, stroke width, fill colour, text fill colour, circle radius] of the first drawing of ``group``,
    None when it is not drawn."""
    return browser.js(f"""(() => {{
      const e = ppgSite.state.entries.find((x) => x.def.id === 'drawings');
      const f = e.layer.getSource().getFeatures().find((x) => x.get('layer') === '{group}');
      const styles = e.layer.getStyleFunction()(f, 0.001);
      if (!styles) return null;
      const [s, label] = [].concat(styles); // the look, then the label when the drawing has one
      const words = label ? label.getText() : s.getText();
      return [s.getStroke().getColor(), s.getStroke().getWidth(), s.getFill().getColor(),
        words ? words.getFill().getColor() : null, s.getImage().getRadius()];
    }})()""")


def _stored(browser):
    return browser.js("Object.entries(localStorage).filter(([k]) => k.startsWith('ppg-site-looks'))"
                      ".map(([, v]) => JSON.parse(v))")


def _opacity(browser, layer_id):
    return browser.js(f"ppgSite.state.entries.find((x) => x.def.id === '{layer_id}').layer.getOpacity()")


def test_the_looks_of_a_layer_change_its_drawing_and_come_back_after_a_reload(looks_site, tmp_path):
    from test_site import _serving

    with _serving(looks_site) as port:
        browser = _page(tmp_path, looks_site, port)
        try:
            plain = _style(browser, "Pietre")
            assert plain[1] == 2 and plain[0].lower() != "#0050ff"
            assert _gear(browser, UNITS) == "true"
            # the panel named by the button, under the row; the switch of the layer not named by the button
            panel = browser.js("document.querySelector('#layers button.tune[data-look=\"data/units.geojson\"]')"
                               ".getAttribute('aria-controls')")
            assert browser.js(f"document.getElementById('{panel}').dataset.look") == UNITS
            assert browser.js("document.querySelector('#layers label.layer[data-layer=units]')"
                              ".querySelector('button') === null")
            assert browser.js("(() => { const r = document.querySelector('#layers button.tune')"
                              ".getBoundingClientRect(); return Math.min(r.width, r.height); })()") >= 24
            _set(browser, UNITS, "opacity", 40)
            assert _opacity(browser, "units") == pytest.approx(0.4)
            assert _gear(browser, STONES) == "true"
            assert browser.js("document.querySelectorAll('.tune-panel').length") == 1  # one panel at a time
            _set(browser, STONES, "colour", "#0050ff")
            _set(browser, STONES, "width", 5)
            styled = _style(browser, "Pietre")
            assert styled[0] == "#0050ff" and styled[1] == 5
            assert _style(browser, "Curve")[1] == 2  # another group as it was
            assert _stored(browser) == [{UNITS: {"opacity": 0.4}, STONES: {"colour": "#0050ff", "width": 5}}]
            _open(browser)
            assert _opacity(browser, "units") == pytest.approx(0.4)
            assert _style(browser, "Pietre")[:2] == ["#0050ff", 5]
            assert sorted(browser.js("[...document.querySelectorAll('#layers button.tune.changed')]"
                                     ".map((b) => b.dataset.look)")) == sorted([UNITS, STONES])
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_a_drag_restyles_once_a_frame_and_keeps_the_texts(looks_site, tmp_path):
    """Stones each with its label (20 here, thousands on a real plan): the moves of a slider styled again at most
    once a frame; one look style for each look, shared by the drawings that have it, and the styles of the labels
    kept when the colour or the width change; the storage written when the slider is let go, or when the list of the
    layers is made again with a drag not let go."""
    from test_site import _serving

    with _serving(looks_site) as port:
        browser = _page(tmp_path, looks_site, port)
        try:
            _gear(browser, STONES)
            version = "(ppgSite.state.lookVersion.get('data/drawings.geojson') || 0)"
            before = browser.js(version)
            browser.js("""(() => {
              const e = ppgSite.state.entries.find((x) => x.def.id === 'drawings');
              const styles = () => e.layer.getSource().getFeatures()
                .map((f) => [].concat(e.layer.getStyleFunction()(f, 0.001)));
              window.LOOKS = () => new Set(styles().map((s) => s[0])).size; // the look styles in use
              window.LABELS = () => styles().map((s) => s[1]);
              window.L0 = LABELS();
            })()""")
            assert browser.js("LOOKS()") == 1  # three groups in the one look of the site: not a style a drawing
            browser.js("""(() => {
              const input = document.querySelector('.tune-panel [data-look="width"]');
              for (let w = 1; w <= 8; w++) { input.value = String(w); input.dispatchEvent(new Event('input')); }
            })()""")
            _frame(browser)
            assert browser.js(version) == before + 1
            assert _style(browser, "Pietre")[1] == 8
            assert _stored(browser) == []  # not let go yet
            assert browser.js("LABELS().every((s, i) => s === L0[i])")  # the labels kept
            assert browser.js("LOOKS()") == 2  # the stones in their own look, the others as they were
            _set(browser, STONES, "width", 3)
            assert _stored(browser) == [{STONES: {"width": 3}}]
            # a drag not let go when the list is made again (here the other language): kept all the same
            browser.js("""(() => {
              const input = document.querySelector('.tune-panel [data-look="width"]');
              input.value = '5'; input.dispatchEvent(new Event('input'));
              document.getElementById('language').click();
            })()""")
            assert _stored(browser) == [{STONES: {"width": 5}}]
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_a_group_at_zero_is_neither_drawn_nor_picked(looks_site, tmp_path):
    from test_site import _serving

    with _serving(looks_site) as port:
        browser = _page(tmp_path, looks_site, port)
        try:
            # a stone in the middle of the view, clicked: its attributes
            where = browser.js("""(() => {
              const e = ppgSite.state.entries.find((x) => x.def.id === 'drawings');
              const f = e.layer.getSource().getFeatures().find((x) => x.get('name') === 'P10');
              const ext = f.getGeometry().getExtent();
              ppgSite.map.getView().fit(ext, {padding: [200, 200, 200, 200]});
              ppgSite.map.renderSync();
              const p = ppgSite.map.getPixelFromCoordinate([(ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2]);
              const r = document.getElementById('map').getBoundingClientRect();
              return [r.left + p[0], r.top + p[1]];
            })()""")

            def picked():
                browser.js("ppgSite.state.last = null")
                browser.click(*where)
                browser.wait("ppgSite.state.last !== null", 10)
                return browser.js("ppgSite.state.last.features.map((f) => f.properties.layer || '')")

            assert "Pietre" in picked()
            _gear(browser, STONES)
            _set(browser, STONES, "opacity", 50)
            half = _style(browser, "Pietre")
            assert half[3] == "rgba(17, 17, 17, 0.5)"  # the label faded with its group
            _set(browser, STONES, "opacity", 0)
            assert _style(browser, "Pietre") is None
            assert "Pietre" not in picked()
            assert _style(browser, "Curve") is not None
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_language_and_reset(looks_site, tmp_path):
    from test_site import _serving

    with _serving(looks_site) as port:
        browser = _page(tmp_path, looks_site, port)
        try:
            browser.js("localStorage.setItem('ppg-site-language', 'it')")
            _open(browser)
            _gear(browser, STONES)
            _set(browser, STONES, "width", 6)
            _set(browser, STONES, "fill", False)
            assert _style(browser, "Pietre")[1:3] == [6, "rgba(255, 176, 0, 0)"]
            words = "[...document.querySelectorAll('.tune-panel label, .tune-panel button')].map((x) => x.textContent)"
            assert "Opacità" in browser.js(words) and "Ripristina" in browser.js(words)
            browser.js("document.getElementById('language').click()")
            assert "Opacity" in browser.js(words) and "Reset" in browser.js(words)  # the panel still open
            browser.js("document.querySelector('.tune-panel [data-look=\"reset\"]').focus()")
            browser.js("document.querySelector('.tune-panel [data-look=\"reset\"]').click()")
            _frame(browser)
            assert _style(browser, "Pietre")[1:3] == [2, "rgba(255, 176, 0, 0.2)"]
            assert browser.js("document.activeElement.dataset.look") == "reset"  # the focus kept in the panel
            assert browser.js("document.querySelector('.tune-panel [data-look=\"width\"]').value") == "2"
            assert _stored(browser) == []
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_storage_bad_blocked_or_shared_by_two_sites(looks_site, tmp_path):
    """What the storage holds is checked (bad JSON ignored, values within their ranges); a page whose storage
    throws works the same; two sites of the same title on one origin keep their looks apart."""
    from test_site import _serving

    with _serving(looks_site) as port:
        browser = _page(tmp_path, looks_site, port)
        try:
            key = browser.js("ppgSite.state.looksKey")
            browser.js(f"localStorage.setItem('{key}', '{{not json')")
            _open(browser)
            assert browser.js("ppgSite.state.looks.size") == 0 and not browser.errors, browser.errors
            bad = {UNITS: {"opacity": "x", "colour": "red", "width": 99, "fill": "no"}, "x": 3}
            browser.js(f"localStorage.setItem('{key}', {json.dumps(json.dumps(bad))})")
            _open(browser)
            assert browser.js(f"ppgSite.state.looks.get('{UNITS}')") == {"width": 8}
            assert _opacity(browser, "units") == 1
            # the same site at another address of the origin: its own looks
            _open(browser, f"http://127.0.0.1:{port}/b/")
            assert browser.js("ppgSite.state.looksKey") != key and browser.js("ppgSite.state.looks.size") == 0
            assert not browser.errors, browser.errors
        finally:
            browser.close()
        browser = _page(tmp_path / "chiuso", looks_site, port, block_storage=True)
        try:
            _gear(browser, UNITS)
            _set(browser, UNITS, "opacity", 30)
            assert _opacity(browser, "units") == pytest.approx(0.3)
            assert not browser.errors, browser.errors
        finally:
            browser.close()
