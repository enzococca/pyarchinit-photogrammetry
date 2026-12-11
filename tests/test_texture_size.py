"""The side of the texture chosen from the model: as many texels as the photos resolve across it, in pages of 8192,
within the memory of the computer. A drone survey of 673 x 518 m in Oman got one page of 4096 px (16 cm a texel
against photos of 1.1 cm) from the fixed default of 2.2.0."""
from __future__ import annotations

import numpy as np

from pyarchinit_photogrammetry.engine.texturing import AUTO_TEXTURE, texture_extent, texture_side

GB = 1024 ** 3


def test_a_site_from_the_air_gets_many_pages_within_the_memory():
    assert texture_side(673, 0.011, 32 * GB) == 32768
    assert texture_side(673, 0.011, 24 * GB) == 16384  # 32768 took about 18 GB: not on a 24 GB computer
    assert texture_side(673, 0.011, 8 * GB) == 8192


def test_a_trench_or_an_object_keeps_one_page():
    assert texture_side(5, 0.001, 32 * GB) == 8192  # 5 m at 1 mm
    assert texture_side(0.7, 0.0005, 32 * GB) == 4096  # never below the old default


def test_without_measures_the_old_default():
    assert texture_side(0, 0.01, 32 * GB) == 4096
    assert texture_side(100, 0, 32 * GB) == 4096
    assert texture_side(673, 0.011, None) == 16384  # memory unknown: the cautious cap
    assert AUTO_TEXTURE == 0


def _strip(length, width, n=20):
    """A flat strip ``length`` x ``width`` in plan, as a triangulated grid."""
    xs, ys = np.linspace(0, length, n + 1), np.linspace(0, width, 3)
    gx, gy = np.meshgrid(xs, ys)
    v = np.column_stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)])
    f = []
    for j in range(2):
        for i in range(n):
            a = j * (n + 1) + i
            f += [[a, a + 1, a + n + 1], [a + 1, a + n + 2, a + n + 1]]
    return v, np.array(f)


def test_the_orthophoto_spreads_the_texture_over_the_longest_side_in_plan():
    v, f = _strip(2000.0, 100.0)  # a corridor: the orthophoto pages cover 2000 m, not sqrt(area) = 447 m
    assert abs(texture_extent(v, f, "orthophoto") - 2000.0) < 1e-6
    assert abs(texture_extent(v, f, "generic") - np.sqrt(2000.0 * 100.0)) < 1e-6
