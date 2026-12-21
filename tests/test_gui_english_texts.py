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


PUBLISHED = {
    "ortofoto": {"id_media": 12, "id_documentazione": 4, "footprint_gid": 7,
                 "paradata": "/Volumes/Disk/progetti/sito/media/Pianta_2026.tif.prov.jsonld"},
    "dem": {"id_media": 13, "id_documentazione": 5, "footprint_gid": "skipped: mod_spatialite not found in /opt/x",
            "paradata": "/Volumes/Disk/progetti/sito/media/Pianta_2026_DEM.tif.prov.jsonld"},
}


def test_the_published_box_is_a_short_sentence(english):
    from pyarchinit_photogrammetry.gui.main_window import publish_summary

    text = publish_summary(PUBLISHED, "Saggio", {"ortofoto": "Pianta 2026", "dem": "Pianta 2026 DEM"})
    assert "{" not in text and "/" not in text and "Volumes" not in text and "id_media" not in text
    assert "Saggio" in text and "Pianta_2026.tif" in text and "Pianta_2026_DEM.tif" in text
    assert "Orthophoto" in text and "DEM" in text and "2 products" in text
    assert "12" in text and "footprint" in text.lower()
    i18n.set_current("it")
    text = publish_summary({"modello": {"id_media": 3, "id_documentazione": 2, "path": "/a/b/Scavo.obj",
                                        "paradata": "/a/b/Scavo.obj.prov.jsonld"}}, "Saggio",
                           {"modello": "Scavo"})
    assert "Modello 3D" in text and "Scavo.obj" in text and "/a/b" not in text


def test_a_failure_is_reported_in_the_language_of_the_interface(english):
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    said = []
    fake = SimpleNamespace(_error=lambda summary, details="", logged=True: said.append(summary))
    MainWindow._exc(fake, "Creazione del sito non riuscita", RuntimeError("boom"))
    MainWindow._exc(fake, "Pubblicazione UT non riuscita", RuntimeError("boom"))
    MainWindow._exc(fake, "Identificazione delle unità non riuscita", RuntimeError("boom"))
    MainWindow._exc(fake, "Esportazione dei disegni 3D non riuscita", RuntimeError("boom"))
    MainWindow._exc(fake, "Importazione dei disegni 3D non riuscita", RuntimeError("boom"))
    assert said[0] == "Creating the site failed: boom"
    assert all("non riuscita" not in s and s.endswith(": boom") for s in said), said


def test_every_intro_and_field_of_a_parameter_dialog_has_its_english():
    """``ParamDialog.ask(..., intro="...")`` and ``Field(name, "label", ...)``: texts the translating filter looks up
    whole, so a sentence changed in the code and not in the catalog stays Italian (the reflectance orthophoto)."""
    import ast
    from pathlib import Path

    cat = i18n.catalog()
    missing = []
    for path in sorted(Path(i18n.__file__).parent.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            texts = [k.value for k in node.keywords if k.arg == "intro"]
            if isinstance(node.func, ast.Name) and node.func.id == "Field" and len(node.args) > 1:
                texts.append(node.args[1])
            for t in texts:
                if isinstance(t, ast.Constant) and isinstance(t.value, str) and len(t.value.split()) >= 3 \
                        and t.value not in cat:  # "File", "US", "Metashape Pro" are the same in English
                    missing.append(f"{path.name}:{node.lineno} {t.value[:80]!r}")
    assert not missing, "\n".join(missing)


def test_photo_positions_in_a_local_frame_are_not_called_wgs_84(english):
    """Positions read from a file in local coordinates (the chunk's system, or a ``reference_crs`` that is local): the
    step Sistema e quote of the GNSS pane says local coordinates, not an unknown frame on WGS 84."""
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.core import crs as crs_mod
    from pyarchinit_photogrammetry.gui.gnss_pane import _frames_text

    def cam(meta):
        return SimpleNamespace(reference=SimpleNamespace(location=[1.0, 2.0, 3.0]), meta=meta)

    chunk = SimpleNamespace(crs=crs_mod.LOCAL, cameras=[cam({}), cam({"reference_crs": crs_mod.LOCAL}),
                                                        cam({"reference_crs": "EPSG:4979", "gnss": {"frame": "unknown"}})])
    text = _frames_text(chunk)
    assert text == "Positions of the photos: local coordinates, no reference frame 2, frame unknown (WGS 84) 1.", text
