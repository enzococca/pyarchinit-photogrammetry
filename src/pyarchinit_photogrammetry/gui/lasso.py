"""The points or faces a lasso of the 3D view acts on."""
from __future__ import annotations

import numpy as np


def lasso_mask(action: str, through: bool, visible: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """The mask ``action`` works on: a crop (``"keep"``) keeps everything inside the lasso, also what lies behind the
    surface seen - keeping only the visible part would throw away the rest of the area drawn; deleting, giving a class
    or patching the texture take the visible ones, or all those inside with ``through``."""
    return inside if action == "keep" or through else visible
