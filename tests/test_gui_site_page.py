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
def asked(monkeypatch):
    """The questions of the window, as they are asked; each takes the next of ``asked.answers`` (none left: stay)."""
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    class Asked(list):
        answers: list = []

    out = Asked()
    out.answers = []

    def choice(parent, kind, title, text, options, default=0, cancel="Annulla"):
        out.append((text, options, default, cancel))
        return out.answers.pop(0) if out.answers else None

    monkeypatch.setattr(D, "choice", choice)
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
        dlg.done(0)  # nothing asked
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


def test_cancel_changes_nothing(make, doc, tmp_path, asked):
    doc.meta[KEY] = _full(doc, tmp_path)
    doc.save()
    before, meta = _tree(Path(doc.path).parent), site_page.normalise(doc.meta[KEY])
    dlg = make(doc)
    dlg.texts["title"].edits["it"].setText("Altro")
    dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    dlg.people.add()
    dlg.preview()
    asked.answers = [0]
    dlg.reject()
    assert not dlg.isVisible() and doc.meta[KEY] == meta and _tree(Path(doc.path).parent) == before


def test_what_was_changed_is_not_thrown_away_without_asking(make, doc, asked, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialogButtonBox

    dlg = make(doc)
    title = dlg.texts["title"].edits["it"]
    title.setText("Torre")
    cancel = dlg.buttons.button(QDialogButtonBox.StandardButton.Cancel)
    for close in (cancel.click, lambda: QTest.keyClick(title, Qt.Key.Key_Escape), dlg.close):
        asked.clear()
        close()
        qapp.processEvents()
        assert dlg.isVisible() and dlg.work.exists() and title.text() == "Torre"
        (text, options, default, stay), = asked
        assert "Buttare le modifiche?" in text and len(options) == 1 and default is None and stay == "Resta"
    asked.answers = [0]
    dlg.close()
    assert not dlg.isVisible() and not dlg.work.exists() and KEY not in doc.meta
    asked.clear()
    dlg.reject()  # closed already
    assert not asked


def test_nothing_changed_closes_at_once(make, doc, asked, tmp_path):
    doc.meta[KEY] = _full(doc, tmp_path)
    for close in ("reject", "close"):
        dlg = make(doc)
        title = dlg.texts["title"].edits["it"]
        title.setText("Altro")
        title.setText("title it")  # back as it was
        dlg.people.list.setCurrentRow(1)
        getattr(dlg, close)()
        assert not dlg.isVisible() and not asked


def test_the_question_stays_unless_told(qapp, monkeypatch):
    """The button that keeps the window is the one of Enter and of Esc."""
    from PySide6.QtWidgets import QMessageBox

    from pyarchinit_photogrammetry.gui.dialogs import choice

    seen = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: seen.append(
        (box.defaultButton().text(), box.escapeButton().text())))
    assert choice(None, "question", "T", "t", ["Butta"], default=None, cancel="Resta") is None
    assert seen == [("Resta", "Resta")]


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
    again.enabled.click()
    again.accept()
    assert doc.meta[KEY]["enabled"] and not doc.meta[KEY]["turned_off"]  # on again: the choice is over


@pytest.mark.parametrize("what", ["text", "image", "person", "logo", "survey"])
def test_a_page_never_turned_off_is_turned_on_by_what_it_gets(make, doc, tmp_path, what):
    first = make(doc)
    first.theme_light.click()  # a colour is no content
    first.accept()
    assert doc.meta[KEY]["enabled"] is False
    dlg = make(doc)
    assert not dlg.enabled.isChecked()
    if what == "text":
        dlg.texts["title"].edits["it"].setText("Torre")
    elif what == "image":
        dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    elif what == "survey":
        dlg.surveys[0].line.edits["it"].setText("Una riga")
    else:
        items = dlg.people if what == "person" else dlg.logos
        items.add()
        items.fields["name"].setText("Nome Cognome")
    assert dlg.enabled.isChecked()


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


@pytest.mark.parametrize("lang, words", [("it", ("troppo grande", "1 megapixel", "riducila")),
                                         ("en", ("too large", "1 megapixel", "reduce it"))])
@pytest.mark.parametrize("width", [1500, 2500])  # Pillow warns over its limit, and refuses over twice as much
def test_an_image_over_the_limit_says_so(make, doc, said, tmp_path, monkeypatch, lang, words, width):
    big = _png(tmp_path / "grande.png", size=(width, 1000))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1_000_000)
    try:
        i18n.set_current(lang)
        dlg = make(doc)
        dlg.take(dlg.hero, big)
        assert dlg.hero.name == "" and "grande.png" in said[-1] and all(w in said[-1] for w in words), said
        assert "Decompression" not in said[-1]
    finally:
        i18n.set_current("it")


def test_ok_twice_keeps_the_images(make, doc, said, tmp_path):
    dlg = make(doc)
    dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    dlg.accept()
    copied = site_page.image_folder(doc) / doc.meta[KEY]["hero"]
    assert copied.is_file()
    dlg.accept()
    assert copied.is_file() and not said


def test_a_copy_that_fails_leaves_nothing_behind(make, doc, said, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    dlg = make(doc)
    dlg.take(dlg.hero, _png(tmp_path / "a.png"))
    dlg.take(dlg.logo, _png(tmp_path / "b.png"))
    real, done = D.shutil.copyfile, []

    def copy(src, dst):
        if done:
            raise OSError(28, "No space left on device")
        done.append(real(src, dst))

    monkeypatch.setattr(D.shutil, "copyfile", copy)
    dlg.accept()
    assert dlg.isVisible() and "No space left" in said[-1] and KEY not in doc.meta
    assert not list(site_page.image_folder(doc).iterdir())


@pytest.mark.parametrize("how", ["gone", "not writable"])
def test_a_project_folder_that_is_not_there(make, doc, tmp_path, asked, how):
    import shutil

    doc.meta[KEY] = _full(doc, tmp_path)
    folder = Path(doc.path).parent
    shutil.rmtree(folder / "scavo.ppg.files")
    if how == "gone":
        shutil.rmtree(folder)
    else:
        folder.chmod(0o555)
    try:
        dlg = make(doc)
        assert "non trovat" in dlg.hero.picture.text() and "non trovat" in dlg.cards["plan"].picture.text()
        dlg.preview()
        dlg.reject()
        assert not dlg.isVisible() and not asked
        assert not folder.exists() if how == "gone" else [p.name for p in folder.iterdir()] == ["scavo.ppg"]
    finally:
        if folder.exists():
            folder.chmod(0o755)


def test_a_project_that_cannot_be_saved_for_an_image(make, tmp_path, monkeypatch, asked, said):
    from pyarchinit_photogrammetry.gui import site_page_dialog as D

    d = ppg.Document()
    picked = []
    monkeypatch.setattr(D.QFileDialog, "getOpenFileName",
                        lambda *a, **k: picked.append(1) or (str(_png(tmp_path / "a.png")), ""))
    (tmp_path / "ok").mkdir()
    where = [tmp_path / "assente" / "nuovo.ppg", tmp_path / "ok" / "nuovo.ppg"]
    (tmp_path / "assente").write_text("a file where the folder should be")

    def save():
        d.save(where.pop(0))
        return True

    asked.answers = [0, 0]
    dlg = make(d, save=save)
    dlg.texts["title"].edits["it"].setText("Torre")
    dlg.hero.b_choose.click()
    assert len(said) == 1 and "non è stato salvato" in said[0] and not picked
    assert dlg.isVisible() and dlg.texts["title"].edits["it"].text() == "Torre" and dlg.hero.name == ""
    dlg.hero.b_choose.click()  # offered again
    assert len(asked) == 2 and picked and dlg.hero.name
    dlg.accept()
    assert Path(d.path) == tmp_path / "ok" / "nuovo.ppg" and d.meta[KEY]["title"]["it"] == "Torre"


def test_a_project_not_saved_in_a_wrong_place_is_saved_in_another(tmp_path):
    (tmp_path / "assente").write_text("a file where the folder should be")
    for before in (None, tmp_path / "prima.ppg"):
        d = ppg.Document()
        if before is not None:
            d.save(before)
        with pytest.raises(OSError):
            d.save(tmp_path / "assente" / "a.ppg")
        assert d.path == before
        assert d.save(tmp_path / "dopo.ppg").is_file()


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


def test_the_button_of_the_3d_view_says_what_it_leaves_out(make, doc):
    dlg = make(doc, grab=lambda: np.zeros((6, 8, 3), np.uint8))
    assert "senza camere, marker, barre di scala e regione" in dlg.hero.b_view.toolTip()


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


def test_a_date_not_typed_follows_the_chunk(make, doc, tmp_path):
    stored = {"0": {"it": "Una riga", "en": ""}}
    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": stored}
    dlg = make(doc)
    assert dlg.surveys[0].date.text() == "2024-05-12"  # what the page shows
    dlg.theme_light.click()
    dlg.theme_warm.click()
    dlg.accept()
    assert doc.meta[KEY]["surveys"] == stored
    doc.chunks[0].meta["date"] = "2025-01-02"
    again = make(doc)
    assert again.surveys[0].date.text() == "2025-01-02"
    again.surveys[0].date.setText("2019")
    again.accept()
    assert doc.meta[KEY]["surveys"]["0"]["date"] == "2019"
    back = make(doc)
    back.surveys[0].date.setText("2025-01-02")  # the date of the chunk again: followed again
    back.accept()
    assert doc.meta[KEY]["surveys"] == stored


def test_a_date_cleared_stays_so_when_the_chunk_has_none(make, doc, tmp_path):
    """The chunk gets a date later: the choice of showing none is still there."""
    surveys = {"1": {"it": "x", "en": "", "date": ""}}
    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": surveys}
    dlg = make(doc)
    dlg.texts["title"].edits["it"].setText("Torre")
    dlg.accept()
    assert doc.meta[KEY]["surveys"] == surveys
    doc.chunks[1].meta["date"] = "2025-01-02"
    assert make(doc).surveys[1].date.text() == ""


def test_the_window_says_the_dates_become_public(make, doc):
    from PySide6.QtWidgets import QLabel

    dlg = make(doc)
    said = " ".join(x.text() for x in dlg.findChildren(QLabel))
    assert "i nomi, le fotografie, i contatti e le date dei rilievi" in said
    tab = " ".join(x.text() for x in dlg.tabs.widget(2).findChildren(QLabel))
    assert "vanno sulla pagina" in tab and "cancellala" in tab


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
    # the survey of a chunk that cannot come back goes: its key may be given to another one
    assert doc.meta[KEY]["surveys"] == {"1": {"it": "x", "en": ""}}


def test_the_text_of_a_removed_chunk_comes_back_with_it(make, doc, tmp_path):
    from pyarchinit_photogrammetry.core.removal import ChunkRemoval

    surveys = {"0": {"it": "Prima", "en": ""}, "1": {"it": "Seconda", "en": "", "date": "2020"}}
    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": surveys}
    removal = ChunkRemoval(doc, [doc.chunks[1]])
    removal.apply()
    dlg = make(doc)
    assert [s.key for s in dlg.surveys] == ["0"]
    dlg.texts["title"].edits["it"].setText("Torre")
    dlg.accept()
    assert doc.meta[KEY]["surveys"] == surveys
    removal.undo()
    again = make(doc)
    assert again.surveys[1].date.text() == "2020" and again.surveys[1].line.edits["it"].text() == "Seconda"
    again.accept()
    removal.redo()
    removal.make_final()  # it cannot come back any more
    make(doc).accept()
    assert doc.meta[KEY]["surveys"] == {"0": surveys["0"]}


def test_a_chunk_made_in_a_later_session_has_no_text_of_a_removed_one(doc, tmp_path):
    from pyarchinit_photogrammetry.core.removal import ChunkRemoval

    doc.meta[KEY] = {**_full(doc, tmp_path), "surveys": {"0": {"it": "Prima", "en": ""}, "1": {"it": "Seconda",
                                                                                               "en": ""}}}
    ChunkRemoval(doc, [doc.chunks[1]]).apply()
    doc.save()
    doc.settle_removals()
    later = ppg.Document.open(doc.path)
    assert later.add_chunk("Altro").key == 1
    assert later.meta[KEY]["surveys"] == {"0": {"it": "Prima", "en": ""}}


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


def test_the_preview_shows_what_is_in_the_window(make, doc, said, tmp_path, asked):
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
    asked.answers = [0]
    dlg.close()  # the cross of the window
    assert not folder.exists() and not [t for t in threading.enumerate() if t.name == "ppg-site-preview"]
    with pytest.raises(OSError):
        _get(url, "/")


def test_the_preview_keeps_the_pictures_between_presses(make, doc, said, monkeypatch):
    from pyarchinit_photogrammetry.io import site

    kept, preview = [], site.preview_page

    def counted(*a, **kw):
        kept.append(kw.get("keep"))
        return preview(*a, **kw)

    monkeypatch.setattr(site, "preview_page", counted)
    dlg = make(doc)
    dlg.b_preview.click()
    dlg.b_preview.click()
    assert len(kept) == 2 and kept[0] == kept[1] and dlg.work in kept[0].parents  # gone with the window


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


def test_images_stay_until_the_project_is_saved(win, doc, monkeypatch, tmp_path, said):
    """Taken off in the window while the project cannot be written: the file on the disk still names them."""
    page = doc.meta[KEY] = _full(doc, tmp_path)
    doc.save()
    _answer(monkeypatch, lambda dlg: dlg.hero.b_remove.click() or True)
    from pyarchinit_photogrammetry.gui import web_pane as W

    monkeypatch.setattr(W, "message", lambda parent, kind, title, text, *a, **k: said.append(text))

    def full(*a):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(doc, "save", full)
    win.web_pane.b_page.click()
    assert len(said) == 1 and "No space left on device" in said[0] and "non ancora sul disco" in said[0]
    assert win.isWindowModified()
    assert doc.meta[KEY]["hero"] == "" and (site_page.image_folder(doc) / page["hero"]).exists()


def test_cancel_in_the_pane(win, doc, monkeypatch, asked):
    asked.answers = [0]
    _answer(monkeypatch, lambda dlg: dlg.texts["title"].edits["it"].setText("Torre") or False)
    win.web_pane.b_page.click()
    assert KEY not in doc.meta and "si apre sulla mappa" in win.web_pane.page_line.text()


def test_the_window_takes_the_view_only_when_it_is_shown(win, doc, qapp, monkeypatch):
    grab, why = win.web.view_3d()
    assert grab is None and "vuota" in why  # no photos, no model
    monkeypatch.setattr(win.model_view, "kind", "model")
    grab, why = win.web.view_3d()
    assert why == "" and np.asarray(grab()).shape[2] == 3
    assert grab == win.model_view.canvas.grab_clean  # without the cameras, the markers and the region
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


@pytest.fixture
def other_font(qapp):
    """The font of the program smaller or larger: that of another system, or of who needs it; ``look``: in another
    style of Qt, or with the theme of the program, whose sizes are its own. Back as they were at the end."""
    import re

    from pyarchinit_photogrammetry.gui import theme

    font, sheet, palette, mode = qapp.font(), qapp.styleSheet(), qapp.palette(), qapp.property("ppg_theme")
    style = qapp.style().objectName()

    def set_to(scale: float, look: str) -> None:
        if look and look != "theme":
            qapp.setStyle(look)
        if look == "theme":
            theme.apply(qapp, "light")
            qapp.setStyleSheet(re.sub(r"font-size: (\d+)px", lambda m: f"font-size: {round(int(m[1]) * scale)}px",
                                      qapp.styleSheet()))
        f = qapp.font()
        f.setPointSizeF(font.pointSizeF() * scale)
        qapp.setFont(f)

    yield set_to
    qapp.setStyleSheet(sheet)
    qapp.setStyle(style)
    qapp.setPalette(palette)
    qapp.setProperty("ppg_theme", mode)
    qapp.setFont(font)


def _cut(dlg) -> list[str]:
    """What of the tab shown is lower or narrower than it needs, over its neighbour, or cannot be scrolled to."""
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtWidgets import (QAbstractButton, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QScrollArea,
                                   QWidget)

    from pyarchinit_photogrammetry.gui.site_page_dialog import _Image

    out = []
    tab = dlg.tabs.currentWidget()
    for w in tab.findChildren(QWidget):
        kinds = (QLabel, QAbstractButton, QLineEdit, QPlainTextEdit, QListWidget, _Image)
        if not w.isVisible() or not isinstance(w, kinds) or isinstance(w.parent(), QPlainTextEdit):
            continue
        name = f"{type(w).__name__} {(w.text() if hasattr(w, 'text') else '')[:30]!r} {w.width()}x{w.height()}"
        need = w.minimumSizeHint().expandedTo(w.minimumSize())
        high = w.minimumHeight() if isinstance(w, QPlainTextEdit) else need.height()
        if isinstance(w, QLabel) and w.wordWrap():
            high = w.heightForWidth(w.width()) if w.text() else 0
        if w.height() < high or w.width() < need.width() and not (isinstance(w, QLabel) and w.wordWrap()):
            out.append(f"{name} needs {need.width()}x{high}")
        area = w.parent()
        while not isinstance(area, QScrollArea) and area is not tab:
            area = area.parent()
        inside = area.widget() if isinstance(area, QScrollArea) else tab
        if not inside.rect().contains(QRect(w.mapTo(inside, QPoint()), w.size())):
            out.append(f"{name} out of its tab")
        for other in w.parent().findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if other is not w and other.isVisible() and other.geometry().intersects(w.geometry()):
                out.append(f"{name} over {type(other).__name__}")
    return out


@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("scale", [0.7, 1.0, 1.3, 1.6])
@pytest.mark.parametrize("look", ["", "Windows", "theme"])
def test_nothing_is_cut_with_another_font(make, doc, qapp, tmp_path, other_font, lang, scale, look):
    """Every tab, full and with all its explanations, in the window as it opens and on a screen of 1280x800."""
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtWidgets import QLabel

    doc.meta[KEY] = _full(doc, tmp_path)
    other_font(scale, look)
    try:
        i18n.set_current(lang)
        dlg = make(doc, grab_why="x " * 40)
        dlg.set_accent("#ffee00")
        dlg.surveys[0].date.setText("maggio")
        dlg.people.fields["link"].setText("http://x")
        dlg.logos.fields["link"].setText("http://x")
        dlg.cards["3d"].set("persa.jpg")  # a file not found: the longest text in the place of a picture
        dlg.logo.set("persa.jpg")
        dlg.note.setText("a\nb\nc")
        dlg.note.setVisible(True)
        least = dlg.minimumSizeHint()
        assert least.width() <= 1280 and least.height() <= 740  # the bars of the system and of the window beside
        for size in (dlg.size().boundedTo(QSize(1280, 740)), QSize(1280, 740), least):
            dlg.resize(size)
            for n in range(dlg.tabs.count()):
                dlg.tabs.setCurrentIndex(n)
                qapp.processEvents()
                assert dlg.width() <= 1280 and dlg.height() <= 740
                assert _cut(dlg) == [], (size, dlg.tabs.tabText(n))
                tab = dlg.tabs.currentWidget()
                assert tab.height() >= max(120, tab.minimumSizeHint().height())  # room to work in it
                notes = [x for x in dlg.findChildren(QLabel, options=Qt.FindChildOption.FindDirectChildrenOnly)
                         if x.isVisible()]
                assert len(notes) == 3 and all(x.height() >= x.heightForWidth(x.width()) for x in notes)
    finally:
        i18n.set_current("it")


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
