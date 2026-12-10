"""The side of the texture chosen from the model: as many texels as the photos resolve on its surface, in pages of
8192, within the memory of the computer. A drone survey of 673 x 518 m in Oman got one page of 4096 px (16 cm a
texel against photos of 1.1 cm) from the fixed default of 2.2.0."""
from __future__ import annotations

from pyarchinit_photogrammetry.engine.texturing import AUTO_TEXTURE, texture_side

GB = 1024 ** 3


def test_a_site_from_the_air_gets_many_pages_within_the_memory():
    assert texture_side(350_000, 0.011, 24 * GB) == 32768
    assert texture_side(350_000, 0.011, 16 * GB) == 16384
    assert texture_side(350_000, 0.011, 8 * GB) == 8192


def test_a_trench_or_an_object_keeps_one_page():
    assert texture_side(25, 0.001, 24 * GB) == 8192  # 5 m x 5 m at 1 mm
    assert texture_side(0.5, 0.0005, 24 * GB) == 4096  # never below the old default


def test_without_measures_the_old_default():
    assert texture_side(0, 0.01, 24 * GB) == 4096
    assert texture_side(100, 0, 24 * GB) == 4096
    assert texture_side(350_000, 0.011, None) == 16384  # memory unknown: the cautious cap
    assert AUTO_TEXTURE == 0
