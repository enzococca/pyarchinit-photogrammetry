"""The layers of the 2D view keep their Italian names as keys, but show them in the language of the interface."""
from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")


def _program_layers() -> list[str]:
    """The layers the program itself draws in the 2D view (the names are keys: they never change); "Marker" and
    "TIN" read the same in English."""
    from pyarchinit_photogrammetry.engine import elevation as E
    from pyarchinit_photogrammetry.gui import main_window as M
    from pyarchinit_photogrammetry.gui.colour_mask_dialog import PREVIEW_LAYER
    from pyarchinit_photogrammetry.gui.common_points import PENDING_LAYER, RESIDUAL_LAYER, TIE_LAYER
    from pyarchinit_photogrammetry.gui.mosaic_dialog import AREAS_VIEW_LAYER
    from pyarchinit_photogrammetry.gui.wall_path_actions import PROPOSALS_LAYER, TRACE_PREVIEW_LAYER
    from pyarchinit_photogrammetry.gui.water_dialog import EDGE_LAYER

    return ["Unita' stratigrafiche", "Sezioni", "Misure", "Linee", "Segmenti", "Punti", "Unita' da SAM",
            M.QUOTE_LAYER, M.PROBE_LAYER, M.CROP_LAYER, M.PATCH_LAYER, M.STONES_LAYER, M.PROFILE_LAYER, M.LINES_LAYER,
            M.QGIS_LAYER, PREVIEW_LAYER, TIE_LAYER, PENDING_LAYER, RESIDUAL_LAYER, AREAS_VIEW_LAYER, EDGE_LAYER,
            E.TRACES_LAYER, TRACE_PREVIEW_LAYER, PROPOSALS_LAYER]


@pytest.fixture
def english():
    from pyarchinit_photogrammetry.gui import i18n

    with i18n.speaking("en"):
        yield


def test_every_layer_of_the_program_has_an_english_name(english):
    from pyarchinit_photogrammetry.gui.i18n import translate

    untranslated = [name for name in _program_layers() if translate(name) == name]
    assert untranslated == []


@pytest.mark.parametrize("name, shown", [
    ("Tracce dei prospetti", "Traces of the elevations"),
    ("Unita' stratigrafiche", "Stratigraphic units"),
    ("Unita' stratigrafiche - Area 1", "Stratigraphic units - Area 1"),
    ("Disegni 3D: Muri", "3D drawings: Muri"),
    ("Pianta a quota 12.50 m", "Plan slice at 12.50 m"),
    ("Curve di livello (0.5 m)", "Contours (0.5 m)"),
])
def test_layer_names_with_values_shown_in_english(english, name, shown):
    from pyarchinit_photogrammetry.gui.i18n import translate

    assert translate(name) == shown


def test_layers_pane_shows_english_names_and_keeps_the_keys(english):
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.engine.elevation import TRACES_LAYER
    from pyarchinit_photogrammetry.gui.image_views import RasterView
    from pyarchinit_photogrammetry.gui.panels import LayersPane

    app = QApplication.instance() or QApplication([])
    v = RasterView()
    v.detail = False
    v.show_frame((0, 0, 10, 10), 0.02)
    v.add_polygon([(1, 1), (3, 1), (3, 3)], label="US 1")  # the default layer: the stratigraphic units
    v.add_line([(1, 5), (8, 5)], layer=TRACES_LAYER)
    pane = LayersPane()
    pane.set_view(v)
    tops = [pane.tree.topLevelItem(i) for i in range(pane.tree.topLevelItemCount())]
    texts = [t.text(0) for t in tops]
    assert any(t.startswith("Stratigraphic units") for t in texts), texts
    assert any(t.startswith("Traces of the elevations") for t in texts), texts
    assert not any("Tracce" in t or "Unita'" in t for t in texts), texts
    keys = {t.data(0, Qt.ItemDataRole.UserRole)[0] for t in tops}
    assert keys == {"Unita' stratigrafiche", TRACES_LAYER}  # the keys stay Italian
    pane.show_attributes(TRACES_LAYER, {**v.features(TRACES_LAYER)[0], "_index": 0})
    assert pane.attrs.item(0, 0).text() == "layer"
    assert pane.attrs.item(0, 1).text() == "Traces of the elevations"
    pane.deleteLater()
    v.close()
    v.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
