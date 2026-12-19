"""The page that presents a published site (io.site_page): its content, its images, its HTML. Every name is invented."""
from __future__ import annotations

import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

from pyarchinit_photogrammetry.io import site_page
from pyarchinit_photogrammetry.io.site_page import (accent_on, add_image, image_folder, names_public, normalise,
                                                    write_page)

LAYERS = {
    "ortho": {"id": "ortho", "type": "image"}, "units": {"id": "units", "type": "vector"},
    "model": {"id": "model", "type": "tiles"}, "looks": {"id": "looks", "type": "looks"},
    "sections": {"id": "sections", "type": "vector"},
}


def _manifest(*layers, sections=(), languages=("it", "en"), **more) -> dict:
    chunk = {"id": "1", "label": "Saggio 1", "date": "2024-05-12", "layers": [LAYERS[k] for k in layers]}
    if sections:
        chunk["sections"] = [{"id": s, "name": s} for s in sections]
    return {"format": "ppg-site", "title": "Scavo di prova", "languages": list(languages), "chunks": [chunk], **more}


def _both(text: str) -> dict:
    return {"it": text, "en": text}


class _Page(HTMLParser):
    """The tags of a page, its links, its images, its text."""

    def __init__(self, path: Path):
        super().__init__()
        self.source = path.read_text(encoding="utf-8")
        self.tags, self.links, self.images, self.texts = [], [], [], []
        self.feed(self.source)
        self.text = " ".join(" ".join(self.texts).split())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "a":
            self.links.append(attrs.get("href"))
        if tag == "img":
            self.images.append(attrs.get("src"))

    def handle_data(self, data):
        self.texts.append(data)

    def ids(self):
        return [a["id"] for _t, a in self.tags if a.get("id")]

    def having(self, cls):
        return [(t, a) for t, a in self.tags if cls in (a.get("class") or "").split()]


def _write(tmp_path, page, manifest=None, images=None, name="index.html"):
    folder = tmp_path / "site"
    folder.mkdir(exist_ok=True)
    images = images or tmp_path / "images"
    images.mkdir(exist_ok=True)
    notes = write_page(folder, normalise({"enabled": True, **page}), manifest or _manifest("ortho"), images)
    return _Page(folder / name), notes


def _image(path: Path, size=(640, 420), colour=(150, 110, 70), mode="RGB", **options) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new(mode, size, colour).save(path, **options)
    return path.name


def _document(folder: Path):
    import pyarchinit_photogrammetry as ppg

    folder.mkdir(parents=True, exist_ok=True)
    doc = ppg.Document()
    doc.save(folder / "progetto.ppg")
    return doc


# ---------------------------------------------------------------------------------------------- the content
def test_normalise_gives_every_key_and_drops_wrong_types():
    empty = normalise(None)
    assert empty == normalise({}) == normalise("x")
    assert empty["enabled"] is False and empty["title"] == {"it": "", "en": ""}
    assert empty["people"] == [] and empty["logos"] == [] and empty["cards"] == {} and empty["surveys"] == {}
    assert empty["theme"] in site_page.THEMES and re.fullmatch(r"#[0-9a-f]{6}", empty["accent"])
    data = normalise({
        "enabled": "yes", "title": {"it": 3, "en": "Tower", "fr": "Tour"}, "hero": ["x"], "logo": "../../secret.png",
        "hero_is_reconstruction": 1, "accent": "red;}body{display:none", "theme": "dark",
        "people": ["x", {"name": "Nome Cognome", "role": "boss", "photo": "/etc/a.jpg", "age": 3}],
        "logos": {"image": "a.png"}, "cards": {"plan": "a.jpg", "3d": 4, "other": "b.jpg"},
        "surveys": {1: {"it": "Prima"}, "2": "x"}, "unknown": 1})
    assert data["enabled"] is False and data["title"] == {"it": "", "en": "Tower"}
    assert data["hero"] == "" and data["logo"] == "" and data["hero_is_reconstruction"] is False
    assert data["accent"] == empty["accent"] and data["theme"] == empty["theme"]
    assert data["people"] == [{"name": "Nome Cognome", "role": {"it": "", "en": ""}, "institution": "", "photo": "",
                               "link": ""}]
    assert data["logos"] == [] and data["cards"] == {"plan": "a.jpg"}
    assert data["surveys"] == {"1": {"it": "Prima", "en": ""}}
    assert set(data) == set(empty)
    assert normalise(json.loads(json.dumps(data))) == data


def test_text_is_escaped(tmp_path):
    nasty = """<script>alert("x")</script> & 'y' <img src=x onerror=alert(1)>"""
    page, _ = _write(tmp_path, {
        **{k: _both(nasty) for k in ("title", "subtitle", "description", "licence", "citation", "contacts")},
        "people": [{"name": nasty, "role": _both(nasty), "institution": nasty}], "logos": [{"name": nasty}],
        "surveys": {"Saggio 1": _both(nasty)}})
    assert not [t for t, _a in page.tags if t in ("script", "img")]
    assert page.text.count("""<script>alert("x")</script> & 'y'""") >= 10
    assert "<script" not in page.source


def test_a_title_of_the_site_is_escaped_too(tmp_path):
    manifest = _manifest("ortho", title="</title><script>1</script>")
    manifest["chunks"][0]["label"] = "<b>1</b>"
    page, _ = _write(tmp_path, {}, manifest)
    assert "<script" not in page.source and "<b>1" not in page.source
    assert "</title><script>1</script>" in page.text


def test_only_https_and_mailto_links(tmp_path):
    bad = ["javascript:alert(1)", "http://ente.example/", "data:text/html,x", "file:///Users/nome/x", "//ente.example",
           " java\nscript:alert(1)", "https://", "https://a b", 'https://ente.example/"onclick="x', "mailto:",
           "https://nome:segreto@ente.example/"]
    people = [{"name": f"Persona {n}", "link": link} for n, link in enumerate(bad)]
    good = ["https://ente.example/pagina?a=1&b=2", "mailto:nome@ente.example"]
    people += [{"name": "Nome Cognome", "link": link} for link in good]
    page, notes = _write(tmp_path, {
        "people": people, "logos": [{"name": "Ente", "link": "javascript:alert(1)"}],
        "contacts": _both("Scrivere a nome@ente.example o https://ente.example/contatti. Non http://no.example")})
    outside = [x for x in page.links if not re.match(r"(map|index|en|it)\.html|#", x)]
    assert outside == [*good, "mailto:nome@ente.example", "https://ente.example/contatti"]
    assert sum("link" in n for n in notes) == len(bad) + 1
    assert not any("segreto" in n or "javascript" in n for n in notes)
    assert all(n.endswith("without a private folder, of any computer, are published") for n in notes if "link" in n)
    assert all(a.get("rel") == "noopener noreferrer" for t, a in page.tags
               if t == "a" and a["href"].startswith("https:"))


def test_links_with_an_apostrophe(tmp_path):
    wiki = "https://it.wikipedia.org/wiki/L'Aquila"
    assert site_page.link_ok(wiki)
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": wiki}], "contacts": {
        "it": f"Vedi {wiki}, oppure '{wiki}'. Poi 'https://ente.example/a' e l'indirizzo a@ente.example"}})
    outside = [x for x in page.links if x.startswith(("https", "mailto"))]
    assert outside == [wiki, wiki, wiki, "https://ente.example/a", "mailto:a@ente.example"] and notes == []
    assert page.source.count(">https://it.wikipedia.org/wiki/L&#x27;Aquila</a>") == 2
    assert "</a>&#x27;. Poi &#x27;<a" in page.source and "</a>&#x27; e l&#x27;indirizzo <a" in page.source


def test_paths_of_the_computer_are_cut(tmp_path):
    project = tmp_path / "lavoro"
    images = project / "p.ppg.files" / "site_page"
    images.mkdir(parents=True)
    page, _ = _write(tmp_path, {
        "title": _both(f"{project}/Scavo"),
        "description": _both(f"Un testo che resta.\n\n{Path.home()}/rilievi/nota.txt"),
        "people": [{"name": "/Users/nome/Cognome", "institution": r"C:\dati\Ente"}]}, images=images)
    assert str(tmp_path) not in page.source and str(Path.home()) not in page.source
    assert "/Users" not in page.source and "dati" not in page.source
    assert "Un testo che resta." in page.text and "nota.txt" in page.text and "Scavo" in page.text


# ---------------------------------------------------------------------------------------------- the sections
def test_empty_sections_are_not_drawn(tmp_path):
    manifest = _manifest()
    manifest["chunks"] = []
    page, notes = _write(tmp_path, {}, manifest)
    assert notes == [] and page.ids() == []
    assert not [t for t, _a in page.tags if t in ("h2", "section", "img", "dl")]
    assert "Scavo di prova" in page.text and "pyarchinit-photogrammetry" in page.text
    assert not [x for x in page.links if x.startswith("#")]
    assert [x for x in page.links if x.startswith("map.html")]  # the viewer is always reached
    page, _ = _write(tmp_path, {"people": [{"name": "  ", "institution": "Ente"}],
                                "logos": [{"link": "https://a.example"}]}, manifest)
    assert not [t for t, _a in page.tags if t == "h2"]
    page, _ = _write(tmp_path, {"people": [{"name": "Nome Cognome"}]}, _manifest("ortho"))
    assert [x for x in page.links if x.startswith("#")] == ["#explore", "#surveys", "#people"] == \
        ["#" + i for i in page.ids()]


@pytest.mark.parametrize("layers, sections, expected", [
    (("ortho",), (), ["plan"]),
    (("units",), (), ["plan"]),
    (("model",), (), ["3d"]),
    (("sections",), ("A",), ["sections"]),
    (("ortho", "model", "looks"), ("A",), ["plan", "3d", "sections", "looks"]),
    ((), (), []),
])
def test_cards_only_for_what_the_site_has(tmp_path, layers, sections, expected):
    page, _ = _write(tmp_path, {}, _manifest(*layers, sections=sections))
    cards = [a["href"] for t, a in page.having("card") if t == "a"]
    views = [{"looks": "3d"}.get(x, x) for x in expected]
    assert cards == [f"map.html?view={v}&lang=it" for v in views]


def test_buttons_for_the_views_of_the_site(tmp_path):
    def buttons(*layers, sections=()):
        page, _ = _write(tmp_path, {}, _manifest(*layers, sections=sections))
        return [a["href"] for _t, a in page.having("button")]

    assert buttons("ortho", "model") == ["map.html?view=plan&lang=it", "map.html?view=3d&lang=it"]
    assert buttons("model") == ["map.html?view=3d&lang=it"]
    assert buttons(sections=("A",)) == ["map.html?view=sections&lang=it"]
    assert buttons() == ["map.html?lang=it"]


def test_surveys_dates_labels_and_lines(tmp_path):
    manifest = _manifest("ortho")
    manifest["chunks"] = [{"id": "1", "label": "Senza data", "layers": []},
                          {"id": "2", "label": "Dopo", "date": "2024-05-12", "layers": []},
                          {"id": "3", "label": "Prima", "date": "2018-03-01", "layers": []}]
    page, notes = _write(tmp_path, {"surveys": {"Prima": _both("Prima dei lavori"), "Altro": _both("Perso")}}, manifest)
    assert re.search(r"1 marzo 2018 Prima Prima dei lavori 12 maggio 2024 Dopo Senza data", page.text)
    assert [a["datetime"] for t, a in page.tags if t == "time"] == ["2018-03-01", "2024-05-12"]
    assert len(notes) == 1 and "Altro" in notes[0]
    # the id of the manifest is a position, not the key of the chunk: never taken for it
    page, notes = _write(tmp_path, {"surveys": {"2": _both("Riga")}}, manifest)
    assert "Riga" not in page.text and len(notes) == 1
    for chunk, key in zip(manifest["chunks"], (2, 0, 1)):
        chunk["key"] = key
    page, notes = _write(tmp_path, {"surveys": {"2": _both("Riga")}}, manifest)
    assert "Senza data Riga" in page.text and notes == []


def test_initials_without_photo(tmp_path):
    images = tmp_path / "images"
    page, _ = _write(tmp_path, {"people": [
        {"name": "Nome Cognome", "role": _both("Restauro"), "institution": "Ente"},
        {"name": "élodie de la cognome"}, {"name": "Nome"},
        {"name": "Con Foto", "photo": _image(images / "f.jpg")}]}, images=images)
    assert re.search(r"NC Nome Cognome Restauro Ente ÉC élodie de la cognome N Nome Con Foto", page.text)
    assert page.images == ["page/person-4.jpg"]
    assert all(a.get("aria-hidden") == "true" for _t, a in page.having("initials"))


def test_thirty_people(tmp_path):
    page, _ = _write(tmp_path, {"people": [{"name": f"Nome Cognome{n}"} for n in range(30)]})
    assert len(page.having("person")) == 30


def test_reconstruction_caption(tmp_path):
    images = tmp_path / "images"
    hero = _image(images / "h.jpg")
    caption = "un'ipotesi ricostruttiva"
    page, _ = _write(tmp_path, {"hero": hero, "hero_is_reconstruction": True}, images=images)
    assert caption in page.text and page.images == ["page/hero.jpg"]
    assert "reconstruction" in _Page(tmp_path / "site" / "en.html").text
    page, _ = _write(tmp_path, {"hero": hero}, images=images)
    assert caption not in page.text
    page, _ = _write(tmp_path, {"hero": "gone.jpg", "hero_is_reconstruction": True}, images=images)
    assert caption not in page.text  # nothing to caption


def test_licence_of_the_site_when_none_is_typed(tmp_path):
    manifest = _manifest("ortho", licence={"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"})
    page, _ = _write(tmp_path, {}, manifest)
    assert "CC-BY-4.0" in page.text and "https://creativecommons.org/licenses/by/4.0/" in page.links
    page, _ = _write(tmp_path, {"licence": {"it": "Tutti i diritti riservati"}}, manifest)
    assert "CC-BY-4.0" not in page.text and "Tutti i diritti riservati" in page.text
    page, _ = _write(tmp_path, {}, _manifest("ortho", licence={"spdx": "X", "url": "javascript:alert(1)"}))
    assert "X" in page.text and "javascript" not in page.source
    page, _ = _write(tmp_path, {})
    assert "Licenza" not in page.text


# ---------------------------------------------------------------------------------------------- languages
def test_second_language_and_fallback(tmp_path):
    content = {"title": {"it": "La torre", "en": "The tower"}, "description": {"it": "Solo italiano"},
               "people": [{"name": "Nome Cognome", "role": {"it": "Restauro"}}]}
    page, _ = _write(tmp_path, content)
    other = _Page(tmp_path / "site" / "en.html")
    assert page.tags[0] == ("html", {"lang": "it"}) and other.tags[0] == ("html", {"lang": "en"})
    assert "La torre" in page.text and "The tower" in other.text and "La torre" not in other.text
    assert "Solo italiano" in other.text and "Explore" in other.text
    assert [t for t, a in other.tags if a.get("lang") == "it" and t != "a"] == ["div", "span"]
    assert not [t for t, a in page.tags if a.get("lang") and t not in ("a", "html")]
    assert "en.html" in page.links and "index.html" in other.links
    assert "map.html?view=plan&lang=en" in other.links
    # the first language of the manifest is the index
    page, _ = _write(tmp_path, content, _manifest("ortho", languages=("en", "it")))
    assert page.tags[0] == ("html", {"lang": "en"})
    assert (tmp_path / "site" / "it.html").exists() and not (tmp_path / "site" / "en.html").exists()


def test_one_language_only(tmp_path):
    page, _ = _write(tmp_path, {"title": {"en": "The tower"}}, _manifest("ortho", languages=("it",)))
    assert "The tower" in page.text
    assert [p.name for p in (tmp_path / "site").glob("*.html")] == ["index.html"]
    assert not [x for x in page.links if x in ("index.html", "en.html", "it.html")]


# ---------------------------------------------------------------------------------------------- colours, policy
def _contrast(a: str, b: str) -> float:
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("background", ["#ffffff", "#fbfaf7"])
@pytest.mark.parametrize("accent", ["#ffff00", "#ffffff", "#00ff88", "#9a4a1c", "#000000", "#767676"])
def test_accent_contrast(background, accent):
    colour, text = accent_on(background, accent)
    assert re.fullmatch(r"#[0-9a-f]{6}", colour) and text in ("#000000", "#ffffff")
    assert _contrast(colour, background) >= 4.5 and _contrast(colour, text) >= 4.5
    if _contrast(accent, background) >= 4.5:
        assert colour == accent


def test_colours_of_the_page(tmp_path):
    _write(tmp_path, {"accent": "#FFFF00", "theme": "light"})
    css = (tmp_path / "site" / "page" / "colours.css").read_text(encoding="utf-8")
    accent = re.search(r"--accent: (#[0-9a-f]{6})", css).group(1)
    assert accent != "#ffff00" and _contrast(accent, "#ffffff") >= 4.5 and "--paper: #ffffff" in css
    _write(tmp_path, {"theme": "warm"})
    assert "--paper: #fbfaf7" in (tmp_path / "site" / "page" / "colours.css").read_text(encoding="utf-8")


def test_no_script_and_csp(tmp_path):
    images = tmp_path / "images"
    _write(tmp_path, {"hero": _image(images / "h.jpg"), "logo": _image(images / "l.png")}, images=images)
    for name in ("index.html", "en.html"):
        page = _Page(tmp_path / "site" / name)
        metas = {a.get("http-equiv") or a.get("name"): a.get("content") for t, a in page.tags if t == "meta"}
        assert metas["Content-Security-Policy"] == ("default-src 'none'; img-src 'self'; style-src 'self'; "
                                                    "base-uri 'none'; form-action 'none'")
        assert metas["referrer"] == "no-referrer"
        assert not [t for t, _a in page.tags if t in ("script", "style", "iframe", "form", "base", "object")]
        assert not [k for _t, a in page.tags for k in a if k.startswith("on") or k == "style"]
        files = [a["href"] for t, a in page.tags if t == "link"] + page.images
        assert "app/page.css" in files and "page/colours.css" in files
        assert all((tmp_path / "site" / f).is_file() for f in files)
    css = (tmp_path / "site" / "app" / "page.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css


def test_the_viewer_alone_does_not_carry_the_style_of_the_page(tmp_path):
    from pyarchinit_photogrammetry.io import site

    site._copy_viewer(tmp_path, "Scavo", "it")
    assert (tmp_path / "app" / "style.css").exists() and not (tmp_path / "app" / "page.css").exists()


# ---------------------------------------------------------------------------------------------- images
def test_svg_refused_by_name(tmp_path):
    doc = _document(tmp_path / "p")
    svg = tmp_path / "marchio.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    with pytest.raises(ValueError, match=r"marchio\.svg.*PNG"):
        add_image(doc, svg)
    hidden = tmp_path / "marchio.png"
    shutil.copy(svg, hidden)
    with pytest.raises(ValueError, match=r"marchio\.png.*PNG"):
        add_image(doc, hidden)
    broken = tmp_path / "rotta.jpg"
    broken.write_bytes(b"\xff\xd8\xff\xe0 no")
    with pytest.raises(ValueError, match=r"rotta\.jpg"):
        add_image(doc, broken)
    with pytest.raises(ValueError, match=r"assente\.jpg"):
        add_image(doc, tmp_path / "assente.jpg")
    other = tmp_path / "scansione.tif"
    Image.new("RGB", (8, 8)).save(other)
    with pytest.raises(ValueError, match=r"scansione\.tif.*JPEG, PNG"):
        add_image(doc, other)
    folder = image_folder(doc)
    assert not folder.exists() or not list(folder.iterdir())


def _gps(path: Path) -> Path:
    exif = Image.Exif()
    exif[0x013B] = "Nome Finto"
    exif[0x8825] = {1: "N", 2: (41.0, 53.0, 0.0), 3: "E", 4: (12.0, 29.0, 0.0)}
    Image.new("RGB", (300, 200), (90, 120, 60)).save(path, "JPEG", exif=exif.tobytes())
    assert b"Nome Finto" in path.read_bytes() and Image.open(path).getexif().get_ifd(0x8825)
    return path


def _no_metadata(path: Path) -> None:
    raw = path.read_bytes()
    with Image.open(path) as im:
        assert not im.getexif() and not im.getexif().get_ifd(0x8825) and "icc_profile" not in im.info
    assert b"Exif" not in raw and b"Nome Finto" not in raw


def test_image_without_exif(tmp_path):
    doc = _document(tmp_path / "p")
    name = add_image(doc, _gps(tmp_path / "Nome Cognome.jpg"))
    assert name == Path(name).name and "Nome" not in name
    _no_metadata(image_folder(doc) / name)
    assert add_image(doc, tmp_path / "Nome Cognome.jpg") != name  # a copy of its own: one can go without the other
    # a file put in the folder by hand is cleaned as well
    images = tmp_path / "images"
    images.mkdir()
    _gps(images / "a.jpg")
    _write(tmp_path, {"hero": "a.jpg"}, images=images)
    _no_metadata(tmp_path / "site" / "page" / "hero.jpg")


def test_image_needs_a_saved_project(tmp_path):
    import pyarchinit_photogrammetry as ppg

    with pytest.raises(ValueError, match="save the project"):
        add_image(ppg.Document(), _gps(tmp_path / "a.jpg"))


def test_images_follow_a_project_that_moves(tmp_path):
    import pyarchinit_photogrammetry as ppg

    doc = _document(tmp_path / "a")
    page = normalise({"enabled": True, "hero": add_image(doc, _gps(tmp_path / "a.jpg"))})
    doc.meta[site_page.KEY] = page
    doc.save()
    shutil.move(tmp_path / "a", tmp_path / "b")
    moved = ppg.Document.open(tmp_path / "b" / "progetto.ppg")
    assert str(tmp_path) not in json.dumps(moved.meta[site_page.KEY])
    drawn, notes = _write(tmp_path, moved.meta[site_page.KEY], images=image_folder(moved))
    assert drawn.images == ["page/hero.jpg"] and notes == []


def test_missing_image_noted(tmp_path):
    images = tmp_path / "images"
    (images / "x").mkdir(parents=True)
    (images / "rotta.jpg").write_bytes(b"no")
    page, notes = _write(tmp_path, {
        "hero": "persa.jpg", "logo": "rotta.jpg", "cards": {"plan": "persa2.jpg"},
        "people": [{"name": "Nome Cognome", "photo": "persa3.jpg"}],
        "logos": [{"image": "persa4.png", "name": "Ente"}, {"image": "persa5.png"}]}, images=images)
    assert page.images == [] and "NC" in page.text and "Ente" in page.text and "La mappa" in page.text
    assert len(notes) == 6  # once each, not once a language
    for name in ("persa.jpg", "rotta.jpg", "persa2.jpg", "persa3.jpg", "persa4.png", "persa5.png"):
        assert sum(name in n for n in notes) == 1
    assert not any(str(tmp_path) in n for n in notes)


def test_images_of_a_page_written_before_are_gone(tmp_path):
    images = tmp_path / "images"
    _write(tmp_path, {"people": [{"name": "Nome Cognome", "photo": _image(images / "f.jpg")}]}, images=images)
    assert (tmp_path / "site" / "page" / "person-1.jpg").exists()
    _write(tmp_path, {}, images=images)
    assert [p.name for p in (tmp_path / "site" / "page").glob("person*")] == []


def test_names_public():
    assert names_public({}) == {"people": [], "photos": 0, "contacts": False}
    page = {"people": [{"name": "Nome Cognome", "photo": "a.jpg"}, {"name": "Altro Nome"},
                       {"name": " ", "photo": "b.jpg"}],
            "contacts": {"en": "nome@ente.example"}}
    assert names_public(page) == {"people": ["Nome Cognome", "Altro Nome"], "photos": 1, "contacts": True}


# ---------------------------------------------------------------------------------------------- first review
def test_a_link_in_the_folder_of_the_images_is_not_followed(tmp_path):
    secret, images = tmp_path / "altrove", tmp_path / "images"
    images.mkdir()
    _image(secret / "privata.jpg")
    for name, target in (("a.jpg", secret / "privata.jpg"), ("b.jpg", images / "vera.jpg")):
        try:
            (images / name).symlink_to(target)
        except OSError:
            pytest.skip("no symbolic links here")
    _image(images / "vera.jpg")
    page, notes = _write(tmp_path, {"hero": "a.jpg", "logo": "b.jpg"}, images=images)
    assert page.images == [] and not list((tmp_path / "site" / "page").glob("*.jpg"))
    assert len(notes) == 2 and "a.jpg" in notes[0] and "b.jpg" in notes[1]
    assert not any("privata" in n or "altrove" in n for n in notes)
    doc = _document(tmp_path / "p")  # chosen by the user: what the link leads to is copied
    assert not (image_folder(doc) / add_image(doc, images / "a.jpg")).is_symlink()
    linked = tmp_path / "linked"  # a whole folder behind a link is still the folder of the project
    linked.symlink_to(images, target_is_directory=True)
    page, notes = _write(tmp_path, {"hero": "vera.jpg"}, images=linked)
    assert page.images == ["page/hero.jpg"] and notes == []


def test_the_budget_of_a_site_without_a_page_does_not_count_its_style():
    from pyarchinit_photogrammetry.io import site

    css = (site.VIEWER / "app" / "page.css").stat().st_size
    assert css > 0 and site._viewer_size() == site._size(site.VIEWER) - css


@pytest.mark.parametrize("page", [
    {"people": [{"name": "Nome Cognome", "link": "mailto:nome@ente.example"}]},
    {"logos": [{"name": "Ente", "link": "mailto:info@ente.example"}]},
    {"description": {"it": "Scrivere a nome@ente.example."}}, {"citation": {"en": "N. C., nome@ente.example"}},
    {"people": [{"name": "Nome Cognome", "role": {"it": "Restauro, nome@ente.example"}}]},
    {"people": [{"name": "Nome Cognome", "institution": "nome@ente.example"}]},
    {"logos": [{"name": "info@ente.example"}]}, {"surveys": {"1": {"it": "nome@ente.example"}}}])
def test_contacts_published_elsewhere(page):
    assert names_public(page)["contacts"] is True


def test_contacts_not_published():
    assert names_public({
        "people": [{"name": "", "link": "mailto:nome@ente.example"},
                   {"name": "Nome", "link": "https://ente.example/@nome"}],
        "logos": [{"link": "mailto:info@ente.example"}], "title": {"it": "Torre @ prova"}})["contacts"] is False


def test_brackets_of_an_address(tmp_path):
    page, _ = _write(tmp_path, {"contacts": _both(
        "https://e.example/Tower_(castle) (https://e.example/a), "
        "(vedi https://e.example/T_(c)). https://e.example/b.")})
    assert [x for x in page.links if x.startswith("https:")] == [
        "https://e.example/Tower_(castle)", "https://e.example/a", "https://e.example/T_(c)", "https://e.example/b"]


@pytest.mark.parametrize("before", ["<", "\u00ab", "\u201c", "\u2018", "|"])
def test_a_path_after_a_mark_is_cut(before):
    from pyarchinit_photogrammetry.io.site import _scrub

    for path in ("/Users/nome/rilievi/nota.txt", r"C:\dati\nota.txt"):
        assert _scrub(f"vedi {before}{path}", []) == "nota.txt"


def test_a_link_with_a_private_folder_is_left_out(tmp_path):
    project = tmp_path / "Lavoro mio"
    images = project / "p.ppg.files" / "site_page"
    images.mkdir(parents=True)
    links = [f"https://e.example/?f={str(project).replace(' ', '%20')}/a",
             f"https://e.example{Path.home().as_posix()}/a"]
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": x} for x in links],
                                    "logos": [{"name": "Ente", "link": links[0]}]}, images=images)
    assert not [x for x in page.links if x.startswith("https:")]
    assert len(notes) == 3 and all("link" in n for n in notes) and not any("Lavoro" in n for n in notes)


def test_the_note_of_an_unmatched_survey_holds_no_path(tmp_path):
    _, notes = _write(tmp_path, {"surveys": {f"{Path.home()}/rilievi/Saggio 9": _both("Riga")}})
    assert len(notes) == 1 and "Saggio 9" in notes[0] and str(Path.home()) not in notes[0]


def test_notes_count_the_people_as_the_user_sees_them(tmp_path):
    _, notes = _write(tmp_path, {"people": [
        {"name": "Nome Cognome"}, {"name": " ", "photo": "x.jpg", "link": "http://no.example"},
        {"name": "Altro Nome", "photo": "persa.jpg", "link": "http://no.example"}]})
    assert len(notes) == 2 and all("person 3" in n for n in notes)


@pytest.mark.parametrize("text", ["a" * 200_000, "a@" * 100_000, "(" * 100_000 + ")" * 100_000])
def test_a_very_long_word_is_quick(text):
    import time

    start = time.perf_counter()
    site_page._linked(text)
    site_page._linked("https://e.example/" + text)
    assert time.perf_counter() - start < 3


def test_dates_for_a_reader(tmp_path):
    manifest = _manifest("ortho")
    manifest["chunks"] = [{"label": "A", "date": "2018-03-01"}, {"label": "B", "date": "2024-12-25"},
                          {"label": "C", "date": "2024-13-45"}, {"label": "D", "date": "estate 2025"}]
    page, _ = _write(tmp_path, {}, manifest)
    other = _Page(tmp_path / "site" / "en.html")
    assert "1 marzo 2018 A 25 dicembre 2024 B 2024-13-45 C estate 2025 D" in page.text
    assert "1 March 2018 A 25 December 2024 B 2024-13-45 C estate 2025 D" in other.text
    assert [a["datetime"] for t, a in page.tags if t == "time"] == ["2018-03-01", "2024-12-25"]  # valid dates only


def test_surveys_drawn_only_with_a_date_or_a_line(tmp_path):
    manifest = _manifest("ortho")
    del manifest["chunks"][0]["date"]
    page, _ = _write(tmp_path, {}, manifest)
    assert "surveys" not in page.ids() and "#surveys" not in page.links and "Saggio 1" not in page.text
    page, _ = _write(tmp_path, {"surveys": {"Saggio 1": _both("Riga")}}, manifest)
    assert "surveys" in page.ids() and "#surveys" in page.links and "Saggio 1 Riga" in page.text


def test_a_card_without_a_picture_beside_others(tmp_path):
    images = tmp_path / "images"
    manifest = _manifest("ortho", "model", sections=("A",))
    page, _ = _write(tmp_path, {"cards": {"plan": _image(images / "a.jpg"), "3d": "persa.jpg"}}, manifest, images)
    assert len(page.having("card")) == 3 and len(page.having("blank")) == 2
    page, _ = _write(tmp_path, {}, manifest)
    assert page.having("blank") == []


# ------------------------------------------------------------------------------- the folders of this computer, whole
@pytest.mark.parametrize("text", ["https://e.example/tmpl/scheda?id=3", "https://e.example/tmp.html/a",
                                  "https://e.example/tmp-2/a", "il gruppo /tmp2024"])
def test_a_name_that_only_begins_as_a_private_folder_stays(text, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    assert site._scrub(text, ["/tmp"]) == text
    monkeypatch.setattr(site, "_private_roots", lambda *a: ["/tmp"])
    if text.startswith("https:"):
        page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}]})
        assert text in page.links and notes == []


@pytest.mark.parametrize("text", ["vedi /srv/scavo", "vedi /srv/scavo.", "(/srv/scavo)", r"/srv/scavo\nota",
                                  "https://e.example/srv/scavo/a", "https://e.example/srv/scavo?a=1",
                                  "https://e.example/srv/scavo%20b", "/srv/scavo2 e /srv/scavo"])
def test_a_private_folder_is_found_whatever_follows_it(text, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    assert site._scrub(text, ["/srv/scavo"]) != text
    monkeypatch.setattr(site, "_private_roots", lambda *a: ["/srv/scavo"])
    if text.startswith("https:"):
        page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}]})
        assert text not in page.links and len(notes) == 1


HOME = "C:\\Users\\Nome Utente"  # of a computer with Windows, given: not that of who runs the test


@pytest.mark.parametrize("text", [
    "https://e.example/C:/Users/Nome%20Utente/a", "https://e.example/c:/users/nome%20utente/a",
    "https://e.example/?f=C:%5CUsers%5CNome%20Utente%5Ca", "https://e.example/?f=C%3A%5cUsers%5cNome%20Utente%5ca",
    "https://e.example/C%3A%2FUsers%2FNome%20Utente%2Fa", "https://e.example/C%3A//Users//Nome%20Utente/a",
    "https://e.exampleC:/Users/Nome%20Utente/a", "https://e.example/?f=C%253A%255CUsers%255CNome%2520Utente%255Ca"])
def test_a_folder_of_windows_is_found_in_a_link(text, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    monkeypatch.setattr(site, "_private_roots", lambda *a: [HOME])
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}], "contacts": _both(text),
                                    "description": _both(f"Vedi {text}")})
    assert not [x for x in page.links if x.startswith("https:")] and len(notes) == 1
    for shown in (page.source.lower(), notes[0].lower()):
        assert "users" not in shown and "utente" not in shown


@pytest.mark.parametrize("text", [
    r"in C:\Users\Nome Utente\a", "in C:/Users/Nome Utente/a", r"in c:\users\NOME UTENTE\a", "(C:/Users/Nome Utente)",
    r"xC:\Users\Nome Utente\a", "/C:/Users/Nome Utente/a", r"C:\\Users\\Nome Utente\\a"])
def test_a_folder_of_windows_is_cut_from_a_text(text):
    from pyarchinit_photogrammetry.io.site import _scrub

    assert "users" not in _scrub(text, [HOME]).lower()


@pytest.mark.parametrize("text", ["https://e.example/D:/dati2/a", "https://e.example/Users/a",
                                  "https://e.example/dati/a", "https://e.example/a?b=%20c"])
def test_another_address_stays_on_windows_too(text, tmp_path, monkeypatch):
    """A project in the root of a drive makes ``S:\\`` private: not the ``s:/`` of ``https://``."""
    from pyarchinit_photogrammetry.io import site

    monkeypatch.setattr(site, "_private_roots", lambda *a: [HOME, "S:\\", r"D:\dati", r"\\nas\scavi"])
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}], "contacts": _both(text)})
    assert page.links.count(text) == 2 and notes == []
    assert site._scrub("S:/a/nota.txt", ["S:\\"]) == "nota.txt"


@pytest.mark.parametrize("text", [
    "https://e.example/C:/Users/someone/a", "https://e.example/C:/Users/NOMEUT~1/a",
    "https://e.example/?f=C%3A%5CUsers%5CNome+Utente%5Ca", "https://e.example/?f=%2FUsers%2Faltro%2Fa"])
def test_a_link_with_a_folder_of_any_computer_is_left_out(text, tmp_path, monkeypatch):
    """Not only those of this one: as in the texts."""
    from pyarchinit_photogrammetry.io import site

    monkeypatch.setattr(site, "_private_roots", lambda *a: [])
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}],
                                    "logos": [{"name": "Ente", "link": text}]})
    assert not [x for x in page.links if x.startswith("https:")] and len(notes) == 2
    assert not any(word in n for n in notes for word in ("Users", "someone", "altro", "Utente"))


@pytest.mark.parametrize("text", [
    "https://e.example/Users/a", "https://e.example/home/", "https://e.example/~nome/a", "https://e.example/D:/dati2/a",
    "https://it.wikipedia.org/wiki/L'Aquila", "https://doi.org/10.1000/xyz(2020)1:2",
    "https://orcid.org/0000-0000-0000-0000",
    "https://web.archive.org/web/20200101000000/https://e.example/a",
    "https://www.openstreetmap.org/?mlat=41.9&mlon=12.5#map=17/41.9/12.5",
    "https://maps.example/maps/@41.9,12.5,17z/data=!3m1!1e3", "mailto:nome@ente.example?subject=Scavo%3A%20foto"])
def test_links_that_only_look_like_a_folder_stay(text, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    monkeypatch.setattr(site, "_private_roots", lambda *a: [HOME, r"D:\dati", "/Users/nome"])
    page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}],
                                    "logos": [{"name": "Ente", "link": text}]})
    assert page.links.count(text) == 2 and notes == []


def test_a_space_written_as_a_plus():
    from pyarchinit_photogrammetry.io.site import _scrub

    for text in ("vedi https://e.example/?f=C%3A%5CUsers%5CNome+Utente%5Ca", "xC:/Users/Nome+Utente/a"):
        assert _scrub(text, [HOME]) == "a"
    assert _scrub(r"xD:\a+b\nota.txt", [r"D:\a+b"]) == "nota.txt"
    for text in ("muro A + muro B", "1+1, US 12/13", "https://e.example/?q=torre+muro"):
        assert _scrub(text, [HOME, r"D:\a+b"]) == text


def test_a_root_that_ends_with_its_separator():
    from pyarchinit_photogrammetry.io.site import _scrub

    assert _scrub("vedi Z:\\dati\\nota.txt", ["Z:\\"]) == "nota.txt"
    assert _scrub("su //server/dati/nota.txt", ["//server/"]) == "nota.txt"


def test_a_project_in_the_root_of_the_disk_is_no_private_folder():
    roots = site_page._roots(Path("/progetto.ppg.files/site_page"))
    assert "/" not in roots and all(len(r) > 1 for r in roots)


def test_a_page_without_a_logo_has_an_icon_of_its_own(tmp_path):
    """A browser asks the host for ``favicon.ico`` when a page names no icon, and its policy stops ``data:`` ones."""
    def icon(page):
        return next(a["href"] for t, a in page.tags if t == "link" and a["rel"] == "icon")

    page, _ = _write(tmp_path, {"accent": "#204060"})
    with Image.open(tmp_path / "site" / icon(page)) as im:
        assert im.convert("RGB").getpixel((5, 5)) == (0x20, 0x40, 0x60)
    page, _ = _write(tmp_path, {"logo": _image(tmp_path / "images" / "l.png")})
    assert icon(page) == "page/logo.jpg" and not (tmp_path / "site" / "page" / "icon.png").exists()


@pytest.mark.parametrize("text", ["/srv/scavi_2025/foto/x.tif", "vedi /srv/scavi2/a.tif", "(/srv/scavi-b/a.tif)",
                                  r"/srv/scavi2\a.tif", "https://e.example/a e /srv/scavi2/a.tif"])
def test_a_folder_beside_a_private_one_is_cut_too(text):
    from pyarchinit_photogrammetry.io.site import _scrub

    assert "srv" not in _scrub(text, ["/srv/scavi"])


@pytest.mark.parametrize("text", ["https://e.example/srv/scavi2/a", "https://e.example/?p=/srv/scavi2/a",
                                  "dati/srv/scavi2/a", "il gruppo /srv/scavi2 intero"])
def test_a_longer_name_in_a_web_address_stays(text, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    assert site._scrub(text, ["/srv/scavi"]) == text
    monkeypatch.setattr(site, "_private_roots", lambda *a: ["/srv/scavi"])
    if text.startswith("https:"):
        page, notes = _write(tmp_path, {"people": [{"name": "Nome Cognome", "link": text}], "contacts": _both(text)})
        assert page.links.count(text) == 2 and notes == []


def test_the_date_typed_for_a_survey(tmp_path):
    manifest = _manifest("ortho")
    manifest["chunks"] = [{"id": str(n), "key": n, "label": f"S{n}", "date": "2020-01-01", "layers": []}
                          for n in range(1, 8)]
    typed = {"1": "2018", "2": "2019-05", "3": "2017-03-01", "4": "2019-13", "5": "maggio 2018", "6": "0000"}
    page, notes = _write(tmp_path, {"surveys": {k: {"date": v, "it": f"R{k}"} for k, v in typed.items()}}, manifest)
    assert [(a["datetime"]) for t, a in page.tags if t == "time"] == [
        "2017-03-01", "2018", "2019-05", "2020-01-01"]  # the last is of 7: nothing typed
    assert "1 marzo 2017 S3 R3 2018 S1 R1 maggio 2019 S2 R2 1 gennaio 2020 S7 S4 R4 S5 R5 S6 R6" in page.text
    public = site_page.published(tmp_path / "site")["dates"]
    assert public == 4 and public + len(notes) == len(manifest["chunks"])  # shown, or told that it is left out
    assert "maggio 2018" not in page.text and len(notes) == 3 and all("date" in n for n in notes)
    assert not any("maggio" in n for n in notes) and "'4'" in notes[0]
    english = (tmp_path / "site" / "en.html").read_text(encoding="utf-8")
    assert '<time datetime="2019-05">May 2019</time>' in english
    del manifest["chunks"][0]["date"]  # a date typed is enough to draw the survey
    page, notes = _write(tmp_path, {"surveys": {"1": {"date": " 2018 "}}},
                         {**manifest, "chunks": manifest["chunks"][:1]})
    assert "I rilievi 2018 S1" in page.text and notes == []


def test_normalise_keeps_that_the_user_turned_it_off():
    assert normalise(None)["turned_off"] is False and normalise({"turned_off": "x"})["turned_off"] is False
    data = normalise({"enabled": False, "turned_off": True})
    assert data["turned_off"] is True and normalise(json.loads(json.dumps(data))) == data
    assert normalise({"enabled": True, "turned_off": True})["turned_off"] is False


def test_normalise_keeps_the_date_of_a_survey_only_when_typed():
    data = normalise({"surveys": {"1": {"it": "a", "date": "2018-05"}, "2": {"it": "b"}, "3": {"date": 2018},
                                  "4": {"date": None}}})
    assert data["surveys"] == {"1": {"it": "a", "en": "", "date": "2018-05"}, "2": {"it": "b", "en": ""},
                               "3": {"it": "", "en": "", "date": "2018"}, "4": {"it": "", "en": ""}}
    assert normalise(json.loads(json.dumps(data))) == data


def test_a_date_cleared_by_the_user_stays_cleared(tmp_path):
    """An empty date kept for a survey is the choice of showing none: that of the site does not come back."""
    data = normalise({"surveys": {"1": {"it": "a", "date": ""}, "2": {"it": "b"}}})
    assert data["surveys"]["1"] == {"it": "a", "en": "", "date": ""} and "date" not in data["surveys"]["2"]
    manifest = _manifest("ortho")
    manifest["chunks"] = [{"key": n, "label": f"S{n}", "date": "2020-01-01", "layers": []} for n in (1, 2)]
    page, notes = _write(tmp_path, {"surveys": data["surveys"]}, manifest)
    assert "1 gennaio 2020 S2 b S1 a" in page.text and page.text.count("gennaio") == 1 and notes == []


def test_unused_images_go_only_those_of_the_page(tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.io.site_page import remove_unused

    doc = ppg.Document()
    doc.save(tmp_path / "p.ppg")
    src = tmp_path / "a.png"
    _image(src)
    used, person, gone = (add_image(doc, src) for _ in range(3))
    folder = image_folder(doc)
    (folder / "appunti.txt").write_text("miei")
    (folder / "foto.jpg").write_bytes(b"mia")
    page = normalise({"enabled": False, "cards": {"plan": used}, "people": [{"name": "", "photo": person}]})
    remove_unused(doc, page)
    assert {f.name for f in folder.iterdir()} == {used, person, "appunti.txt", "foto.jpg"} and gone


def test_an_image_that_cannot_be_deleted_does_not_stop_the_others(tmp_path, monkeypatch, caplog):
    doc = _document(tmp_path)
    names = sorted(add_image(doc, _gps(tmp_path / "a.jpg")) for _ in range(3))
    real = Path.unlink

    def unlink(self, *a, **k):
        if self.name == names[0]:
            raise PermissionError(13, "in use", str(self))
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", unlink)
    site_page.remove_unused(doc, normalise({}))
    assert [f.name for f in image_folder(doc).iterdir()] == names[:1] and names[0] in caplog.text
