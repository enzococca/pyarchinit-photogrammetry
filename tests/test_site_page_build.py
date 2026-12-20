"""The page that presents a site (io.site_page) in the build, the viewer, the record of the project and the command
line. Synthetic projects, invented names."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path, PurePosixPath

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


def _stopped(doc, folder, monkeypatch, **kw):
    """A build of ``folder`` that stops before its ``site.json``, its temporary folder left behind."""
    real = site._copy_viewer

    def stop(*a, **k):
        real(*a, **k)
        (folder / f"{site.WORK}x").mkdir()
        raise KeyboardInterrupt

    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(site, "_copy_viewer", stop)
        _build(doc, folder, **kw)
    assert not (folder / "site.json").exists()


def test_files_of_the_user_outlive_a_build_stopped_halfway(doc, tmp_path, monkeypatch):
    folder, _ = _build(doc, tmp_path / "s")
    (folder / ".ppg-publish.json").write_text("{}")
    mine = {"map.html": "<p>mia</p>", "it.html": "mio", "page/x.txt": "mio"}
    (folder / "page").mkdir()
    for name, text in mine.items():
        (folder / name).write_text(text)
    _stopped(doc, folder, monkeypatch)
    for page in (None, _page()):  # files of others beside the leftovers, as for any other name: never written
        with pytest.raises(FileExistsError):
            _build(doc, folder, page=page)
        assert {n: (folder / n).read_text() for n in mine} == mine


@pytest.mark.parametrize("page", [None, _page()])
def test_a_build_of_a_page_stopped_halfway_is_built_again(doc, tmp_path, monkeypatch, page):
    folder = tmp_path / "s"
    _stopped(doc, folder, monkeypatch, page=_page())
    assert (folder / "page").exists() and site.folder_kind(folder) == "site"
    _build(doc, folder, page=page)
    assert [(folder / n).exists() for n in ("map.html", "en.html", "page")] == [page is not None] * 3


def test_a_language_file_of_the_user_is_kept(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "a", language="it", page=_page())
    (folder / "en.html").write_text("mio")
    for page in (_page(), None, _page()):  # a page in Italian alone has no use for that name
        _build(doc, folder, language="it", page=page)
        assert (folder / "en.html").read_text() == "mio"
    folder, _ = _build(doc, tmp_path / "b", page=_page())
    (folder / "it.html").write_text("mio")
    _build(doc, folder, page=_page())
    _build(doc, folder)
    assert (folder / "it.html").read_text() == "mio" and not (folder / "en.html").exists()


def test_a_file_of_the_user_in_the_folder_of_the_page_stays(doc, tmp_path):
    folder, _ = _build(doc, tmp_path / "s", page=_page(hero=_photo(doc)))
    (folder / "page" / "mio.txt").write_text("mio")
    _build(doc, folder, page=_page())
    assert (folder / "page" / "mio.txt").exists() and not (folder / "page" / "hero.jpg").exists()
    _build(doc, folder)
    assert [p.name for p in (folder / "page").iterdir()] == ["mio.txt"]


def _built_by_an_older_version(doc, folder):
    """The site built again by a version that knows nothing of the page: it leaves its files, but index.html."""
    kept = {n: (folder / n).read_bytes() for n in ("map.html", "en.html")}
    aside = folder.parent / "aside"
    shutil.copytree(folder / "page", aside)
    _build(doc, folder)
    for name, data in kept.items():
        (folder / name).write_bytes(data)
    shutil.move(aside, folder / "page")


@pytest.mark.parametrize("page", [None, _page()])
def test_a_page_left_by_an_older_version_is_ours(doc, tmp_path, page):
    from pyarchinit_photogrammetry.io import site_publish

    folder, _ = _build(doc, tmp_path / "s", page=_page(
        people=[{"name": "Nome Cognome", "photo": _photo(doc)}], contacts=_both("tel. 000")))
    _built_by_an_older_version(doc, folder)
    plan = site_publish.plan(folder, "scavo")
    assert plan.page_people == ["Nome Cognome"] and plan.page_photos == 1 and plan.page_contacts
    assert [c[1] for c in plan.codes if c[0] == "problem"] == ["page_left"]
    assert "map.html" in plan.problems[0] and "en.html" in plan.problems[0] and "build" in plan.problems[0]
    _build(doc, folder, page=page)
    assert [(folder / n).exists() for n in ("map.html", "en.html", "page")] == [page is not None] * 3
    assert site_publish.plan(folder, "scavo").ok


def test_the_volumes_are_not_drawn_when_a_model_is_to_come(tmp_path, monkeypatch):
    """The page is written before the model and again after it: one view is drawn, with the model."""
    from test_site_sharp import _model

    from pyarchinit_photogrammetry.io import site_view

    drawn, draw = [], site_view.draw

    def counted(site_, layers, *rest):
        drawn.append([x["id"] for x in layers])
        return draw(site_, layers, *rest)

    monkeypatch.setattr(site_view, "draw", counted)
    doc = _model(tmp_path / "m", "generic")[0].document
    other = doc.add_chunk("Prima")  # an older survey, with its volumes
    volumes = {"id": "volumes", "type": "volumes", "url": "proxies.glb"}
    from pyarchinit_photogrammetry.io import site_page as sp

    for later in ({"id": "model", "type": "tiles"}, {"id": "cloud", "type": "points"}):
        chunks = [{"key": "0", "date": "2024-01-01", "layers": [volumes, later]},
                  {"key": str(other.key), "date": "2020-01-01", "layers": [volumes]}]
        assert sp.default_pictures(tmp_path, _page(), {"chunks": chunks}, tmp_path) == {} and drawn == []
    _build(doc, tmp_path / "s", products=("model",), page=_page())
    assert drawn == [["model"]]


def test_default_pictures_of_the_cards(doc, tmp_path):
    files = sorted(p.name for p in Path(doc.path).parent.rglob("*"))
    folder, _ = _build(doc, tmp_path / "s", page=_page())
    plan, section = folder / "page" / "card-plan.jpg", folder / "page" / "card-sections.jpg"
    assert _near(_centre(plan), (40, 160, 60)) and _near(_centre(section), (200, 60, 40))
    with Image.open(plan) as im:  # without the empty sixth
        assert im.size == (500, 400)
    assert sorted(p.name for p in (folder / "page").glob("card-*")) == ["card-3d.jpg", "card-plan.jpg", "card-sections.jpg"]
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


@pytest.mark.parametrize("folder, text", [
    ("/progetto.ppg.files", "/progetto.ppg.files"),
    (r"\progetto.ppg.files", "/progetto.ppg.files"),  # the same folder as Path writes it on Windows
    (r"D:\progetto.ppg.files", "D:/Progetto.ppg.files"), (r"D:\progetto.ppg.files", "xD:\\progetto.ppg.files")])
def test_the_folder_of_a_project_in_the_root_is_cut(doc, tmp_path, monkeypatch, folder, text):
    """Nothing of ``_PATH`` nor of the private roots names ``/progetto.ppg.files``: the page is told it."""
    monkeypatch.setattr(site, "_private_roots", lambda *a: [])
    monkeypatch.setattr(type(doc), "files_path", property(lambda self: PurePosixPath(folder)))  # its text as it is
    notes = site_page.write_page(tmp_path / "s", _page(description=_both(f"In {text}/a.txt")),
                                 {"languages": ["it"], "chunks": []}, tmp_path, roots=site._page_roots(doc, []))
    html = (tmp_path / "s" / "index.html").read_text(encoding="utf-8")
    assert notes == [] and "progetto.ppg.files" not in html.lower() and "a.txt" in html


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
    sources = site.site_sources(doc)
    state = site.page_state(doc, sources)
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


def test_stale_when_a_date_the_page_shows_changes(doc, tmp_path):
    ch, other = doc.chunks[0], doc.add_chunk("Saggio non pubblicato")
    ch.meta["date"] = "2024-05-12"
    record = json.loads(json.dumps(_record(doc, tmp_path, _page())))
    assert "2024" in (tmp_path / "s" / "index.html").read_text(encoding="utf-8")
    assert site.site_stale(doc, record) == []
    other.meta["date"] = "2020-01-01"  # not on the page
    doc.meta[site_page.KEY] = _page(surveys={str(other.key): {"it": "Non pubblicato"}})
    assert site.site_stale(doc, record) == []
    ch.meta["date"] = "2024-06-01"
    assert site.site_stale(doc, record) == ["page"]
    ch.meta["date"] = "2024-05-12"
    doc.meta[site_page.KEY] = page = _page(surveys={"0": {"date": "2019"}})
    assert site.site_stale(doc, record) == ["page"]
    shutil.rmtree(tmp_path / "s")
    record = _record(doc, tmp_path, page)
    ch.meta["date"] = "2024-06-01"  # the page shows the one typed
    assert site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = {**page, "enabled": False, "turned_off": True}
    assert site.site_stale(doc, record) == ["page"]


@pytest.mark.parametrize("timeline", [False, True])
def test_the_date_of_the_chunk_is_on_the_page(doc, tmp_path, timeline):
    """With *Una data alla volta* on or off; in ``site.json`` only when it is on."""
    doc.chunks[0].meta["date"] = "2024-05-12"
    built, manifest = _build(doc, tmp_path / "s", page=_page(), timeline=timeline)
    site.record_site(doc, built / "site.json", {}, site.site_sources(doc))
    text = (built / "index.html").read_text(encoding="utf-8")
    assert 'class="surveys"' in text and "2024" in text.partition('class="surveys"')[2]
    assert ("2024-05-12" in json.dumps(manifest)) is timeline
    products = ["orthomosaic", "units", "proxies", "sections"]
    site.preview_page(doc, tmp_path / "a", _page(), tmp_path, {"chunks": ["0"], "products": products,
                                                               "timeline": timeline}, built=built)
    alone = (tmp_path / "a" / "index.html").read_text(encoding="utf-8")
    assert alone.replace("map-it.html", "map.html") == text


def test_a_wrong_date_shows_none(doc, tmp_path):
    """Neither the one typed nor that of the chunk: on the page, in the preview and for what makes it stale."""
    ch = doc.chunks[0]
    ch.meta["date"] = "2024-05-12"
    page = _page(surveys={"0": {"it": "Una riga", "date": "maggio"}})
    record = _record(doc, tmp_path, page)
    text = (tmp_path / "s" / "index.html").read_text(encoding="utf-8")
    assert "Una riga" in text and "<time" not in text and "maggio" not in text
    assert site_page.published(tmp_path / "s")["dates"] == 0
    notes = site.preview_page(doc, tmp_path / "a", page, tmp_path, {"chunks": ["0"], "products": ["orthomosaic"]})
    alone = (tmp_path / "a" / "index.html").read_text(encoding="utf-8")
    assert len(notes) == 1 and "date" in notes[0] and "Una riga" in alone and "<time" not in alone
    ch.meta["date"] = "2024-06-01"
    assert site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = _page(surveys={"0": {"it": "Una riga", "date": ""}})  # cleared: the same page
    assert site.site_stale(doc, record) == []
    doc.meta[site_page.KEY] = _page(surveys={"0": {"it": "Una riga"}})
    assert site.site_stale(doc, record) == ["page"]


def test_turned_off_is_never_published(doc, tmp_path):
    built, manifest = _build(doc, tmp_path / "s", page=_page(turned_off=True))
    assert not [f for f in built.rglob("*") if f.is_file() and b"turned_off" in f.read_bytes()]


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
    assert "index.html is the page" in r.output
    r = CliRunner().invoke(app, [*args, "--no-page"])
    assert r.exit_code == 0, r.output
    assert not (tmp_path / "s" / "map.html").exists()
    (tmp_path / "s" / "map.html").write_text("mia")
    r = CliRunner().invoke(app, [*args, "--no-page"])
    assert r.exit_code == 0 and "index.html is the page" not in r.output, r.output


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


def test_the_view_asked_opens_on_the_latest_date_that_has_it(doc, tmp_path):
    from test_site import Browser

    import pyarchinit_photogrammetry as ppg

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    others = []
    for n, gone in enumerate((("proxies",), ("proxies", "elevations"))):  # sections until 2024, volumes until 2023
        path = shutil.copytree(Path(doc.path).parent, tmp_path / f"altro{n}") / "progetto.ppg"
        others.append(ppg.Document.open(path))
        for key in gone:
            others[-1].chunks[0].meta.pop(key)
    chunks = [doc.chunks[0], *(d.chunks[0] for d in others)]
    folder, manifest = _build(doc, tmp_path / "s", chunks=chunks, page=_page(),
                              dates=list(zip(chunks, ("2023-05-01", "2024-05-01", "2025-05-01"))))
    assert len(manifest["timeline"]) == 3
    browser = Browser(executable, tmp_path / "profilo")
    try:
        with _serving(folder) as port:
            for query, epoch, tab in (("view=3d", 0, "3d"), ("view=looks", 0, "3d"), ("view=sections", 1, "sections"),
                                      ("view=plan", 2, "plan"), ("view=x", 2, "plan"), ("", 2, "plan")):
                assert _open(browser, f"http://127.0.0.1:{port}/map.html?{query}") == tab, query
                assert browser.js("ppgSite.state.epoch") == epoch, query
                assert browser.js(f"{STATE}.epoch") == str(epoch)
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


# ---------------------------------------------------------------------------------------------- a build that stopped
def test_a_stopped_build_names_the_files_in_the_way(doc, tmp_path, monkeypatch):
    folder = tmp_path / "s"
    _stopped(doc, folder, monkeypatch, page=_page())
    assert site.build_leftovers(folder) == []
    for n in range(6):
        (folder / f"nota {n}.txt").write_text("mia")
    (folder / ".DS_Store").write_text("")
    assert site.build_leftovers(folder) == [f"nota {n}.txt" for n in range(6)]
    with pytest.raises(FileExistsError) as e:
        _build(doc, folder)
    said = str(e.value)
    assert "stopped" in said and "nota 0.txt, nota 1.txt, nota 2.txt" in said and "nota 5.txt" not in said
    assert "3 more" in said and "move" in said and "not a site built by this program" not in said
    assert (folder / "nota 0.txt").read_text() == "mia"
    other = tmp_path / "altra"
    other.mkdir()
    (other / "tesi.txt").write_text("mia")
    assert site.build_leftovers(other) == []
    with pytest.raises(FileExistsError, match="not a site built by this program"):
        _build(doc, other)
    (other / ".ppg-publish.json").write_text("{}")  # the record of a publication says it as well
    assert site.build_leftovers(other) == ["tesi.txt"]


# ---------------------------------------------------------------------------------------------- the page alone
def _images_of(doc, page, tmp_path) -> Path:
    folder = tmp_path / "copie"
    folder.mkdir()
    for f in site_page.image_folder(doc).iterdir():
        shutil.copyfile(f, folder / f.name)
    return folder


def test_the_page_alone_is_the_one_of_the_site(doc, tmp_path):
    page = _page(people=[{"name": "Nome Cognome", "photo": _photo(doc)}], surveys={"0": {"it": "Un rilievo",
                                                                                         "date": "2024"}})
    products = ["orthomosaic", "units", "proxies", "sections"]
    built, _ = _build(doc, tmp_path / "s", page=page)
    site.record_site(doc, built / "site.json", {}, site.site_sources(doc))
    folder = tmp_path / "anteprima"
    notes = site.preview_page(doc, folder, page, _images_of(doc, page, tmp_path),
                              {"chunks": ["0"], "products": products, "languages": ["it", "en"]}, built=built)
    assert notes == []
    for name, lang in (("index.html", "it"), ("en.html", "en")):
        alone = (folder / name).read_text(encoding="utf-8")
        assert f'href="map-{lang}.html' in alone and 'href="map.html' not in alone
        assert alone.replace(f"map-{lang}.html", "map.html") == (built / name).read_text(encoding="utf-8")
    files = [{f.name: f.read_bytes() for f in (x / "page").iterdir()} for x in (folder, built)]
    assert files[0] == files[1] and "card-plan.jpg" in files[0]  # the pictures of the cards too
    for lang, words in (("it", "insieme al sito"), ("en", "with the site")):
        text = (folder / f"map-{lang}.html").read_text(encoding="utf-8")
        assert words in text and f'<html lang="{lang}">' in text and "<script" not in text
        assert site_page.POLICY in text


def _two_surveys(doc, tmp_path, first: str, second: str):
    """A second chunk, its orthophoto blue and its elevation grey (the first: green and red), with their dates."""
    one, two = doc.chunks[0], doc.add_chunk("Saggio 2")
    two.crs = one.crs
    _ortho(two, (30, 40, 220))
    _elevation(two, colour=(90, 90, 90))
    one.meta["date"], two.meta["date"] = first, second
    return one, two


PLAN = {"green": (40, 160, 60), "blue": (30, 40, 220)}


def _preview_and_site(doc, tmp_path, page, ticked=("0", "1")):
    """The pictures of the map in the site and in the preview made after it (None: none)."""
    doc.meta[site_page.KEY] = page
    products = ["orthomosaic", "sections"]
    sources = site.site_sources(doc, ["0", "1"], products)
    path = doc.export_site(tmp_path / "s", page=page, chunks=["0", "1"], products=products)
    site.record_site(doc, path, {}, sources)
    (tmp_path / "vuota").mkdir(exist_ok=True)
    site.preview_page(doc, tmp_path / "a", page, tmp_path / "vuota", {"chunks": list(ticked), "products": products},
                      built=tmp_path / "s")
    out = []
    for folder in (tmp_path / "s", tmp_path / "a"):
        card = folder / "page" / "card-plan.jpg"
        out.append(next((k for k, c in PLAN.items() if _near(_centre(card), c)), "?") if card.exists() else None)
    return out


@pytest.mark.parametrize("surveys, latest", [
    ({}, "blue"), ({"1": {"date": "2010"}}, "green"), ({"0": {"date": "2030"}}, "green"),
    ({"1": {"date": ""}}, "blue"), ({"1": {"date": "maggio"}}, "blue")])  # no date shown: that of the chunk sorts
def test_the_pictures_are_of_the_latest_survey_the_page_shows(doc, tmp_path, surveys, latest):
    _two_surveys(doc, tmp_path, "2020-01-01", "2024-05-12")
    assert _preview_and_site(doc, tmp_path, _page(surveys=surveys)) == [latest, latest]
    assert "2024-05-12" not in (tmp_path / "s" / "site.json").read_text(encoding="utf-8")  # only for sorting
    if surveys.get("1", {}).get("date") in ("", "maggio"):
        assert "2024" not in (tmp_path / "s" / "index.html").read_text(encoding="utf-8")


def test_the_preview_takes_the_pictures_of_the_chunks_ticked(doc, tmp_path):
    _two_surveys(doc, tmp_path, "2020-01-01", "2024-05-12")
    assert _preview_and_site(doc, tmp_path, _page(), ticked=["0"]) == ["blue", "green"]


def test_no_picture_when_the_chunks_of_the_site_are_not_known(doc, tmp_path):
    _two_surveys(doc, tmp_path, "2020-01-01", "2024-05-12")
    page, options = _page(), {"chunks": ["0", "1"], "products": ["orthomosaic"]}
    assert _preview_and_site(doc, tmp_path, page) == ["blue", "blue"]
    record = doc.meta[site.META_KEY]
    sources = record["sources"]

    def picture():
        site.preview_page(doc, tmp_path / "a", page, tmp_path / "vuota", options, built=tmp_path / "s")
        return (tmp_path / "a" / "page" / "card-plan.jpg").exists()

    assert picture()
    record["sources"] = {"0": sources["0"]}  # fewer than the site holds
    assert not picture()
    record["sources"] = {"1": sources["1"], "0": sources["0"]}  # not in its order
    assert not picture()
    record["sources"] = sources
    record["folder"] = "altrove"  # the record is of another site
    assert not picture()
    doc.meta.pop(site.META_KEY)
    assert not picture()


def test_the_command_names_a_survey_by_its_label(doc, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc.add_chunk("Saggio lontano")
    doc.meta[site_page.KEY] = _page(surveys={"1": {"it": "Una riga"}})
    doc.save()
    r = CliRunner().invoke(app, ["web", "build", str(doc.path), str(tmp_path / "s"), "--product", "units"])
    assert r.exit_code == 0 and "the survey 'Saggio lontano'" in r.output, r.output
    assert "lontano" not in (tmp_path / "s" / "site.json").read_text(encoding="utf-8")


def test_the_page_alone_without_a_site(doc, tmp_path):
    folder = tmp_path / "anteprima"
    page = _page(hero=_photo(doc))
    options = {"chunks": ["0"], "products": ["orthomosaic"], "languages": ["en"]}
    images = _images_of(doc, page, tmp_path)
    for built in (None, tmp_path / "nessuno"):  # written again in the same folder: the same page
        assert site.preview_page(doc, folder, page, images, options, built=built) == []
        text = (folder / "index.html").read_text(encoding="utf-8")
        assert "page/hero.jpg" in text and "map-en.html?view=plan" in text and "view=3d" not in text
        assert not (folder / "page" / "card-plan.jpg").exists() and not (folder / "it.html").exists()


def test_the_text_of_a_survey_not_in_the_site_is_told_by_its_name(doc, tmp_path):
    """The keys of the chunks say nothing to the user; a date alone (the window proposes it) is not told at all."""
    doc.add_chunk("Saggio lontano")
    doc.add_chunk("Saggio vicino")
    page = _page(surveys={"1": {"it": "Una riga"}, "2": {"it": "", "date": "2020"}})
    (tmp_path / "vuota").mkdir()
    notes = site.preview_page(doc, tmp_path / "a", page, tmp_path / "vuota", {"chunks": ["0"], "products": ["units"]})
    assert len(notes) == 1 and "'Saggio lontano'" in notes[0]
    folder, manifest = _build(doc, tmp_path / "s", chunks=["0"], page=page)
    assert "lontano" not in json.dumps(manifest)  # it is not published: no name of it in site.json
    assert notes[0] in site.survey_names(doc, manifest["build"]["notes"])
    from pyarchinit_photogrammetry.core.removal import ChunkRemoval

    ChunkRemoval(doc, [doc.chunk_by_label("Saggio lontano")]).apply()  # its text waits for an undo
    assert notes[0] in site.survey_names(doc, manifest["build"]["notes"])


def test_the_links_of_the_page_on_a_host_without_html(doc, tmp_path):
    """Cloudflare Pages answers ``/map.html?...`` with a permanent redirect to ``/map?...`` (as ``wrangler pages dev``
    does): the view and the language of the links of the page survive it, and so does the way back."""
    import threading
    from http.server import ThreadingHTTPServer

    from test_site import Browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    folder, _ = _build(doc, tmp_path / "s", page=_page())

    class Pages(site._Handler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=str(folder), **kw)

        def send_head(self):
            path, _, query = self.path.partition("?")
            search = f"?{query}" if query else ""
            if path.endswith(".html"):
                self.send_response(308)
                self.send_header("Location", ("/" if path == "/index.html" else path[:-5]) + search)
                self.send_header("Content-Length", "0")
                self.end_headers()
                self._left = None
                return None
            if path != "/" and (folder / f"{path[1:]}.html").is_file():
                self.path = f"{path}.html{search}"
            return super().send_head()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    browser = None
    try:
        browser = Browser(executable, tmp_path / "profilo")
        at = f"http://127.0.0.1:{httpd.server_address[1]}"
        for page, lang in (("/", "it"), ("/en.html", "en")):
            browser.call("Page.navigate", {"url": at + page})
            browser.wait(f"document.documentElement.lang === '{lang}' && document.querySelectorAll('.card').length === 3"
                         " && document.readyState === 'complete'", 30)
            browser.js("document.querySelector('.button[href*=\"view=3d\"]').click()")
            browser.wait(f"{STATE}.state === 'ready'", 60)
            assert browser.js("location.pathname + location.search") == f"/map?view=3d&lang={lang}"
            assert browser.js("[ppgSite.state.tab, document.documentElement.lang]") == ["3d", lang]
            browser.js("document.getElementById('home').click()")
            browser.wait(f"document.querySelector('.card') !== null && document.documentElement.lang === '{lang}'", 30)
        assert not browser.errors, browser.errors
    finally:
        if browser is not None:
            browser.close()
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)


def test_the_plan_opens_on_the_survey(doc, tmp_path):
    """The plan opens, and **Whole survey** goes back, on what the rasters show: not on a drawing far larger, nor on
    their empty edges. The drawing can still be reached. A site of before has its extent alone."""
    from shapely.geometry import box

    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from test_site import Browser

    ch = doc.chunks[0]
    ch.meta["drawings"]["units"].append(UnitPolygon(box(700.0, 4700.0, 1300.0, 5300.0), us="99", area="1").to_dict())
    folder, manifest = _build(doc, tmp_path / "s", products=("orthomosaic", "units"))
    chunk = manifest["chunks"][0]
    assert chunk["extent"][2] - chunk["extent"][0] == pytest.approx(600, abs=0.01)
    x0, y0, x1, y1 = chunk["survey"]
    assert (x1 - x0, y1 - y0) == pytest.approx((5, 4), abs=0.05)                # without its empty sixth
    assert chunk["surveyed"] == chunk["survey"]                                 # no stray patch here
    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    browser = Browser(executable, tmp_path / "profilo")
    view = "ppgSite.map.getView()"
    seen = f"{view}.calculateExtent(ppgSite.map.getSize())"
    try:
        with _serving(folder) as port:
            at = f"http://127.0.0.1:{port}/"
            _open(browser, at)
            first = browser.js(seen)
            assert first[0] < x0 and first[2] > x1 and first[1] < y0 and first[3] > y1
            assert first[2] - first[0] < 30 and browser.js(f"{view}.getCenter()") == pytest.approx(
                [(x0 + x1) / 2, (y0 + y1) / 2], abs=0.01)
            browser.js(f"{view}.fit({json.dumps(chunk['extent'])})")
            wide = browser.js(seen)
            assert wide[2] - wide[0] > 590
            browser.js("document.getElementById('fit').click()")
            assert browser.js(seen) == pytest.approx(first, abs=0.2)           # the bar moves the page by a few pixels
            # beside a chunk of drawings alone: still on the survey
            def written():  # an hour apart: the browser asks for what changed since the second of the copy it has
                at_s = (folder / "site.json").stat().st_mtime + 3600
                (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
                os.utime(folder / "site.json", (at_s, at_s))

            manifest["chunks"].append({**chunk, "id": "2", "label": "Disegni", "layers": [], "sections": []})
            del manifest["chunks"][1]["survey"], manifest["chunks"][1]["surveyed"]
            written()
            _open(browser, at + "?two")
            assert browser.js(seen) == pytest.approx(first, abs=0.5)
            manifest["chunks"].pop()
            # a stray patch 40 m away: not in the opening, the button shows it
            chunk["surveyed"] = [x0, y0, x1 + 40, y1]
            written()
            _open(browser, at + "?stray")
            assert browser.js(seen) == pytest.approx(first, abs=0.5)
            browser.js("document.getElementById('fit').click()")
            all_of_it = browser.js(seen)
            assert all_of_it[0] < x0 and x1 + 40 < all_of_it[2] < x1 + 100
            del chunk["surveyed"]  # a site of 2.5.3
            written()
            _open(browser, at + "?one")
            browser.js(f"{view}.fit({json.dumps(chunk['extent'])})")
            browser.js("document.getElementById('fit').click()")
            assert browser.js(seen) == pytest.approx(first, abs=0.5)
            del chunk["survey"]
            written()
            _open(browser, at + "?before")
            before = browser.js(seen)
            assert before[2] - before[0] > 590
        assert not browser.errors, browser.errors
    finally:
        browser.close()


def test_the_survey_of_a_dem_with_empty_edges(tmp_path):
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    values = np.full((1, 3000, 4000), -9999.0, np.float32)
    values[0, 1000:1500, 2000:2600] = 12.0
    import pyarchinit_photogrammetry as ppg

    d = ppg.Document()
    ch = d.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    d.save(tmp_path / "progetto" / "scavo.ppg")
    dem = ch.own_product_path("dem")
    dem.parent.mkdir(parents=True, exist_ok=True)
    write_geotiff(dem, values, (1000.0, 5000.0), 0.01, ch.crs, nodata=-9999.0)
    ch._set_product("dem", dem)
    manifest = json.loads(d.export_site(tmp_path / "s", frame="crs", products=("dem",)).read_text(encoding="utf-8"))
    chunk = manifest["chunks"][0]
    assert chunk["extent"] == pytest.approx([1000, 4970, 1040, 5000], abs=0.01)
    assert chunk["survey"] == pytest.approx([1020, 4985, 1026, 4990], abs=0.1)


def test_the_plan_opens_on_the_orthophoto_without_stray_patches(tmp_path):
    """An orthophoto of 8 x 8 m with a scrap 50 m away, in a DEM that goes far beyond it: the survey is the orthophoto,
    and so is the picture of its card; without an orthophoto, the DEM without its scraps. A second trench is kept."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    d = ppg.Document()
    ch = d.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    d.save(tmp_path / "progetto" / "scavo.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    rgba = np.zeros((4, 600, 600), np.uint8)
    rgba[0] = 180
    for rows, cols in ((slice(100, 180), slice(100, 180)), (slice(590, 595), slice(590, 595))):
        rgba[3, rows, cols] = 255
    ch._set_product("orthomosaic", write_geotiff(ch.data_dir / "o.tif", rgba, (1000.0, 5060.0), 0.1, ch.crs))
    dem = np.full((1, 600, 600), -9999.0, np.float32)
    for rows, cols in ((slice(50, 350), slice(50, 350)), (slice(400, 440), slice(400, 440)), (0, 0), (599, 599)):
        dem[0, rows, cols] = 12.0
    ch._set_product("dem", write_geotiff(ch.data_dir / "d.tif", dem, (1000.0, 5060.0), 0.1, ch.crs, nodata=-9999.0))
    for n, (products, expected) in enumerate(((("orthomosaic", "dem"), [1010, 5042, 1018, 5050]),
                                              (("dem",), [1005, 5016, 1044, 5055]))):
        folder, manifest = _build(d, tmp_path / f"s{n}", products=products, frame="crs", page=_page())
        assert manifest["chunks"][0]["survey"] == pytest.approx(expected, abs=0.11), products
        with Image.open(folder / "page" / "card-plan.jpg") as im:
            wide, high = expected[2] - expected[0], expected[3] - expected[1]
            assert im.width / im.height == pytest.approx(wide / high, rel=0.03)
            if "orthomosaic" not in products:  # an empty part takes the colour of the page, not black
                assert min(im.convert("RGB").getpixel((im.width - 9, 9))) > 200


def test_small_trenches_stay_in_the_survey(tmp_path):
    """A 30 x 30 m excavation with twenty 2 x 2 m pits around it, each a two-hundredth of it: together they are not
    stray, the plan opens on them all. A scrap far away is left out of the opening, not of ``surveyed``."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    d = ppg.Document()
    ch = d.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    d.save(tmp_path / "progetto" / "scavo.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    rgba = np.zeros((4, 1000, 1000), np.uint8)
    rgba[0] = 180
    rgba[3, 300:600, 300:600] = 255
    for n in range(10):
        side = 20 + n % 2  # as measured: not all the same
        rgba[3, 100:120, 50 + 70 * n:50 + 70 * n + side] = rgba[3, 700:720, 50 + 70 * n:50 + 70 * n + side] = 255
    rgba[3, 990:993, 990:993] = 255
    ch._set_product("orthomosaic", write_geotiff(ch.data_dir / "o.tif", rgba, (1000.0, 5100.0), 0.1, ch.crs))
    folder, manifest = _build(d, tmp_path / "s", products=("orthomosaic",), frame="crs", page=_page())
    chunk = manifest["chunks"][0]
    assert chunk["survey"] == pytest.approx([1005, 5028, 1070.1, 5090], abs=0.11)
    assert chunk["surveyed"] == pytest.approx([1005, 5000.7, 1099.3, 5090], abs=0.11)
    with Image.open(folder / "page" / "card-plan.jpg") as im:  # the map card as the opening
        assert im.width / im.height == pytest.approx(65.1 / 62, rel=0.03)


@pytest.mark.parametrize("sizes, kept", [
    ([10000], 1), ([10000, 99], 1), ([10000, 110], 2),      # alone: under a hundredth of all there is, or not
    ([10000] + [49] * 20, 21), ([10000] + [49] * 20 + [1], 21),  # many: not stray, the crumb beside them is
    ([10000, 2500, 3, 2, 1], 2)])
def test_the_patches_left_out(sizes, kept):
    """Those left out, together, are under a hundredth of what is covered, and never some of many alike."""
    mask, at = np.zeros((120, 1200), bool), 0
    ends = []
    for size in sizes:
        high = min(size, 100)
        wide = -(-size // high)
        mask[:high, at:at + wide] = np.arange(high * wide).reshape(high, wide) < size
        ends.append(at + wide)
        at += wide + 2
    assert site._bulk(mask)[3] == ends[kept - 1]


def _colours(path) -> dict:
    """Where the red, blue and green pixels of a picture are: ``{colour: (share, mean row)}``."""
    with Image.open(path) as im:
        a = np.asarray(im.convert("RGB"), int)
    out = {}
    for name, colour in (("red", (200, 40, 40)), ("blue", (40, 90, 200)), ("green", (40, 160, 60))):
        here = np.abs(a - colour).max(2) < 45
        out[name] = (float(here.mean()), float(np.nonzero(here)[0].mean()) if here.any() else None)
    return out


def test_the_view_drawn_for_a_card(tmp_path):
    """The glTF files of a site drawn without a window: a texture the right way up, colours given at the points, the
    points of a cloud, a thing without colours; far crumbs do not make it small; nothing to draw is None."""
    import io

    from pyarchinit_photogrammetry.io import site_cloud, site_view, web

    def y_up(xyz):
        xyz = np.asarray(xyz, float)
        return np.column_stack([xyz[:, 0], xyz[:, 2], -xyz[:, 1]])

    image = np.zeros((64, 64, 3), np.uint8)
    image[:32], image[32:] = (200, 40, 40), (40, 90, 200)  # red above, blue below
    jpeg = io.BytesIO()
    Image.fromarray(image).save(jpeg, "JPEG", quality=95)
    # a wall that faces the camera (it looks from the south-east), red in its upper half, on a green ground
    wall = {"position": y_up([(-2, -2, 0), (2, 2, 0), (2, 2, 4), (-2, -2, 4)]), "index": np.array([0, 1, 2, 0, 2, 3]),
            "uv": np.array([(0, 1), (1, 1), (1, 0), (0, 0)], float), "image": jpeg.getvalue()}
    ground = {"position": y_up([(-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0)]), "index": np.array([0, 1, 2, 0, 2, 3]),
              "colour": np.full((4, 3), (40, 160, 60.0))}
    crumb = {"position": y_up([(300, 300, 0), (300.1, 300, 0), (300, 300.1, 0)]), "index": np.arange(3),
             "colour": np.full((3, 3), 90.0)}
    (tmp_path / "t.glb").write_bytes(web._glb([wall, ground, crumb]))
    (tmp_path / "tileset.json").write_text(json.dumps({"root": {"refine": "REPLACE", "content": {"uri": "t.glb"}}}))
    out = site_view.draw(tmp_path, [{"type": "tiles", "url": "tileset.json"}], tmp_path / "model.png", "#fbfaf7")
    seen = _colours(out)
    assert Image.open(out).size == site_view.SIZE
    assert all(share > 0.02 for share, _row in seen.values()), seen
    assert seen["red"][1] < seen["blue"][1] < site_view.SIZE[1], seen

    rng = np.random.default_rng(0)
    points = np.column_stack([rng.random((20000, 2)) * 6, np.zeros(20000)])
    site_cloud.write_cloud_tiles(tmp_path / "cloud", points, np.full((20000, 3), (40, 90, 200), np.uint8))
    out = site_view.draw(tmp_path, [{"type": "points", "url": "cloud/tileset.json"}], tmp_path / "cloud.png", "#fbfaf7")
    assert _colours(out)["blue"][0] > 0.3
    assert site_view.draw(tmp_path, [], tmp_path / "x.png", "#fbfaf7") is None


def _gltf(blob: bytes, change, more: bytes = b"") -> bytes:
    """The binary glTF ``blob`` with its JSON changed by ``change(json, where more begins)`` and ``more`` added."""
    size = int.from_bytes(blob[12:16], "little")
    head, data = json.loads(blob[20:20 + size]), blob[28 + size:]
    change(head, len(data))
    text = json.dumps(head).encode()
    text += b" " * (-len(text) % 4)
    data += more
    return (b"glTF" + (2).to_bytes(4, "little") + (28 + len(text) + len(data)).to_bytes(4, "little")
            + len(text).to_bytes(4, "little") + b"JSON" + text + len(data).to_bytes(4, "little") + b"BIN\0" + data)


def test_the_materials_of_a_card(tmp_path):
    """What another program writes in a glTF: a colour without a texture (linear), one that tints the texture, a
    texture repeated, mirrored or held at its edge beyond 0-1, moved and turned (``KHR_texture_transform``)."""
    import io

    from pyarchinit_photogrammetry.io import site_view, web

    image = np.zeros((64, 64, 3), np.uint8)
    image[:32], image[32:] = (200, 40, 40), (40, 90, 200)  # red above, blue below
    jpeg = io.BytesIO()
    Image.fromarray(image).save(jpeg, "JPEG", quality=95)
    corners = np.array([(-2, 0, 2), (2, 0, -2), (2, 4, -2), (-2, 4, 2)], float)  # Y up, towards the camera
    wall = {"position": corners, "index": np.array([0, 1, 2, 0, 2, 3]),
            "uv": np.array([(0, 1), (1, 1), (1, 0), (0, 0)], float), "image": jpeg.getvalue()}
    textured = web._glb([wall])
    plain = web._glb([{k: wall[k] for k in ("position", "index")}])

    def seen(blob, kind="tiles"):
        (tmp_path / "t.glb").write_bytes(blob)
        (tmp_path / "tileset.json").write_text(json.dumps({"root": {"content": {"uri": "t.glb"}}}))
        (tmp_path / "looks.json").write_text(json.dumps({"looks": [{"model": "t.glb"}]}))
        url = {"tiles": "tileset.json", "looks": "looks.json", "volumes": "t.glb"}[kind]
        return _colours(site_view.draw(tmp_path, [{"type": kind, "url": url}], tmp_path / "x.png", "#fbfaf7"))

    def factor(*rgb):
        return lambda head, _at: head["materials"][0]["pbrMetallicRoughness"].update(baseColorFactor=[*rgb, 1.0])

    # (40, 160, 60) in sRGB, shaded
    green = factor(0.0212, 0.3515, 0.0452)
    assert seen(_gltf(plain, green), "looks")["green"][0] > 0.05
    assert seen(_gltf(plain, green), "volumes")["green"][0] == 0  # the volumes of the program: their own colour
    as_is = seen(textured)
    assert as_is["red"][0] > 0.05 and as_is["blue"][0] > 0.02
    tinted = seen(_gltf(textured, factor(0.5, 1.0, 1.0)))
    assert tinted["red"][0] == 0 and tinted["blue"][0] == pytest.approx(as_is["blue"][0], rel=0.1)

    def coordinates(uv, wrap):
        def change(head, at):
            head["bufferViews"].append({"buffer": 0, "byteOffset": at, "byteLength": 32})
            head["accessors"].append({"bufferView": len(head["bufferViews"]) - 1, "componentType": 5126, "count": 4,
                                      "type": "VEC2"})
            head["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"] = len(head["accessors"]) - 1
            head["samplers"][0] = {} if wrap is None else {"wrapS": wrap, "wrapT": wrap}
        return _gltf(textured, change, np.asarray(uv, "<f4").tobytes())

    moved = wall["uv"] + (3, 1)  # a whole image further down
    for wrap in (None, 10497):
        here = seen(coordinates(moved, wrap))
        assert here["red"][1] < here["blue"][1]                                   # as without
    here = seen(coordinates(moved, 33071))
    assert here["red"][0] == 0 and here["blue"][0] > 0.09                         # its last row
    here = seen(coordinates(moved, 33648))
    assert here["red"][1] > here["blue"][1]                                       # upside down

    def transform(**how):
        def change(head, _at):
            head["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"] = \
                {"KHR_texture_transform": how}
        return _gltf(textured, change)

    here = seen(transform(scale=[1, 0.5]))
    assert here["blue"][0] < 0.01 < here["red"][0]                                # its upper half alone
    here = seen(transform(scale=[1, 0.5], offset=[0, 0.5]))
    assert here["red"][0] < 0.01 < here["blue"][0]
    here = seen(transform(rotation=np.pi, offset=[1, 1]))
    assert here["red"][1] > here["blue"][1]


def test_the_card_of_the_3d_has_the_model(doc, tmp_path, monkeypatch):
    """The model is written after the page: its card has a view of it all the same, and each note of the page is said
    once. A view that cannot be drawn leaves the card without, never the site."""
    from test_site_sharp import _model

    from pyarchinit_photogrammetry.io import site_view

    ch = _model(tmp_path / "m", "generic")[0]
    page = _page(cards={"plan": "persa.jpg"})
    folder, manifest = _build(ch.document, tmp_path / "s", products=("model",), page=page)
    with Image.open(folder / "page" / "card-3d.jpg") as im:
        a = np.asarray(im.convert("RGB"), float)
    centre = a[a.shape[0] // 3:-a.shape[0] // 3, a.shape[1] // 3:-a.shape[1] // 3]
    assert centre.std((0, 1)).min() > 15  # the stones of the texture, not a plain block
    assert 'src="page/card-3d.jpg"' in (folder / "index.html").read_text(encoding="utf-8")

    def broken(*_a):
        raise RuntimeError("no")

    monkeypatch.setattr(site_view, "draw", broken)
    folder, manifest = _build(doc, tmp_path / "b", page=_page(cards={"sections": "persa.jpg"}))
    assert not list((folder / "page").glob("card-3d.*"))
    assert sum("persa.jpg" in n for n in manifest["build"]["notes"]) == 1


def test_the_preview_keeps_its_pictures(doc, tmp_path, monkeypatch):
    """Looked at again, the pictures drawn are taken as they are; drawn again for another theme, or a site built
    again."""
    from pyarchinit_photogrammetry.io import site_view

    _two_surveys(doc, tmp_path, "2020-01-01", "2024-05-12")
    options = {"chunks": ["0", "1"], "products": ["orthomosaic", "proxies"]}
    sources, built = site.site_sources(doc, **options), tmp_path / "s"
    site.record_site(doc, doc.export_site(built, page=_page(), **options), {}, sources)
    (tmp_path / "vuota").mkdir()
    drawn, reduced, draw, small = [], [], site_view.draw, site_page._reduced
    monkeypatch.setattr(site_view, "draw", lambda *a: (drawn.append(1), draw(*a))[1])
    monkeypatch.setattr(site_page, "_reduced", lambda *a: (reduced.append(1), small(*a))[1])

    def look(**page):
        site.preview_page(doc, tmp_path / "a", _page(**page), tmp_path / "vuota", options, built=built,
                          keep=tmp_path / "keep")
        return {n: (tmp_path / "a" / "page" / f"card-{n}.jpg").read_bytes() for n in ("plan", "3d")}

    first = look()
    assert (len(drawn), len(reduced)) == (1, 1)
    assert look(title={"en": "Another"}) == first and (len(drawn), len(reduced)) == (1, 1)
    assert look(theme="light")["3d"] != first["3d"] and len(drawn) == 2
    later = (built / "site.json").stat().st_mtime + 60
    os.utime(built / "site.json", (later, later))
    assert look() == first and len(drawn) == 3
