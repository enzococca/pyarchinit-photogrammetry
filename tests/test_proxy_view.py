"""The proxies in the 3D view: solids with edges, not smoothed as the mesh of the photos."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest


def _drawn(sd):
    """What ``VtkCanvas.set_scene`` gives to the plotter: ``[(mesh, keywords)]``."""
    from pyarchinit_photogrammetry.gui.model_view import VtkCanvas

    pytest.importorskip("pyvista")
    made = []
    plotter = SimpleNamespace(clear=lambda: None, enable_lightkit=lambda: None, render=lambda: None,
                              add_mesh=lambda mesh, **kw: made.append((mesh, kw)))
    view = SimpleNamespace(plotter=plotter, show_cameras=False, show_markers=False, show_region=False, point_size=2,
                           hint="", ortho=False, look_on=False, _add_axes=lambda sd: None, _add_free=lambda sd: None)
    VtkCanvas.set_scene(view, sd, reset=False)
    return made


def _wall(kind, alpha=None):
    import trimesh

    from pyarchinit_photogrammetry.gui.scene import SceneData

    a, b = trimesh.creation.box((4, 0.5, 2)), trimesh.creation.box((1, 1, 1))
    b.apply_translation((0, 3, 0))
    n = len(a.vertices)
    return SceneData(np.zeros(3), kind=kind, mesh_vertices=np.vstack([a.vertices, b.vertices]).astype(np.float32),
                     mesh_faces=np.vstack([a.faces, b.faces + n]),
                     mesh_colors=np.repeat(np.array([[200, 80, 60], [60, 90, 200]], np.uint8), n, 0),
                     mesh_opacity=None if alpha is None else np.repeat(np.float32([1.0, alpha]), n))


@pytest.mark.parametrize("alpha", [None, 0.4])
def test_the_edges_of_the_proxies_are_sharp(alpha):
    sd = _wall("proxies", alpha)
    made = _drawn(sd)
    assert len(made) == (1 if alpha is None else 2)
    for mesh, kw in made:
        assert kw["smooth_shading"] and kw["split_sharp_edges"] and kw["feature_angle"] == 30 and kw["rgb"]
        if not hasattr(mesh, "compute_normals"):
            mesh = mesh.extract_surface()
        split = mesh.compute_normals(cell_normals=False, split_vertices=True, feature_angle=kw["feature_angle"])
        normals = np.abs(np.asarray(split.point_data["Normals"]))
        assert np.allclose(np.sort(normals, 1), [0, 0, 1], atol=1e-5)  # every corner as its face
        colours = {tuple(c) for c in np.asarray(split["rgb"])}
        assert colours == {(200, 80, 60), (60, 90, 200)} if alpha is None else len(colours) == 1
    assert sorted(kw.get("opacity", 1.0) for _m, kw in made) == pytest.approx([1.0] if alpha is None else [0.4, 1.0])
    assert len(sd.mesh_vertices) == 16  # what the picks and the selections read: as it was


@pytest.mark.parametrize("kind", ["model", "tin"])
def test_a_photogrammetric_mesh_is_drawn_as_before(kind):
    ((_mesh, kw),) = _drawn(_wall(kind))
    assert kw == {"scalars": "rgb", "rgb": True, "smooth_shading": True}


def test_the_other_renderer_has_a_normal_per_face():
    """The software view: a face of a box is of one brightness, and the next one of another."""
    from pyarchinit_photogrammetry.gui.scene import sample_mesh_colors

    sd = _wall("proxies")
    sd.mesh_colors[:] = 200
    pts, cols = sample_mesh_colors(sd, n=20_000)
    front = (np.abs(pts[:, 1] + 0.25) < 1e-4) & (np.abs(pts[:, 2]) < 0.99)
    top = (np.abs(pts[:, 2] - 1) < 1e-4) & (np.abs(pts[:, 1]) < 0.24)
    assert np.ptp(cols[front].astype(int)) <= 1 and np.ptp(cols[top].astype(int)) <= 1
    assert abs(int(cols[front][0, 0]) - int(cols[top][0, 0])) > 20
