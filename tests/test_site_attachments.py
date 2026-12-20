"""The attachments of the records in the page of a site: the button that brings to them, the tiles, the viewer of the
pictures and videos, the graph of the paradata opened wide, what is at a point of the plan. Synthetic data only."""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from PIL import Image
from test_site import Browser, _serving, find_browser
from test_site_paradata import _built, _site_document, _site_rows, _source, _write_json

LONG = "Una didascalia lunga, che in una riga di dieci caratteri non si capirebbe: il lato nord del muro"


def _film(path):
    """A short video a browser plays (VP8), or a file that is not one where OpenCV cannot write it."""
    import cv2
    import numpy as np

    film = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"VP80"), 10, (320, 180))
    played = film.isOpened()
    for i in range(30 if played else 0):
        film.write(np.full((180, 320, 3), 40 + 5 * i, np.uint8))
    film.release()
    if not played:
        path.write_bytes(b"\x1aE\xdf\xa3")
    return played


def _site(tmp_path):
    """A site whose hypothesis has, by hand, two pictures, a video a site of before calls a file, and a PDF."""
    doc = _site_document(tmp_path / "progetto")
    site, _manifest, records, graph, media, _report = _built(doc, tmp_path / "site", unit_records=_site_rows(),
                                                             paradata=_source(tmp_path))
    data = site / "data"
    k = {n["label"]: key for key, n in graph["nodes"].items()}
    hyp = k["USVs 101"]
    media["2"]["caption"] = LONG
    played = _film(data / "media" / "5.webm")
    Image.new("RGB", (256, 144), (90, 90, 160)).save(data / "media" / "5-t.jpg")
    (data / "media" / "6.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    media["5"] = {"type": "file", "file": "data/media/5.webm", "thumb": "data/media/5-t.jpg", "caption": "Il giro",
                  "bytes": 2_345_678}
    media["6"] = {"type": "pdf", "file": "data/media/6.pdf", "thumb": None, "caption": "Le misure", "bytes": 30_400}
    records[hyp]["media"] = ["2", "5", "6", "3"]
    # a site of before: the type of the titles in capitals
    records[hyp]["title"] = records[hyp]["title"].replace("USVs", "USVS")
    graph["nodes"][hyp].update(label="USVS 101", media=records[hyp]["media"])
    # a property read straight from a document: its link passes the columns between
    graph["edges"].append([k["property prop1"], k["DOC D.2"], "has_documentation"])
    _write_json(data / "media.json", {"media": media})
    _write_json(data / "records.json", records)
    _write_json(data / "paradata.json", graph)
    return site, k, hyp, played


@contextmanager
def _page(site, tmp_path, size=(1200, 800)):
    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=size)
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            if browser.js("ppgSite.state.language") != "it":
                browser.js("document.getElementById('language').click()")
            yield browser
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def _select(browser, key):
    browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {key!r})")
    browser.wait(f"document.documentElement.dataset.highlight === {key!r}"
                 " && document.querySelector('#info .record') !== null", 10)


def _key(browser, key, on="document.activeElement"):
    browser.js(f"{on}.dispatchEvent(new KeyboardEvent('keydown', {{key: {key!r}, bubbles: true, cancelable: true}}))")


TOP = ("(() => {{ const a = document.querySelector({!r}).getBoundingClientRect();"
       " const b = document.getElementById('side').getBoundingClientRect(); return [a.top - b.top, b.height]; }})()")


def test_attachments_at_hand(tmp_path):
    """The record picked comes to the top of the panel and the bar over the plan says how many attachments it has: the
    button brings to them. They stand before the relations, each a tile with its whole caption within reach; the
    identification, which the title says, is one line; a site of before has its units spelt as the others."""
    site, k, hyp, _played = _site(tmp_path)
    with _page(site, tmp_path, size=(1000, 500)) as browser:
        assert browser.js("document.querySelector('#map .part-bar').hidden")
        _select(browser, hyp)
        assert abs(browser.js(TOP.format("#info .record"))[0]) < 12
        title = browser.js("document.querySelector('#info .record h3').textContent")
        assert title.startswith("USVs 101"), title
        folded = "document.querySelector('#info .record details.folded')"
        assert not browser.js(folded + ".open") and "101" in browser.js(folded + ".querySelector('summary').textContent")
        order = browser.js("[...document.querySelectorAll('#info .record > *')].map((n) => n.className || n.tagName)")
        assert order.index("attachments") < order.index("relations") < order.index("paradata"), order

        button = "document.querySelector('#map .part-bar [data-part=attachments]')"
        assert browser.js(button + ".textContent") == "Allegati (4)"
        browser.js("document.getElementById('side').scrollTop = 0")
        browser.js(button + ".click()")
        top, height = browser.js(TOP.format("#info .attachments"))
        assert top < height / 2, (top, height)
        assert browser.js("document.activeElement.textContent") == "Allegati (4)"

        tiles = browser.js("[...document.querySelectorAll('#info .thumb')].map((t) => [t.tagName, t.className,"
                           " (t.querySelector('.badge') || {}).textContent,"
                           " (t.querySelector('.thumb-about') || {}).textContent])")
        assert tiles == [["BUTTON", "thumb image", None, None], ["BUTTON", "thumb video", "", "Video · 2.3 MB"],
                         ["A", "thumb pdf", "PDF", "PDF · 30 kB"], ["BUTTON", "thumb image", None, None]], tiles
        boxes = browser.js("[...document.querySelectorAll('#info .thumb')].map((t) => [t.offsetWidth, t.offsetHeight])")
        assert min(min(b) for b in boxes) >= 100, boxes                       # to a finger, the PDF as the others
        caption = "document.querySelector('#info .thumb .thumb-caption')"
        assert browser.js(caption + ".textContent") == LONG
        assert browser.js(caption + ".clientHeight") > 2 * 12                  # two lines at least
        assert browser.js("document.querySelector('#info .thumb').title") == LONG
        link = browser.js("(() => { const a = document.querySelector('#info a.thumb');"
                          " return [a.getAttribute('href'), a.target, a.rel]; })()")
        assert link == ["data/media/6.pdf", "_blank", "noopener"]
        # a record without attachments has no button
        _select(browser, k["Extractor E.1"])
        assert browser.js("document.querySelector('#map .part-bar').hidden")


def test_the_viewer(tmp_path):
    """A picture opens large over the page with its whole caption and the original; the buttons, the arrows and a swipe
    go to the others, the video too; it closes by its button, Esc or a press beside the picture, and the focus goes
    back. Nothing of a video is asked before it is played; left, it stops."""
    site, _k, hyp, played = _site(tmp_path)
    with _page(site, tmp_path) as browser:
        _select(browser, hyp)
        now = ("(() => { const v = document.querySelector('.viewer'); return v && [v.querySelector('.viewer-place')"
               ".dataset.media, v.querySelector('.viewer-count').textContent, v.querySelector('.viewer-caption')"
               ".textContent, v.querySelector('.viewer-foot a').getAttribute('href')]; })()")
        browser.js("document.querySelector('#info .thumb').click()")
        assert browser.js(now)[:3] == ["2", "1 / 3", LONG]                      # the PDF opens apart
        assert browser.js("document.querySelector('.viewer [role=dialog]').getAttribute('aria-modal')") == "true"
        assert browser.js("document.querySelector('.viewer').contains(document.activeElement)")
        labels = browser.js("[...document.querySelectorAll('.viewer-step')].map((b) => [b.getAttribute('aria-label'),"
                            " b.disabled])")
        assert labels == [["Precedente", True], ["Successivo", False]]
        assert browser.js("document.querySelector('.viewer-place img').alt") == LONG

        _key(browser, "ArrowRight")
        assert browser.js(now) == ["5", "2 / 3", "Il giro", "data/media/5.webm"]
        video = browser.js("(() => { const v = document.querySelector('.viewer video'); return [v.controls,"
                           " v.hasAttribute('playsinline'), v.preload, v.getAttribute('poster'), v.paused]; })()")
        assert video == [True, True, "none", "data/media/5-t.jpg", True], video
        assert not [u for u in browser.requests if u.endswith("5.webm")]
        if played:
            browser.js("window.film = document.querySelector('.viewer video'); film.muted = true;"
                       " film.play().catch((e) => { window.notPlayed = String(e); }); 1")
            browser.wait("film.currentTime > 0.1 || window.notPlayed", 20)
            assert browser.js("window.notPlayed || ''") == ""                    # the policy of the page lets it
        browser.js("document.querySelector('.viewer-step.after').click()")
        assert browser.js(now)[:2] == ["3", "3 / 3"]
        if played:
            assert browser.js("film.paused")
        assert browser.js("document.querySelector('.viewer-step.after').disabled")
        swipe = """(() => { const s = document.querySelector('.viewer-stage');
          const t = (x) => new Touch({identifier: 1, target: s, clientX: x, clientY: 300});
          s.dispatchEvent(new TouchEvent('touchstart', {bubbles: true, touches: [t(%d)]}));
          s.dispatchEvent(new TouchEvent('touchend', {bubbles: true, touches: [], changedTouches: [t(%d)]})); })()"""
        browser.js(swipe % (300, 320))                                          # a finger that trembles
        assert browser.js(now)[0] == "3"
        browser.js(swipe % (200, 400))
        browser.js(swipe % (200, 400))
        assert browser.js(now)[0] == "2"

        opener = "document.activeElement === document.querySelector('#info .thumb')"
        _key(browser, "Escape")
        assert browser.js("document.querySelector('.viewer')") is None and browser.js(opener)
        for shut in (".viewer .close", ".viewer-place", ".viewer"):
            browser.js("document.querySelector('#info .thumb').click()")
            browser.js(f"document.querySelector({shut!r}).click()")
            assert browser.js("document.querySelector('.viewer')") is None and browser.js(opener), shut
        # another record picked: the viewer goes, and its video with it
        browser.js("document.querySelector('#info .thumb.video').click()")
        _select(browser, hyp)
        assert browser.js("document.querySelector('.viewer')") is None


def _middle(browser, selector):
    return browser.js(f"(() => {{ const r = document.querySelector({selector!r}).getBoundingClientRect();"
                      " return [r.left + r.width / 2, r.top + r.height / 2]; })()")


def _press(browser, key, code, modifiers=0):
    """A key of the keyboard, sent where the focus really is."""
    for kind in ("rawKeyDown", "keyUp"):
        browser.call("Input.dispatchKeyEvent", {"type": kind, "key": key, "code": key, "modifiers": modifiers,
                                                "windowsVirtualKeyCode": code})


def _drag(browser, start, end):
    for kind, (x, y) in (("mousePressed", start), ("mouseMoved", end), ("mouseReleased", end)):
        browser.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "buttons": 1,
                                                  "clickCount": 1})


def test_the_keys_after_a_real_click(tmp_path):
    """A click on the picture, or on the paper of the graph, leaves the focus in the dialog: Esc, the arrows and Tab
    go on. The arrows with Alt, Ctrl or Cmd are the browser's. A press begun inside and left outside closes nothing."""
    site, _k, hyp, _played = _site(tmp_path)
    with _page(site, tmp_path) as browser:
        _select(browser, hyp)
        shown = "(document.querySelector('.viewer .viewer-place') || {dataset: {}}).dataset.media || ''"
        inside = "document.querySelector('.overlay').contains(document.activeElement)"
        browser.js("window.prevented = []; document.addEventListener('keydown',"
                   " (e) => prevented.push(e.defaultPrevented)); document.querySelector('#info .thumb').click()")
        browser.wait("document.querySelector('.viewer-place img').naturalWidth > 0", 10)
        browser.click(*_middle(browser, ".viewer-place img"))
        assert browser.js(shown) == "2" and browser.js(inside)
        _press(browser, "Tab", 9, modifiers=8)                                  # backwards: the last stop
        assert browser.js("document.activeElement === document.querySelector('.viewer-foot a')")
        browser.click(*_middle(browser, ".viewer-place img"))
        for modifier in (1, 2, 4):                                              # Alt, Ctrl, Cmd
            browser.js("prevented.length = 0")
            browser.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight',"
                       f" bubbles: true, cancelable: true, altKey: {str(modifier == 1).lower()},"
                       f" ctrlKey: {str(modifier == 2).lower()}, metaKey: {str(modifier == 4).lower()}}}))")
            assert browser.js(shown) == "2" and browser.js("prevented") == [False], modifier
        _press(browser, "ArrowRight", 39)
        assert browser.js(shown) == "5"
        _press(browser, "ArrowLeft", 37)
        assert browser.js(shown) == "2"
        browser.wait("document.querySelector('.viewer-place img').naturalWidth > 0", 10)

        browser.js("document.querySelector('.viewer-place img').draggable = false")
        _drag(browser, _middle(browser, ".viewer-caption"), (5, 5))             # a text selected past the edge
        assert browser.js(shown) == "2"
        beside = browser.js("(() => { const r = document.querySelector('.viewer-stage').getBoundingClientRect();"
                            " return [r.left + r.width / 2, r.top + 4]; })()")
        _drag(browser, _middle(browser, ".viewer-place img"), beside)
        assert browser.js(shown) == "2"
        browser.click(*_middle(browser, ".viewer-place img"))
        _press(browser, "Escape", 27)
        assert browser.js("document.querySelector('.viewer')") is None
        browser.js("document.querySelector('#info .thumb').click()")
        browser.click(5, 5)                                                     # begun and left outside
        assert browser.js("document.querySelector('.viewer')") is None

        browser.js("document.querySelector('#info .paradata button.wide').click()")
        browser.click(*_middle(browser, ".overlay .dialog-head > :first-child"))
        assert browser.js(inside)
        _press(browser, "Escape", 27)
        assert browser.js("document.querySelector('.overlay')") is None


def test_a_relation_is_joined_to_its_own_node(tmp_path):
    """With documents numbered as the units, a relation of the stratigraphy to a unit that is not published stays a
    text; a link of the paradata goes to the node with that number, whole, on the side it points to."""
    site, k, hyp, _played = _site(tmp_path)
    data = site / "data"
    graph = json.loads((data / "paradata.json").read_text(encoding="utf-8"))
    records = json.loads((data / "records.json").read_text(encoding="utf-8"))
    doc, other = k["DOC D.2"], k["DOC D.1"]
    graph["nodes"][doc]["label"], graph["nodes"][other]["label"] = "DOC 2", "DOC A 7"
    graph["edges"] += [[hyp, doc, "has_documentation"], [hyp, other, "has_documentation"]]
    records[hyp]["relations"] = [["Taglia", "2", "1", None], [">>", "2", "1", None], ["<<", "2", "1", None],
                                 [">>", "7", "1", None], [">>", "a 7", "1", None]]
    _write_json(data / "paradata.json", graph)
    _write_json(data / "records.json", records)
    with _page(site, tmp_path) as browser:
        _select(browser, hyp)
        assert browser.js("[...document.querySelectorAll('#info .relations button')].map((b) => b.dataset.record)") \
            == [graph["nodes"][doc]["record"], graph["nodes"][other]["record"]]


def test_the_links_of_the_wide_graph(tmp_path):
    """In the graph opened wide no link passes behind a box it does not join, also where it skips a column; a node whose
    record has attachments says how many."""
    site, k, hyp, _played = _site(tmp_path)
    with _page(site, tmp_path) as browser:
        _select(browser, hyp)
        browser.js("document.querySelector('#info .paradata button.wide').click()")
        crossed = browser.js("""(() => {
          const boxes = [...document.querySelectorAll('.overlay .node')].map((g) => [g.dataset.key,
            g.querySelector('rect').getBBox()]);
          const out = [];
          for (const path of document.querySelectorAll('.overlay .edges path')) {
            const ends = path.dataset.edge.split(' ');
            for (let at = 0; at <= path.getTotalLength(); at += 1) {
              const p = path.getPointAtLength(at);
              for (const [key, b] of boxes) {
                if (!ends.includes(key) && p.x > b.x && p.x < b.x + b.width && p.y > b.y && p.y < b.y + b.height) {
                  out.push([path.dataset.edge, key]);
                }
              }
            }
          }
          return [document.querySelectorAll('.overlay .edges path').length, out];
        })()""")
        assert crossed[0] >= 8 and crossed[1] == [], crossed
        long = f"document.querySelector('.overlay .edges path[data-edge=\"{k['property prop1']} {k['DOC D.2']}\"]')"
        assert browser.js(long + " !== null")
        named = browser.js(f"document.querySelector('.overlay [data-key={hyp}]').querySelector('title').textContent")
        assert named == "USVs 101, 4 allegati"
        assert browser.js("document.querySelector('.overlay .node.this .clip text').textContent") == "4"


def test_a_unit_of_the_plan_without_the_names_of_its_columns(tmp_path):
    """Clicked on the plan, a unit with a record shows what its drawing adds by a name of the site: never the column
    names of the drawing, nor again what the record says."""
    site, k, _hyp, _played = _site(tmp_path)
    units = site / "data" / "units.geojson"
    block = json.loads(units.read_text(encoding="utf-8"))
    for feature in block["features"]:
        feature["properties"].update(colonna_interna="x1", altra_colonna=7)
    _write_json(units, block)
    with _page(site, tmp_path) as browser:
        us12 = k["US 12"]
        at = browser.js("(() => { const f = ppgSite.state.entries.find((e) => e.def.id === 'units').layer.getSource()"
                        f".getFeatures().find((g) => g.get('record') === {us12!r}); let s = f.getGeometry();"
                        " if (s.getType() === 'MultiPolygon') s = s.getPolygon(0);"
                        " const p = ppgSite.map.getPixelFromCoordinate(s.getInteriorPoint().getCoordinates());"
                        " const r = document.getElementById('map').getBoundingClientRect();"
                        " return [r.left + p[0], r.top + p[1]]; })()")
        browser.click(*at)
        browser.wait("document.querySelector('#info .record') !== null", 10)
        text = browser.js("document.getElementById('info').textContent")
        assert "colonna" not in text, text
        heads = browser.js("[...document.querySelectorAll('#info .record > table')][0].textContent")
        assert "Superficie" in heads and "Tipo" not in heads, heads
