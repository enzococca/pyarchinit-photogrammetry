"""The filters of the two-view (SGBM) depth maps: what each keeps of the estimates of a photo's partners.

A real survey (242 photos flown in a grid over a trench, 2026-12-13) lost 37 of its depth maps and most of its points
with the aggressive filter: it asked three partners to agree on every pixel, and of the four partners of a photo in a
grid flight rarely three see the same pixel (22-28 % of a photo in the middle of the block, none at its edges)."""
from __future__ import annotations

import shutil

import numpy as np


def _estimates():
    """Three partner estimates of a 4 x 4 photo at 10 m: column 0 seen by two partners that agree, column 1 by
    one partner only, column 2 by two that disagree, column 3 by three of which two agree (the third an outlier)."""
    a = np.zeros((4, 4), np.float32)
    b = np.zeros((4, 4), np.float32)
    c = np.zeros((4, 4), np.float32)
    a[:, 0], b[:, 0] = 10.0, 10.02
    a[:, 1] = 10.0
    a[:, 2], b[:, 2] = 10.0, 11.0
    a[:, 3], b[:, 3], c[:, 3] = 10.0, 10.01, 13.0
    return [a, b, c]


def test_aggressive_keeps_two_partners_that_agree_and_drops_what_one_sees():
    from pyarchinit_photogrammetry.engine import dense

    agg = dense._filtered_depth(_estimates(), "aggressive")
    assert np.all(agg[:, 0] > 0) and np.all(agg[:, 3] > 0)  # two partners agree within 0.5 %
    assert np.all(agg[:, 1] == 0)  # one partner only: dropped, unlike the moderate filter
    assert np.all(agg[:, 2] == 0)  # two partners that disagree
    assert np.allclose(agg[:, 3], 10.005, atol=1e-4)  # the outlier is not averaged in
    mod = dense._filtered_depth(_estimates(), "moderate")
    assert np.all(mod[:, 1] > 0) and np.all(mod[:, 0] > 0)  # the moderate filter keeps what one partner sees
    # the aggressive filter keeps less than the moderate one, never more
    assert np.all((agg > 0) <= (mod > 0) | (agg == 0))


def test_the_aggressive_filter_compares_more_partners():
    from pyarchinit_photogrammetry.engine import dense

    assert dense.stereo_partners("aggressive") == 8
    assert dense.stereo_partners("moderate") == dense.stereo_partners("mild") == dense.stereo_partners("none") == 4


def test_the_aggressive_filter_keeps_the_depth_maps_of_the_moderate_one(processed, tmp_path, monkeypatch):
    """On the trench the aggressive filter, its partners chosen among eight, leaves a depth map to every photo the
    moderate filter gives one to (20 of 28: the others have no useful stereo partner); asking three partners it
    left 16."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine import dense

    doc, _ch, _ = processed
    asked = []
    real = dense._neighbors

    def neighbours(rec, max_neighbors=4, wide=frozenset()):
        asked.append(max_neighbors)
        return real(rec, max_neighbors=max_neighbors, wide=wide)

    monkeypatch.setattr(dense, "_neighbors", neighbours)
    maps = {}
    for mode in ("moderate", "aggressive"):
        d = tmp_path / mode
        d.mkdir()
        shutil.copy2(doc.path, d / doc.path.name)
        shutil.copytree(doc.files_dir, d / doc.files_dir.name)
        shutil.copytree(doc.path.parent / "photos", d / "photos")
        ch = ppg.Document.open(d / doc.path.name).chunk
        ch.build_depth_maps(quality="medium", filter_mode=mode, backend="cpu")
        maps[mode] = {p.name for p in (dense._workspace(ch) / "stereo" / "depth_maps").glob("*.geometric.bin")}
    assert asked == [4, 8]
    # the same maps as the moderate filter (one photo of margin: a marginal pair of SGBM may differ between platforms)
    assert len(maps["aggressive"] & maps["moderate"]) >= len(maps["moderate"]) - 1 and len(maps["moderate"]) >= 20
