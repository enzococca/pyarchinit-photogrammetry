"""Keeping only the points (or faces) of a lasso is a crop: everything inside the lasso stays, also what lies behind
the surface seen. With only the visible ones kept, a crop of a dense cloud seen at an angle left holes and took away
more than the area drawn (a user on a drone survey of Oman, 2.2.0)."""
from __future__ import annotations

import numpy as np

from pyarchinit_photogrammetry.gui.lasso import lasso_mask


def test_a_crop_keeps_everything_inside_the_lasso():
    visible = np.array([True, False, False, False])
    inside = np.array([True, True, False, True])
    assert lasso_mask("keep", False, visible, inside).tolist() == inside.tolist()
    assert lasso_mask("keep", True, visible, inside).tolist() == inside.tolist()


def test_delete_and_class_take_the_visible_points_unless_asked():
    visible = np.array([True, False, False, False])
    inside = np.array([True, True, False, True])
    for action in ("delete", "class", "texture"):
        assert lasso_mask(action, False, visible, inside).tolist() == visible.tolist()
        assert lasso_mask(action, True, visible, inside).tolist() == inside.tolist()
