"""The outlines of the stones read on an elevation: a dark line over a light halo, not a thin dark pen alone."""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from shapely.geometry import box


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def view(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    from pyarchinit_photogrammetry.gui.image_views import RasterView

    v = RasterView()
    v.resize(400, 400)
    v.show_frame((0, 0, 10, 10), 0.02)
    yield v
    v.close()
    v.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def test_a_polygon_with_a_halo_has_a_wider_light_outline_behind_it(view):
    from PySide6.QtGui import QColor

    from pyarchinit_photogrammetry.gui.image_views import NOT_PICKED

    item = view.add_polygon([(1, 1), (3, 1), (3, 3), (1, 3)], "", "#5b3a1e", fill_alpha=0, layer="Pietre",
                            halo="#fff8e1")
    halos = item.childItems()
    assert len(halos) == 1
    halo = halos[0]
    assert halo.pen().widthF() > item.pen().widthF() and halo.pen().isCosmetic()
    assert QColor(halo.pen().color()).lightness() > 200
    assert halo.flags() & halo.GraphicsItemFlag.ItemStacksBehindParent and halo.data(NOT_PICKED)
    view.set_layer_visible("Pietre", False)
    assert not halo.isVisible()  # it follows its stone
    assert view.add_polygon([(1, 1), (3, 1), (3, 3)], "").childItems() == []  # the other layers stay as they were


def test_the_stones_are_drawn_with_a_halo():
    from pyarchinit_photogrammetry.gui import main_window as mw

    calls = []

    @contextmanager
    def batch():
        yield

    view = SimpleNamespace(path="x.tif", tr=object(), batch=batch, remove_layer=lambda name: None,
                           add_polygon=lambda *a, **k: calls.append(k))
    fake = SimpleNamespace(ortho_view=view, shown_stones={"k": [box(0, 0, 1, 1)]}, _stones_key=lambda: "k")
    mw.MainWindow._draw_stones(fake)
    assert len(calls) == 1 and calls[0].get("halo") and calls[0]["layer"] == mw.STONES_LAYER
