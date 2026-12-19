"""The window *Pagina iniziale* of the pane *Pubblica sul web*: the page that presents a site filled in by hand. Every
name is invented."""
from __future__ import annotations

import http.client
import os
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

import pyarchinit_photogrammetry as ppg  # noqa: E402
from pyarchinit_photogrammetry.gui import i18n  # noqa: E402
from pyarchinit_photogrammetry.io import site_page  # noqa: E402

KEY = site_page.KEY


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def doc(tmp_path):
    """A saved project with two chunks, the first with its date."""
    d = ppg.Document()
    d.add_chunk("Saggio 1").meta["date"] = "2024-05-12"
    d.add_chunk("Saggio 2")
    (tmp_path / "progetto").mkdir()
    d.save(tmp_path / "progetto" / "scavo.ppg")
    return d


@pytest.fixture
def said(monkeypatch):
    """What the messages of the window say; the browser not opened."""
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    out: list = []
    monkeypatch.setattr(D, "message", lambda parent, kind, title, text, *a, **k: out.append(i18n.engine(text)))
    monkeypatch.setattr(D.QDesktopServices, "openUrl", lambda url: out.append(url.toString()) or True)
    return out


@pytest.fixture
def make(qapp, said):
    """Dialogs, closed and deleted at the end."""
    from PySide6.QtCore import QEvent

    from pyarchinit_photogrammetry.gui.site_page_dialog import SitePageDialog

    made = []

    def build(document, languages=("it", "en"), **kw):
        dlg = SitePageDialog(document, {"languages": list(languages), "chunks": ["0", "1"], "products": []}, **kw)
        made.append(dlg)
        dlg.show()
        qapp.processEvents()
        return dlg

    yield build
    for dlg in made:
        dlg.reject()
        dlg.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def _png(path: Path, colour=(90, 120, 40), size=(80, 60)) -> Path:
    Image.new("RGB", size, colour).save(path)
    return path


def _tree(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


def _full(doc, tmp_path) -> dict:
    """A page with something in every field."""
    def image(n):
        return site_page.add_image(doc, _png(tmp_path / f"i{n}.png", (n * 20, 90, 90)))

    def both(text):
        return {"it": f"{text} it", "en": f"{text} en"}

    return site_page.normalise({
        "enabled": True, **{k: both(k) for k in site_page.TEXTS}, "accent": "#1f6f5c", "theme": "light",
        "description": {"it": "Uno\n\nDue\u00a0tre", "en": ""},
        "hero": image(1), "hero_is_reconstruction": True, "logo": image(2),
        "people": [{"name": f"Persona {c}", "role": both("ruolo"), "institution": "Ente", "photo": image(3),
                    "link": "https://ente.example"} for c in "ABC"],
        "logos": [{"image": image(4), "name": "Ente", "link": "https://ente.example"}],
        "cards": {"plan": image(5), "looks": image(6)},
        "surveys": {"0": {**both("riga"), "date": "2018-03"}, "1": {"it": "x", "en": ""}}})


# ---------------------------------------------------------------------------------------------- what is kept
def test_every_field_comes_back_as_it_was(make, doc, tmp_path):
    page = doc.meta[KEY] = _full(doc, tmp_path)
    dlg = make(doc)
    assert dlg.page() == page
    assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())] == \
        ["Testi", "Immagini e colori", "Rilievi", "Persone", "Loghi e contatti"]
    dlg.accept()
    assert doc.meta[KEY] == page


def test_what_is_typed_goes_in_the_project_with_ok(make, doc, tmp_path):
    dlg = make(doc)
    dlg.texts["title"].edits["it"].setText("Torre di prova")
    dlg.texts["description"].edits["en"].setPlainText("One\ntwo")
    dlg.theme_light.click()
    dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    dlg.hero_reconstruction.click()
    assert KEY not in doc.meta
    dlg.accept()
    page = doc.meta[KEY]
    assert page == site_page.normalise(page) and page["enabled"] is True and page["theme"] == "light"
    assert page["title"] == {"it": "Torre di prova", "en": ""} and page["description"]["en"] == "One\ntwo"
    assert page["hero_is_reconstruction"] and (site_page.image_folder(doc) / page["hero"]).is_file()


def test_cancel_changes_nothing(make, doc, tmp_path):
    doc.meta[KEY] = _full(doc, tmp_path)
    doc.save()
    before, meta = _tree(Path(doc.path).parent), site_page.normalise(doc.meta[KEY])
    dlg = make(doc)
    dlg.texts["title"].edits["it"].setText("Altro")
    dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    dlg.people.add()
    dlg.preview()
    dlg.reject()
    assert doc.meta[KEY] == meta and _tree(Path(doc.path).parent) == before


def test_ok_without_a_change_makes_no_page(make, doc):
    before = _tree(Path(doc.path).parent)
    dlg = make(doc)
    assert dlg.surveys[0].date.text() == "2024-05-12"  # proposed, not typed
    dlg.accept()
    assert KEY not in doc.meta and _tree(Path(doc.path).parent) == before


def test_one_language_hides_the_other_and_keeps_it(make, doc, tmp_path):
    doc.meta[KEY] = _full(doc, tmp_path)
    dlg = make(doc, languages=("en",))
    assert list(dlg.texts["title"].edits) == ["en"] and not dlg.language_note.isVisible()
    dlg.texts["title"].edits["en"].setText("Tower")
    assert dlg.page()["title"] == {"it": "title it", "en": "Tower"}
    both = make(doc)
    assert both.language_note.isVisible() and "altra lingua" in both.language_note.text()


# ---------------------------------------------------------------------------------------------- the tick
def test_the_page_is_turned_on_by_the_first_text_only(make, doc):
    dlg = make(doc)
    assert not dlg.enabled.isChecked()
    dlg.people.add()  # an empty person is no content yet
    dlg.theme_light.click()
    assert not dlg.enabled.isChecked()
    dlg.people.fields["name"].setText("Nome Cognome")
    assert dlg.enabled.isChecked()
    dlg.enabled.click()  # the user turns it off
    dlg.texts["title"].edits["it"].setText("Torre")
    assert not dlg.enabled.isChecked()
    dlg.accept()
    assert doc.meta[KEY]["enabled"] is False
    again = make(doc)  # off in the project: it was the choice of the user
    again.texts["title"].edits["it"].setText("Torre di prova")
    assert not again.enabled.isChecked()


# ---------------------------------------------------------------------------------------------- images
@pytest.mark.parametrize("lang, words", [("it", "salvalo come PNG"), ("en", "save it as PNG")])
def test_a_refused_image_says_why(make, doc, said, tmp_path, lang, words):
    (tmp_path / "stemma.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    (tmp_path / "rotta.jpg").write_bytes(b"niente")
    try:
        i18n.set_current(lang)
        dlg = make(doc)
        dlg.take(dlg.logo, tmp_path / "stemma.svg")
        assert "stemma.svg" in said[-1] and words in said[-1] and dlg.logo.name == ""
        dlg.take(dlg.logo, tmp_path / "rotta.jpg")
        assert "rotta.jpg" in said[-1] and ("non leggibile" in said[-1]) == (lang == "it")
        assert not dlg.enabled.isChecked()
    finally:
        i18n.set_current("it")


def test_every_message_on_an_image_is_in_italian(doc, tmp_path):
    Image.new("RGB", (9, 9)).save(tmp_path / "a.gif")
    (tmp_path / "b.png").write_bytes(b"x")
    (tmp_path / "c.svg").write_text("<svg/>")
    whole = _png(tmp_path / "d.png", size=(400, 400)).read_bytes()
    (tmp_path / "e.png").write_bytes(whole[:len(whole) // 2])
    for name in ("a.gif", "b.png", "c.svg", "assente.png", "e.png"):
        with pytest.raises(ValueError) as e:
            site_page.add_image(doc, tmp_path / name)
        text = i18n.engine(str(e.value))
        assert text != str(e.value) and name in text and "image" not in text.replace("immagine", ""), text


def test_an_unsaved_project_offers_to_save_before_an_image(make, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    d = ppg.Document()
    asked, answers = [], [None, 0, 0]
    monkeypatch.setattr(D, "choice", lambda parent, kind, title, text, options, **k:
                        asked.append((text, options)) or answers.pop(0))
    monkeypatch.setattr(D.QFileDialog, "getOpenFileName",
                        lambda *a, **k: (str(_png(tmp_path / "a.png")), ""))
    saves = []

    def save():
        saves.append(1)
        if len(saves) > 1:  # the first time the user closes the window of the file
            d.save(tmp_path / "nuovo.ppg")
        return d.path is not None

    dlg = make(d, save=save)
    dlg.texts["title"].edits["it"].setText("Torre")  # texts need no folder
    dlg.hero.b_choose.click()
    assert "salva" in asked[0][0].lower() and not saves and dlg.hero.name == ""  # declined
    dlg.hero.b_choose.click()
    assert saves and dlg.hero.name == ""
    dlg.hero.b_choose.click()
    assert dlg.hero.name and not (d.files_dir / KEY).exists()
    dlg.accept()
    assert (d.files_dir / KEY / d.meta[KEY]["hero"]).is_file() and d.meta[KEY]["title"]["it"] == "Torre"


def test_the_3d_view_is_taken_as_it_is(make, doc):
    frame = np.zeros((60, 80, 3), np.uint8)
    frame[:, :] = (200, 30, 40)
    dlg = make(doc, grab=lambda: frame)
    for image in (dlg.hero, dlg.cards["3d"]):
        assert image.b_view.isEnabled()
        image.b_view.click()
    assert dlg.logo.b_view is None and dlg.people.fields["photo"].b_view is None
    dlg.accept()
    page = doc.meta[KEY]
    for name in (page["hero"], page["cards"]["3d"]):
        with Image.open(site_page.image_folder(doc) / name) as im:
            assert im.size == (80, 60) and abs(im.convert("RGB").getpixel((40, 30))[0] - 200) < 8


def test_without_a_3d_view_the_button_is_off_and_says_why(make, doc):
    dlg = make(doc, grab_why="La vista 3D è vuota.")
    assert not dlg.hero.b_view.isEnabled() and "vuota" in dlg.hero.b_view.toolTip()
    assert all(not c.b_view.isEnabled() for c in dlg.cards.values()) and "vuota" in dlg.view_note.text()


def test_a_view_that_cannot_be_taken_is_said(make, doc, said):
    def grab():
        raise RuntimeError("no frame")

    dlg = make(doc, grab=grab)
    dlg.hero.b_view.click()
    assert "vista 3D" in said[-1] and dlg.hero.name == ""


def test_the_button_is_shown_in_its_colours(make, doc):
    dlg = make(doc)
    dlg.set_accent("#ffee00")  # too light on any background: darkened as on the page
    _paper, accent, text = site_page.shown_colours("warm", "#ffee00")
    assert accent in dlg.sample.styleSheet() and text in dlg.sample.styleSheet()
    assert dlg.page()["accent"] == "#ffee00"


# ---------------------------------------------------------------------------------------------- surveys
def test_dates_are_proposed_once_changed_and_cleared(make, doc):
    dlg = make(doc)
    first, second = dlg.surveys
    assert first.date.text() == "2024-05-12" and second.date.text() == ""
    first.date.setText("")
    second.line.edits["it"].setText("La seconda campagna")
    dlg.accept()
    assert doc.meta[KEY]["surveys"] == {"0": {"it": "", "en": "", "date": ""},
                                        "1": {"it": "La seconda campagna", "en": ""}}
    again = make(doc)
    assert again.surveys[0].date.text() == ""  # cleared: not proposed again
    again.surveys[0].date.setText("2023")
    again.accept()
    assert doc.meta[KEY]["surveys"]["0"]["date"] == "2023"


def test_a_survey_stored_without_a_date_is_left_to_the_one_of_the_site(make, doc, tmp_path):
    stored = {"0": {"it": "Una riga", "en": ""}}
    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": stored}
    dlg = make(doc)
    assert dlg.surveys[0].date.text() == ""
    dlg.theme_warm.click()
    dlg.accept()
    assert doc.meta[KEY]["surveys"] == stored


def test_a_wrong_date_is_marked_while_typing(make, doc):
    dlg = make(doc)
    date = dlg.surveys[0].date
    for text, wrong in (("2024-13", True), ("2024-1", True), ("", False), ("2024", False), ("maggio", True),
                        ("2024-05", False)):
        date.setText(text)
        assert bool(date.property("wrong")) is wrong and dlg.date_note.isHidden() is not wrong, text


def test_a_chunk_added_later_gets_its_date(make, doc, tmp_path):
    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": {"1": {"it": "x", "en": ""}, "9": {"it": "tolto", "en": ""}}}
    dlg = make(doc)
    assert dlg.surveys[0].date.text() == "2024-05-12"
    dlg.accept()
    # the survey of a chunk no longer in the project goes: its key may be given to another one
    assert doc.meta[KEY]["surveys"] == {"0": {"it": "", "en": "", "date": "2024-05-12"}, "1": {"it": "x", "en": ""}}


# ---------------------------------------------------------------------------------------------- people, logos
def test_people_added_moved_and_removed(make, doc):
    dlg = make(doc)
    people = dlg.people
    for name in ("Prima Persona", "Seconda Persona", "Terza Persona"):
        people.b_add.click()
        people.fields["name"].setText(name)
    people.fields["role"].edits["en"].setText("Architect")
    people.b_up.click()
    people.b_up.click()
    assert not people.b_up.isEnabled() and people.b_down.isEnabled()
    assert people.fields["name"].text() == "Terza Persona"  # the one moved stays chosen
    people.list.setCurrentRow(1)
    people.b_remove.click()
    people.b_add.click()  # nothing typed: left out
    dlg.accept()
    assert [(p["name"], p["role"]["en"]) for p in doc.meta[KEY]["people"]] == \
        [("Terza Persona", "Architect"), ("Seconda Persona", "")]


def test_a_link_the_page_cannot_carry_is_marked(make, doc):
    dlg = make(doc)
    dlg.people.add()
    link = dlg.people.fields["link"]
    for text, wrong in (("http://ente.example", True), ("ente.example", True), ("https://ente.example", False),
                        ("mailto:info@ente.example", False), ("", False)):
        link.setText(text)
        assert bool(link.property("wrong")) is wrong and dlg.people.link_note.isHidden() is not wrong


# ---------------------------------------------------------------------------------------------- the preview
def _get(url: str, path: str):
    host = url.split("://")[1].rstrip("/")
    conn = http.client.HTTPConnection(host, timeout=10)
    try:
        conn.request("GET", path)
        r = conn.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    finally:
        conn.close()


def test_the_preview_shows_what_is_in_the_window(make, doc, said, tmp_path):
    doc.meta[KEY] = _full(doc, tmp_path)
    before = _tree(Path(doc.path).parent)
    dlg = make(doc)
    dlg.texts["title"].edits["it"].setText("Titolo provvisorio")
    dlg.take(dlg.logo, _png(tmp_path / "nuovo.png"))
    dlg.b_preview.click()
    url = said[-1]
    assert url.startswith("http://127.0.0.1:")
    status, text = _get(url, "/")
    assert status == 200 and "Titolo provvisorio" in text and "Persona B" in text and 'href="map-it.html' in text
    assert all(_get(url, f"/{n}")[0] == 200 for n in
               ("page/hero.jpg", "page/logo.jpg", "page/person-1.jpg", "map-en.html?lang=en", "en.html"))
    dlg.texts["title"].edits["it"].setText("Titolo cambiato")
    dlg.b_preview.click()
    assert said[-1] == url and "Titolo cambiato" in _get(url, "/")[1]
    assert _tree(Path(doc.path).parent) == before
    folder = dlg.work
    dlg.close()  # the cross of the window
    assert not folder.exists() and not [t for t in threading.enumerate() if t.name == "ppg-site-preview"]
    with pytest.raises(OSError):
        _get(url, "/")


def test_the_preview_says_what_is_left_out(make, doc, tmp_path):
    page = doc.meta[KEY] = _full(doc, tmp_path)
    (site_page.image_folder(doc) / page["hero"]).unlink()
    dlg = make(doc)
    assert "non trovat" in dlg.hero.picture.text()
    dlg.people.list.setCurrentRow(0)
    dlg.people.fields["link"].setText("http://ente.example")
    dlg.b_preview.click()
    note = dlg.note.text()
    assert page["hero"] in note and "immagine grande" in note and "collegamento" in note and "left out" not in note


# ---------------------------------------------------------------------------------------------- in the program
@pytest.fixture
def win(qapp, doc, tmp_path, monkeypatch, said):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    w = MainWindow(doc, autoconnect=False)
    w.resize(1400, 900)
    w.show()
    w.show_web_pane()
    qapp.processEvents()
    yield w
    w.web.close()
    w.setWindowModified(False)
    w.close()


def _answer(monkeypatch, work):
    """The window opened by the pane: ``work`` done in it, then OK or Cancel as it says."""
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    def run(self):
        (self.accept if work(self) else self.reject)()
        return self.result()

    monkeypatch.setattr(D.SitePageDialog, "exec", run)


def test_the_pane_opens_the_window_and_says_what_the_page_has(win, qapp, doc, monkeypatch, tmp_path):
    pane = win.web_pane
    assert pane.b_page.text() == "Pagina iniziale..." and "si apre sulla mappa" in pane.page_line.text()

    def fill(dlg):
        dlg.people.add()
        dlg.people.fields["name"].setText("Nome Cognome")
        dlg.take(dlg.hero, _png(tmp_path / "a.png"))
        dlg.take(dlg.logo, _png(tmp_path / "b.png"))
        return True

    _answer(monkeypatch, fill)
    pane.b_page.click()
    assert "1 persona" in pane.page_line.text() and "con un'immagine" in pane.page_line.text()
    folder = site_page.image_folder(doc)
    assert len(list(folder.iterdir())) == 2
    saved = ppg.Document.open(doc.path).meta[KEY]
    assert saved == doc.meta[KEY]  # kept with the project, as its images are

    def take_off(dlg):
        dlg.hero.b_remove.click()
        dlg.people.b_remove.click()
        return True

    (folder / "appunti.txt").write_text("miei")
    _answer(monkeypatch, take_off)
    pane.b_page.click()
    assert {f.name for f in folder.iterdir()} == {doc.meta[KEY]["logo"], "appunti.txt"}
    assert "nessuna persona" in pane.page_line.text() and "senza immagine" in pane.page_line.text()


def test_images_stay_until_the_project_is_saved(win, doc, monkeypatch, tmp_path):
    """Taken off in the window while the project cannot be written: the file on the disk still names them."""
    page = doc.meta[KEY] = _full(doc, tmp_path)
    doc.save()
    _answer(monkeypatch, lambda dlg: dlg.hero.b_remove.click() or True)
    monkeypatch.setattr(win, "_save_step", lambda: False)
    win.web_pane.b_page.click()
    assert doc.meta[KEY]["hero"] == "" and (site_page.image_folder(doc) / page["hero"]).exists()


def test_cancel_in_the_pane(win, doc, monkeypatch):
    _answer(monkeypatch, lambda dlg: dlg.texts["title"].edits["it"].setText("Torre") or False)
    win.web_pane.b_page.click()
    assert KEY not in doc.meta and "si apre sulla mappa" in win.web_pane.page_line.text()


def test_the_window_takes_the_view_only_when_it_is_shown(win, doc, qapp, monkeypatch):
    grab, why = win.web.view_3d()
    assert grab is None and "vuota" in why  # no photos, no model
    monkeypatch.setattr(win.model_view, "kind", "model")
    grab, why = win.web.view_3d()
    assert why == "" and np.asarray(grab()).shape[2] == 3
    win.show_view(win.ortho_view)
    grab, why = win.web.view_3d()
    assert grab is None and "Modello" in why


def test_a_stopped_build_is_said_in_the_pane(win, doc, tmp_path):
    pane = win.web_pane
    folder = tmp_path / "sito"
    (folder / ".ppg-site-x").mkdir(parents=True)
    for n in range(5):
        (folder / f"nota {n}.txt").write_text("mia")
    try:
        for lang, words in (("it", ("interrotta", "altri 2", "Spostali")), ("en", ("stopped", "2 more", "Move them"))):
            i18n.set_current(lang)
            pane.folder.setText("")
            pane.folder.setText(str(folder))
            text = pane.states["contents"].text()
            assert all(w in text for w in words) and "nota 2.txt" in text and "nota 3.txt" not in text
            assert "non è un sito" not in text and "not a site" not in text
            assert pane.step_states["contents"] == "failed"
    finally:
        i18n.set_current("it")


def test_the_page_changed_after_the_site_is_named_in_italian(win):
    pane = win.web_pane
    pane.stale = ["Saggio 1: dem", "page"]
    assert pane.stale_text() == "Saggio 1: dem, pagina iniziale"


def test_enter_in_a_field_does_not_close_the_window(make, doc, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    dlg = make(doc)
    title = dlg.texts["title"].edits["it"]
    title.setFocus()
    QTest.keyClick(title, Qt.Key.Key_Return)
    qapp.processEvents()
    assert dlg.isVisible() and KEY not in doc.meta


@pytest.mark.parametrize("lang", ["it", "en"])
def test_nothing_is_cut_in_the_images(make, doc, qapp, lang):
    """The fullest tab, with every line of explanation it can show and the notes of the preview."""
    try:
        i18n.set_current(lang)
        dlg = make(doc, grab_why="x " * 40)
        dlg.set_accent("#ffee00")
        dlg.note.setText("a\nb\nc")
        dlg.note.setVisible(True)
        dlg.tabs.setCurrentIndex(1)
        qapp.processEvents()
        assert dlg.height() <= 720 and dlg.width() <= 1100
        for image in (dlg.hero, dlg.logo, *dlg.cards.values()):
            assert image.height() >= image.picture.geometry().bottom() + 1
            assert all(b is None or image.rect().contains(b.geometry())
                       for b in (image.b_choose, image.b_remove, image.b_view))
    finally:
        i18n.set_current("it")
