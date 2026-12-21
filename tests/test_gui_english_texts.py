"""Texts of the interface that stayed Italian in the English interface: the hint of the lasso, the labels of the US
form of PyArchInit, the box after publishing an orthophoto or a DEM in PyArchInit."""
from __future__ import annotations

import os
import sqlite3

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

from pyarchinit_photogrammetry.gui import i18n  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def english():
    i18n.set_current("en")
    yield
    i18n.set_current("it")


def _painted_texts(widget, monkeypatch) -> list[str]:
    """The texts ``widget`` draws with its painter when it paints itself."""
    from PySide6.QtGui import QPainter

    from pyarchinit_photogrammetry.gui import model_view

    seen: list[str] = []

    class Recording(QPainter):
        def drawText(self, *args):
            seen.extend(a for a in args if isinstance(a, str))
            return super().drawText(*args)

    monkeypatch.setattr(model_view, "QPainter", Recording)
    widget.grab()
    return seen


def test_the_hint_of_the_lasso_follows_the_language(qapp, english, monkeypatch):
    from PySide6.QtGui import QImage

    from pyarchinit_photogrammetry.gui.model_view import LassoOverlay

    lasso = LassoOverlay()
    lasso.resize(400, 300)
    image = QImage(400, 300, QImage.Format.Format_RGB888)
    image.fill(0)
    lasso.start(image)
    texts = _painted_texts(lasso, monkeypatch)
    assert texts and texts[0].startswith("Lasso:") and "Esc" in texts[0]
    assert "vertici" not in " ".join(texts) and "annulla" not in " ".join(texts)
    i18n.set_current("it")
    assert _painted_texts(lasso, monkeypatch)[0].startswith("Lazo: clic per i vertici")


US_TABLE = """CREATE TABLE us_table (id_us INTEGER PRIMARY KEY, sito TEXT, area TEXT, us TEXT, d_stratigrafica TEXT,
  d_interpretativa TEXT, descrizione TEXT, interpretazione TEXT, osservazioni TEXT, elem_datanti TEXT,
  criteri_distinzione TEXT, periodo_iniziale TEXT, unita_tipo TEXT, entity_uuid TEXT)"""


def test_the_us_form_labels_in_english(qapp, english, tmp_path):
    from PySide6.QtWidgets import QFormLayout

    from pyarchinit_photogrammetry.gui.dialogs import UsFormDialog
    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    db = tmp_path / "us.sqlite"
    con = sqlite3.connect(db)
    con.execute(US_TABLE)
    con.commit()
    con.close()
    d = UsFormDialog(PyArchInit.connect(url=str(db)), "Scavo", "1", "", "US")
    labels = {}
    for name, edit in d.fields.items():
        form = edit.parentWidget().layout()
        assert isinstance(form, QFormLayout)
        labels[name] = form.labelForField(edit).text()
    assert labels["interpretazione"] == "Interpretation"
    assert labels["osservazioni"] == "Remarks"
    assert labels["elem_datanti"] == "Dating elements"
    assert labels["criteri_distinzione"] == "Distinguishing criteria"
    assert labels["descrizione"] == "Description"
    pages = [d.tabs.tabText(i) for i in range(d.tabs.count())]
    assert "Description" in pages and "Descrizione" not in pages
    d.close()
