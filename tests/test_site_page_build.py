"""The page that presents a site (io.site_page) in the build, the viewer, the record of the project and the command
line. Synthetic projects, invented names."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pyarchinit_photogrammetry.io import site, site_page
from test_site import _serving, find_browser
from test_site_golden import _digests, _volumes_document

PAGE_FILES = ("map.html", "en.html", "it.html", "page")


def _both(text: str) -> dict:
    return {"it": text, "en": text}


def _ortho(ch, colour=(40, 160, 60)) -> Path:
    """An orthophoto of 6 x 4 m over the units of the chunk, one colour, transparent in its left sixth."""
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    rgba = np.zeros((4, 400, 600), np.uint8)
    for band, value in enumerate(colour):
        rgba[band] = value
    rgba[3, :, 100:] = 255
    path = write_geotiff(ch.data_dir / "orthomosaic.tif", rgba, (1000.0, 5003.0), 0.01, ch.crs)
    ch._set_product("orthomosaic", path)
    return path


def _elevation(ch, name="Prospetto sud", colour=(200, 60, 40)) -> dict:
    """An elevation of 5 x 2 m with its orthophoto, as the program lists it."""
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    folder = ch.data_dir / "elevations"
    folder.mkdir(parents=True, exist_ok=True)
    n = len(ch.meta.get("elevations") or [])
    rgb = np.zeros((3, 200, 500), np.uint8)
    for band, value in enumerate(colour):
        rgb[band] = value
    path = write_geotiff(folder / f"e{n}.tif", rgb, (0.0, 2.0), 0.01, None)
    entry = {"id": f"e{n}", "name": name, "kind": "elevation", "v_is_height": False, "resolution": 0.01,
             "frame": {"kind": "plane", "origin": [1000.0, 5000.0, 100.0], "u_axis": [1.0, 0.0, 0.0],
                       "v_axis": [0.0, 0.0, 1.0]},
             "depth": [-1.0, 1.0], "bounds": [0.0, 0.0, 5.0, 2.0],
             "orthophoto": path.relative_to(ch.data_dir).as_posix(), "relief": "elevations/none.tif"}
    ch.meta.setdefault("elevations", []).append(entry)
    return entry


@pytest.fixture
def doc(tmp_path):
    """A saved project with an orthophoto, two units and their volumes, an elevation."""
    d = _volumes_document(tmp_path / "progetto")
    _ortho(d.chunks[0])
    _elevation(d.chunks[0])
    d.save()
    return d


def _page(**more) -> dict:
    return {"enabled": True, "title": _both("Torre di prova"), **more}


def _photo(doc, colour=(10, 20, 200), size=(300, 300)) -> str:
    src = Path(doc.path).parent / "scelta.png"
    Image.new("RGB", size, colour).save(src)
    return site_page.add_image(doc, src)


def _build(doc, folder, **kw):
    path = doc.export_site(folder, products=kw.pop("products", ("orthomosaic", "units", "proxies", "sections")), **kw)
    return path.parent, json.loads(path.read_text(encoding="utf-8"))


def _centre(path: Path) -> tuple:
    with Image.open(path) as im:
        return im.convert("RGB").getpixel((im.width // 2, im.height // 2))


def _near(a, b, tol=12) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


# ---------------------------------------------------------------------------------------------- the build
def test_a_site_without_a_page_is_the_one_of_before(doc, tmp_path):
    plain, manifest = _build(doc, tmp_path / "a")
    off, _ = _build(doc, tmp_path / "b", page={"title": _both("Torre"), "enabled": False})
    assert _digests(plain) == _digests(off)
    names = {p.relative_to(plain).as_posix() for p in plain.rglob("*")}
    assert names == {p.relative_to(off).as_posix() for p in off.rglob("*")}
    assert not names & {*PAGE_FILES, "app/page.css"} and "page" not in manifest
    assert b"app/main.js" in (plain / "index.html").read_bytes()


def test_the_page_and_the_viewer(doc, tmp_path):
    folder, manifest = _build(doc, tmp_path / "s", title="Scavo", page=_page(
        people=[{"name": "Nome Cognome", "photo": _photo(doc)}, {"name": "Altra Persona"}],
        contacts=_both("info@ente.example")))
    first, second = ((folder / n).read_text(encoding="utf-8") for n in ("index.html", "en.html"))
    assert "Torre di prova" in first and '<html lang="it">' in first and '<html lang="en">' in second
    assert "<script" not in first + second
    viewer = (folder / "map.html").read_text(encoding="utf-8")
    assert "app/main.js" in viewer and "<title>Scavo</title>" in viewer
    assert (folder / "app" / "page.css").exists() and (folder / "page" / "person-1.jpg").exists()
    assert "map.html?view=plan" in first and "map.html?view=3d" in first and "map.html?view=sections" in first
    assert manifest["page"] == {"enabled": True, "people": 2, "photos": 1, "contacts": True}
    text = json.dumps(manifest)
    assert "Cognome" not in text and "Torre di prova" not in text and "info@" not in text
    assert all("key" not in c for c in manifest["chunks"])
    assert not [p for p in folder.iterdir() if p.name.startswith(site.WORK)]


def test_one_language(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "s", language="en", page=_page())
    assert '<html lang="en">' in (folder / "index.html").read_text(encoding="utf-8")
    assert not (folder / "en.html").exists() and not (folder / "it.html").exists()


def test_a_page_switched_off_leaves_none_of_its_files(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "s", page=_page())
    assert all((folder / n).exists() for n in ("map.html", "en.html", "page"))
    (folder / "CNAME").write_text("scavo.example")
    _build(doc, folder)
    assert not [n for n in PAGE_FILES if (folder / n).exists()] and not (folder / "app" / "page.css").exists()
    assert b"app/main.js" in (folder / "index.html").read_bytes()
    assert (folder / "CNAME").exists()


def test_files_of_the_user_named_as_those_of_the_page_are_kept(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "s")
    (folder / "page").mkdir()
    (folder / "page" / "mio.txt").write_text("mio")
    (folder / "en.html").write_text("mio")
    _build(doc, folder)  # no page before, no page now: they are not of the program
    assert (folder / "page" / "mio.txt").exists() and (folder / "en.html").read_text() == "mio"
    before = (folder / "site.json").read_bytes()
    with pytest.raises(FileExistsError, match="en.html, page"):
        _build(doc, folder, page=_page())
    assert (folder / "page" / "mio.txt").exists() and (folder / "site.json").read_bytes() == before


def test_a_folder_with_the_files_of_a_page_is_still_ours(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "s", page=_page())
    assert site.folder_kind(folder) == "site"
    (folder / "site.json").unlink()  # a build stopped before its manifest
    (folder / f"{site.WORK}x").mkdir()
    assert site.folder_kind(folder) == "site"
    _build(doc, folder)
    assert not [n for n in PAGE_FILES if (folder / n).exists()]


def test_default_pictures_of_the_cards(doc, tmp_path):
    files = sorted(p.name for p in Path(doc.path).parent.rglob("*"))
    folder, _ = _build(doc, tmp_path / "s", page=_page())
    plan, section = folder / "page" / "card-plan.jpg", folder / "page" / "card-sections.jpg"
    assert _near(_centre(plan), (40, 160, 60)) and _near(_centre(section), (200, 60, 40))
    with Image.open(plan) as im:  # the empty part takes the colour of the page, not black
        assert max(im.size) <= site_page.SIDES["card"] and min(im.convert("RGB").getpixel((5, im.height // 2))) > 200
    assert sorted(p.name for p in (folder / "page").glob("card-*")) == ["card-plan.jpg", "card-sections.jpg"]
    assert sorted(p.name for p in Path(doc.path).parent.rglob("*")) == files  # nothing made in the project


def test_a_large_orthophoto_is_reduced(doc, tmp_path):
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    ch = doc.chunks[0]
    grey = np.full((3, 1600, 2400), 90, np.uint8)
    ch._set_product("orthomosaic", write_geotiff(ch.data_dir / "orthomosaic.tif", grey, (1000.0, 5003.0), 0.0025,
                                                 ch.crs))
    folder, _ = _build(doc, tmp_path / "s", page=_page())
    with Image.open(folder / "page" / "card-plan.jpg") as im:
        assert max(im.size) == site_page.SIDES["card"]


def test_pictures_chosen_by_the_user_win(doc, tmp_path):
    folder, manifest = _build(doc, tmp_path / "s", page=_page(cards={"plan": _photo(doc), "sections": "persa.jpg"}))
    assert _near(_centre(folder / "page" / "card-plan.jpg"), (10, 20, 200))
    assert not (folder / "page" / "card-sections.jpg").exists()  # chosen and lost: said, not replaced
    assert any("persa.jpg" in n for n in manifest["build"]["notes"])


def test_the_line_of_a_survey_goes_by_the_key_of_its_chunk(doc, tmp_path):
    import pyarchinit_photogrammetry as ppg

    other = ppg.Document.open(shutil.copytree(Path(doc.path).parent, tmp_path / "altro") / "progetto.ppg")
    assert str(other.chunks[0].key) == str(doc.chunks[0].key)
    folder, manifest = _build(doc, tmp_path / "s", chunks=[other.chunks[0], doc.chunks[0]],
                              labels=[(other.chunks[0], "Altro scavo"), (doc.chunks[0], "Saggio")],
                              page=_page(surveys={str(doc.chunks[0].key): _both("Pulizia e rilievo")}))
    text = (folder / "index.html").read_text(encoding="utf-8")
    assert text.count("Pulizia e rilievo") == 1
    assert text.index("Saggio</dt>") < text.index("Pulizia e rilievo")
    assert "Altro scavo</dt></div>" in text  # the chunk of another project has the same key, not its line
    assert not any("survey" in n for n in manifest["build"]["notes"])


def test_texts_of_the_page_hold_no_folder_of_the_project(doc, tmp_path):
    project = Path(doc.path)
    folder, _ = _build(doc, tmp_path / "s", page=_page(
        description=_both(f"Vedi {project.parent}/relazione.txt"),
        citation=_both(f"In {doc.files_dir}/site_page/a.txt")))
    text = (folder / "index.html").read_text(encoding="utf-8")
    assert str(project.parent) not in text and ".ppg.files" not in text and "relazione.txt" in text


def test_the_folder_of_a_project_in_the_root_is_cut(doc, tmp_path, monkeypatch):
    """Nothing of ``_PATH`` nor of the private roots names ``/progetto.ppg.files``: the page is told it."""
    monkeypatch.setattr(site, "_private_roots", lambda *a: [])
    monkeypatch.setattr(type(doc), "files_dir", property(lambda self: Path("/progetto.ppg.files")))
    notes = site_page.write_page(tmp_path / "s", _page(description=_both("In /progetto.ppg.files/a.txt")),
                                 {"languages": ["it"], "chunks": []}, tmp_path, roots=site._page_roots(doc, []))
    assert notes == [] and "/progetto.ppg.files" not in (tmp_path / "s" / "index.html").read_text(encoding="utf-8")


def test_the_budget_counts_the_page(doc, tmp_path, monkeypatch):
    seen = []
    real = site._viewer_size
    monkeypatch.setattr(site, "_viewer_size", lambda: seen.append(site._size(tmp_path / "s")) or real())
    folder, manifest = _build(doc, tmp_path / "s", page=_page(hero=_photo(doc, size=(900, 600))))
    written = sum(site._size(folder / n) for n in ("page", "app/page.css", "index.html", "en.html"))
    assert written > 0 and seen == [site._size(folder / "data") + written]
    on_disk = site._size(folder) - (folder / "site.json").stat().st_size
    assert manifest["build"]["size"] == on_disk


# ---------------------------------------------------------------------------------------------- the record
def _record(doc, tmp_path, page):
    doc.meta[site_page.KEY] = page
    sources, state = site.site_sources(doc), site.page_state(doc)
    path = doc.export_site(tmp_path / "s", page=page)
    return site.record_site(doc, path, {}, sources, page=state)


def test_stale_when_the_page_or_its_images_change(doc, tmp_path):
    page = _page(hero=_photo(doc))
    record = json.loads(json.dumps(_record(doc, tmp_path, page)))
    assert "Torre" not in json.dumps(record)
    assert site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = {**page, "subtitle": _both("Altro")}
    assert site.site_stale(doc, record) == ["page"]
    doc.meta[site_page.KEY] = page
    hero = site_page.image_folder(doc) / page["hero"]
    st = hero.stat()
    os.utime(hero, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert site.site_stale(doc, record) == ["page"]
    hero.unlink()
    assert site.site_stale(doc, record) == ["page"]
    doc.meta[site_page.KEY] = {**page, "enabled": False}
    assert site.site_stale(doc, record) == ["page"]


def test_no_page_is_not_stale(doc, tmp_path):
    record = _record(doc, tmp_path, None)
    assert "page" not in record and site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = {"enabled": False, "title": _both("Bozza")}
    assert site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = _page()
    assert site.site_stale(doc, record) == ["page"]


# ---------------------------------------------------------------------------------------------- the command line
def test_web_build_uses_the_page_of_the_project(doc, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc.meta[site_page.KEY] = _page()
    doc.save()
    args = ["web", "build", str(doc.path), str(tmp_path / "s"), "--product", "units"]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0, r.output
    assert (tmp_path / "s" / "map.html").exists()
    assert "Torre di prova" in (tmp_path / "s" / "index.html").read_text(encoding="utf-8")
    r = CliRunner().invoke(app, [*args, "--no-page"])
    assert r.exit_code == 0, r.output
    assert not (tmp_path / "s" / "map.html").exists()


# ---------------------------------------------------------------------------------------------- the browser
STATE = "document.documentElement.dataset"


def _open(browser, url):
    browser.call("Page.navigate", {"url": url})
    browser.wait(f"location.href === {json.dumps(url)} && ['ready', 'error'].includes({STATE}.state)", 60)
    assert browser.js(f"{STATE}.state") == "ready", browser.errors
    return browser.js("ppgSite.state.tab")


def test_the_viewer_opens_on_the_view_asked(doc, tmp_path):
    from test_site import Browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    with_page, _ = _build(doc, tmp_path / "s", page=_page())
    plain, _ = _build(doc, tmp_path / "p", products=("units",))
    browser = Browser(executable, tmp_path / "profilo")
    try:
        with _serving(with_page) as port:
            at = f"http://127.0.0.1:{port}/"
            browser.call("Page.navigate", {"url": at})
            browser.wait("document.querySelectorAll('.card').length === 3 && document.readyState === 'complete'")
            assert browser.js("[...document.images].every((i) => i.loading === 'lazy' || i.naturalWidth > 0)")
            browser.js("document.querySelector('.button[href*=\"view=3d\"]').click()")  # from the page itself
            browser.wait(f"{STATE}.state === 'ready'", 60)
            assert browser.js("ppgSite.state.tab") == "3d"
            for view, tab in (("3d", "3d"), ("looks", "3d"), ("sections", "sections"), ("plan", "plan"),
                              ("x", "plan"), ("constructor", "plan"), ("", "plan")):
                assert _open(browser, f"{at}map.html?view={view}") == tab, view
            assert _open(browser, f"{at}map.html?view=3d") == "3d"
            browser.js("ppgSite.setTab('plan')")  # the drawings of the plan were read meanwhile
            assert browser.js("ppgSite.state.entries.find((e) => e.def.id === 'units')"
                              ".layer.getSource().getFeatures().length") == 2

            # the language asked wins over the one remembered, an unknown one is ignored; the way back
            browser.js("localStorage.setItem('ppg-site-language', 'it')")
            _open(browser, f"{at}map.html?view=plan&lang=en")
            assert browser.js("document.documentElement.lang") == "en"
            home = "document.getElementById('home')"
            assert browser.js(f"{home}.getAttribute('href')") == "en.html"
            english = browser.js(f"{home}.textContent")
            browser.js("document.getElementById('language').click()")
            assert browser.js(f"{home}.getAttribute('href')") == "index.html"
            assert browser.js(f"{home}.textContent") != english
            _open(browser, f"{at}map.html?lang=xx")
            assert browser.js("document.documentElement.lang") == "it"
            browser.js(f"{home}.click()")
            browser.wait("document.querySelector('.card') !== null")
        with _serving(plain) as port:
            assert _open(browser, f"http://127.0.0.1:{port}/?view=3d") == "plan"  # a view the site does not have
            assert browser.js("document.getElementById('home')") is None
        assert not browser.errors, browser.errors
    finally:
        browser.close()


def test_a_site_without_a_plan_opens_on_what_it_has(doc, tmp_path):
    from test_site import Browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    folder, _ = _build(doc, tmp_path / "s", products=("proxies", "sections"), page=_page())
    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    for chunk in manifest["chunks"]:  # no trace on the plan either
        chunk["layers"] = [x for x in chunk["layers"] if x["id"] != "sections"]
    (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
    browser = Browser(executable, tmp_path / "profilo")
    try:
        with _serving(folder) as port:
            for view, tab in (("plan", "3d"), ("sections", "sections"), ("3d", "3d")):
                assert _open(browser, f"http://127.0.0.1:{port}/map.html?view={view}") == tab
        assert not browser.errors, browser.errors
    finally:
        browser.close()
