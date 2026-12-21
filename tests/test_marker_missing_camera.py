"""A marker whose projections name a photo no longer in the chunk (removed, or a chunk split) must not break the
errors of the markers nor the Reference pane that shows them."""
import numpy as np

from pyarchinit_photogrammetry.core.document import Document
from pyarchinit_photogrammetry.core.marker import Projection
from pyarchinit_photogrammetry.markers import gcp


def _chunk_with_a_stray_projection():
    ch = Document().add_chunk()
    m = ch.add_marker("target 1")
    m.position = np.array([0.0, 0.0, 0.0])
    m.reference.location = [0.0, 0.0, 0.0]
    m.projections[987654] = Projection(100.0, 100.0, True)  # no photo with this key in the chunk
    return ch


def test_marker_errors_skip_a_projection_on_a_photo_not_in_the_chunk():
    ch = _chunk_with_a_stray_projection()
    assert gcp.marker_reprojection_errors(ch, ch.markers[0]) == {}
    errs = gcp.marker_errors(ch)
    assert errs[0]["label"] == "target 1" and errs[0]["pixel_error"] is None


def test_the_reference_pane_fills_with_a_projection_on_a_photo_not_in_the_chunk():
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.gui.panels import ReferencePane

    QApplication.instance() or QApplication([])
    pane = ReferencePane()
    pane.set_chunk(_chunk_with_a_stray_projection())
    assert pane.table.rowCount() == 1
