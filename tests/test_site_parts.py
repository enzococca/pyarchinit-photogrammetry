"""The elements of the 3D view of a site one by one: what each is called (the record of the unit, a plugin, the plan), the
separate pieces of a unit, and the page that hides and shows them."""
from __future__ import annotations

import json
import os

import numpy as np
import pytest
from test_site_golden import _volumes_document
from test_site_records import SITE

from pyarchinit_photogrammetry.io import site_plugins, site_volumes


def _wall(x0, y0, x1, y1, z=(100.0, 101.0)):
    import trimesh

    return trimesh.creation.box(bounds=[[x0, y0, z[0]], [x1, y1, z[1]]])


def _joined(*meshes):
    import trimesh

    return trimesh.util.concatenate(list(meshes))


def _add(ch, us, mesh, tipo="US", **more):
    mesh.export(ch.data_dir / "proxies" / f"{tipo}{us}.ply")
    lo, hi = mesh.bounds
    entry = {"name": f"{tipo}{us}", "us": str(us), "area": "1", "tipo": tipo, "sito": SITE,
             "file": f"proxies/{tipo}{us}.ply", "volume_m3": round(float(mesh.volume), 4), "area_m2": 1.0,
             "z_top": [float(hi[2])] * 2, "z_bottom": [float(lo[2])] * 2, **more}
    ch.meta["proxies"].append(entry)
    return entry


def _row(us, tipo="US", **columns):
    return {"sito": SITE, "area": "1", "us": str(us), "unita_tipo": tipo, **columns}


def _volumes(site) -> dict:
    return {v["key"]: v for v in json.loads((site / "data" / "proxies.json").read_text(encoding="utf-8"))["volumes"]}


# ------------------------------------------------------------------------------------------------ the pieces of a unit
def test_the_pieces_of_a_unit_are_those_apart_on_the_ground():
    """Two walls apart are two pieces, the largest first; blocks that touch or overlap are one, and a crumb goes with
    the piece nearest to it; every face is in one piece; a unit in one piece has none."""
    long, short = _wall(0, 0, 6, 1), _wall(0, 4, 3, 5)
    assert site_volumes.pieces(long) == []
    assert site_volumes.pieces(_joined(long, _wall(5.5, 0.2, 8, 0.8), _wall(0, 0, 1, 1, (101.0, 102.0)))) == []
    crumb = _wall(0.0, 5.3, 0.1, 5.4)
    mesh = _joined(short, crumb, long)
    found = site_volumes.pieces(mesh)
    assert len(found) == 2
    assert sorted(np.concatenate([p["faces"] for p in found]).tolist()) == list(range(len(mesh.faces)))
    boxes = [mesh.triangles[p["faces"]].reshape(-1, 3) for p in found]
    assert boxes[0][:, 1].max() == 1.0 and boxes[1][:, 1].max() == pytest.approx(5.4)
    assert [p["area"] for p in found] == pytest.approx([6.0, 3.01])


def test_the_pieces_of_a_unit_in_the_site(tmp_path):
    """A measured unit in pieces has a node for each in proxies.glb, named in ``parts``; its other fields are those of the
    unit. A hypothesis is one element whatever its solids, and a unit in one piece is written as before."""
    from test_site_volumes import _glb_meshes

    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    _add(ch, 20, _joined(_wall(1006, 5000, 1010, 5001), _wall(1006, 5004, 1008, 5005)), "USM")
    _add(ch, 3, _joined(_wall(1012, 5000, 1013, 5001), _wall(1012, 5004, 1013, 5005)), "USVs")
    doc.save()
    site = doc.export_site(tmp_path / "site", products=("proxies",)).parent
    volumes = _volumes(site)
    assert volumes["USM20"]["parts"] == [{"node": "USM20#1", "area_m2": 4.0}, {"node": "USM20#2", "area_m2": 2.0}]
    assert volumes["USM20"]["volume_m3"] == 6.0
    assert [k for k, v in volumes.items() if "parts" in v] == ["USM20"]
    meshes = _glb_meshes(site / "data" / "proxies.glb")
    assert sorted(meshes) == ["US12", "US14", "USM20#1", "USM20#2", "USVs3"]
    size = {k: np.ptp(v[0], axis=0)[0] for k, v in meshes.items()}
    assert size["USM20#1"] == pytest.approx(4.0) and size["USM20#2"] == pytest.approx(2.0)


def test_the_pieces_that_count():
    """A hundred and fifty blocks alike are as many pieces; a pillar of a quarter of a square metre beside a large floor
    is one; of more than PIECE_MANY the smallest go with the nearest, and how many is said. No solid, none."""
    import trimesh

    many = _joined(*[_wall(2 * i, 0, 2 * i + 1, 1) for i in range(150)])
    assert len(site_volumes.pieces(many)) == 150
    floor = _wall(0, 0, 30, 30)
    found = site_volumes.pieces(_joined(floor, _wall(31, 0, 31.5, 0.5), _wall(31, 2, 31.4, 2.4)))
    assert [p["area"] for p in found] == pytest.approx([900.16, 0.25])  # the stone of 40 cm went with the floor
    joined = []
    row = _joined(*[_wall(2 * i, 0, 2 * i + 1, 1.0 if i % 70 else 0.9) for i in range(site_volumes.PIECE_MANY + 3)])
    found = site_volumes.pieces(row, joined)
    assert len(found) == site_volumes.PIECE_MANY and joined == [3]
    assert sum(p["area"] for p in found) == pytest.approx(site_volumes.PIECE_MANY + 3 - 0.3)
    assert site_volumes.pieces(trimesh.Trimesh()) == []
    broken = _joined(_wall(0, 0, 1, 1), _wall(3, 0, 4, 1))
    broken.vertices[0] = np.nan
    assert site_volumes.pieces(broken) == []


def test_the_plan_of_a_piece_is_that_of_its_triangles():
    """Joined from its outline when the triangles that look up cover it once, from all of them when they overlap."""
    import shapely

    from pyarchinit_photogrammetry.archaeo.proxies import prism_mesh, surfaces

    there = np.ones((8, 8), bool)
    there[2:6, 2:6] = False
    ring = prism_mesh(*surfaces(np.full((8, 8), 101.0), np.full((8, 8), 100.0)), there, 0.0, 4.0, 0.5, -0.5)
    for mesh, area in ((_wall(0, 0, 3, 1), 3.0), (_arch(), 4.0), (ring, 12.0)):
        points = np.asarray(mesh.vertices)[:, :2]
        plan = site_volumes._footprint(points[mesh.faces], np.asarray(mesh.faces), points)
        assert plan.area == pytest.approx(area) and shapely.is_valid(plan)


def _arch():
    """A closed solid with a part over another: an L standing on its side, its foot under its arm."""
    import trimesh

    side = [(0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (3, 2), (3, 3), (0, 3)]
    front = [(x, 0.0, z) for x, z in side] + [(x, 1.0, z) for x, z in side]
    cap = [(0, 1, 3), (1, 2, 3), (0, 3, 4), (0, 4, 7), (4, 5, 6), (4, 6, 7)]
    n = len(side)
    faces = cap + [(c + n, b + n, a + n) for a, b, c in cap]
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, i + n, j + n), (i, j + n, j)]
    mesh = trimesh.Trimesh(front, faces)
    mesh.fix_normals()
    assert mesh.is_watertight and mesh.volume == pytest.approx(4 + 1 + 3)
    return mesh


def _grid_wall(x0, y0, x1, y1, step=0.02):
    """A wall as the program builds it on a DEM, with a top that is not flat."""
    from pyarchinit_photogrammetry.archaeo.proxies import prism_mesh, surfaces

    nx, ny = round((x1 - x0) / step), round((y1 - y0) / step)
    gx, gy = np.meshgrid(np.arange(nx), np.arange(ny))
    top = 101.0 + 0.05 * np.sin(gx / 9.0) * np.cos(gy / 7.0)
    hi, lo = surfaces(top, np.full(top.shape, 100.0))
    return prism_mesh(hi, lo, np.ones(top.shape, bool), x0, y1, step, -step)


def test_near_walls_stay_apart_however_thinned(tmp_path, monkeypatch):
    """Five walls 10 cm apart are five pieces though the unit is thinned hard: each is thinned alone, within the faces
    of the whole, and has the area it was built with."""
    from test_site_volumes import _glb_meshes

    monkeypatch.setattr(site_volumes, "VOLUME_FACES", 2000)
    doc = _volumes_document(tmp_path / "progetto")
    walls = _joined(*[_grid_wall(1006, 5000 + 0.6 * i, 1008, 5000.5 + 0.6 * i) for i in range(5)])
    assert len(walls.faces) > 20_000
    _add(doc.chunk, 20, walls, "USM")
    doc.save()
    site = doc.export_site(tmp_path / "site", products=("proxies",)).parent
    parts = _volumes(site)["USM20"]["parts"]
    assert [p["area_m2"] for p in parts] == [1.0] * 5
    meshes = {k: v for k, v in _glb_meshes(site / "data" / "proxies.glb").items() if k.startswith("USM20")}
    assert sorted(meshes) == [f"USM20#{k}" for k in range(1, 6)]
    assert sum(len(v[1]) for v in meshes.values()) <= 1.1 * 2000
    for positions, _faces, *_ in meshes.values():
        assert np.ptp(positions, axis=0)[:2] == pytest.approx([2.0, 0.5], abs=0.03)


def _rough(mesh, noise, seed):
    """``mesh`` with each vertex moved by ``noise`` metres: sides not upright, as those measured from photographs."""
    mesh = mesh.copy()
    mesh.vertices = np.asarray(mesh.vertices) + np.random.default_rng(seed).normal(0, noise, (len(mesh.vertices), 3))
    return mesh


def _stone(x, y, seed):
    """A closed rounded block, its surface uneven: parts of it overhang."""
    import trimesh

    ball = trimesh.creation.icosphere(subdivisions=4)
    v = np.asarray(ball.vertices)
    bumps = 1 + 0.08 * np.sin(5 * v[:, 0] + seed) * np.cos(7 * v[:, 1]) + 0.05 * np.sin(9 * v[:, 2])
    ball.vertices = np.sign(v) * np.abs(v) ** 0.6 * bumps[:, None] * [0.9, 0.45, 0.5] + [x, y, 100.5]
    return ball


@pytest.mark.parametrize("noise", [0.0005, 0.002, 0.005, 0.02])
def test_walls_with_rough_sides_are_parted(noise):
    walls = [_wall(0, 2 * i, 4, 2 * i + 1).subdivide().subdivide().subdivide() for i in range(3)]
    for seed in range(4):
        found = site_volumes.pieces(_rough(_joined(*walls), noise, seed))
        assert len(found) == 3
        assert [p["area"] for p in found] == pytest.approx([4.0] * 3, abs=0.6)


def test_uneven_blocks_are_parted():
    for noise in (0.0, 0.003):
        mesh = _rough(_joined(*[_stone(3 * i, 0, i) for i in range(3)]), noise, 1)
        assert len(site_volumes.pieces(mesh)) == 3


def test_loose_triangles_are_the_same_solid():
    import trimesh

    mesh = _joined(_wall(0, 0, 4, 1).subdivide(), _wall(0, 2, 4, 3).subdivide())
    loose = trimesh.Trimesh(mesh.triangles.reshape(-1, 3), np.arange(3 * len(mesh.faces)).reshape(-1, 3), process=False)
    assert [p["faces"].tolist() for p in site_volumes.pieces(loose)] == \
        [p["faces"].tolist() for p in site_volumes.pieces(mesh)]


def test_a_unit_that_stays_whole_is_said(tmp_path, monkeypatch):
    """Whatever the reason: the parting that fails, or a piece that cannot be thinned."""
    doc = _volumes_document(tmp_path / "progetto")
    _add(doc.chunk, 20, _joined(_grid_wall(1006, 5000, 1008, 5000.5), _grid_wall(1006, 5002, 1008, 5002.5)), "USM")
    doc.save()

    def build(name):
        path = doc.export_site(tmp_path / name, products=("proxies",))
        assert "parts" not in _volumes(path.parent)["USM20"]
        return json.loads(path.read_text(encoding="utf-8"))["build"]["notes"]

    with monkeypatch.context() as m:
        m.setattr(site_volumes, "pieces", lambda *_a: 1 / 0)
        assert any("USM20 in one piece" in n for n in build("one"))
    thin, whole = site_volumes.thin_volume, len(_grid_wall(0, 0, 2, 0.5).faces) * 2
    monkeypatch.setattr(site_volumes, "VOLUME_FACES", 2000)
    monkeypatch.setattr(site_volumes, "thin_volume",
                        lambda mesh, t: thin(mesh, t) if len(mesh.faces) in (12, whole) else (None, "dropped"))
    assert any("USM20 in one piece" in n for n in build("two"))


def test_many_pieces_with_few_faces(tmp_path, monkeypatch):
    """A budget smaller than twelve faces a piece does not lose the pieces, boxes or walls built on a DEM."""
    doc = _volumes_document(tmp_path / "progetto")
    _add(doc.chunk, 20, _joined(*[_wall(1006 + 2 * i, 5000, 1007 + 2 * i, 5001) for i in range(120)]), "USM")
    _add(doc.chunk, 21, _joined(*[_grid_wall(1006 + 2 * i, 5004, 1007.5 + 2 * i, 5004.3, 0.1) for i in range(90)]), "USM")
    doc.save()
    for faces in (995, 497):
        monkeypatch.setattr(site_volumes, "VOLUME_FACES", faces)
        volumes = _volumes(doc.export_site(tmp_path / f"site{faces}", products=("proxies",)).parent)
        assert len(volumes["USM20"]["parts"]) == 120 and len(volumes["USM21"]["parts"]) == 90


def test_the_faces_of_a_unit_parted_among_its_pieces():
    assert site_volumes._shares([12, 12], 2000) == [12, 12]
    shares = site_volumes._shares([12, 100_000, 10_000], 2012)
    assert shares[0] == 12 and shares[1] > shares[2] > 400 and sum(shares) <= 2012
    assert site_volumes._shares([12] * 5 + [5000], 12) == [12] * 6


# ------------------------------------------------------------------------------------------------ what each is called
def _names(chunk, site):
    return [{"kind": "unit_names", "id": "em", "units": [
        {"tipo": "USVs", "us": 5, "title": {"it": "Tetto", "en": "Roof"}, "family": {"it": "Coperture", "en": "Roofs"}},
        {"tipo": "USVs", "us": "6", "area": "2", "title": "Di un'altra area"},
        {"us": "12", "title": "Nome del plugin"}, {"us": "14", "title": "  "}, {"title": "senza numero"}, "nulla"]}]


def test_what_an_element_is_called(tmp_path):
    """The definition of its record, else what a plugin says, else the name written with its polygon; no name is made
    up, and without any the site is the one of before."""
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    for us in (5, 6):
        _add(ch, us, _wall(1006 + us, 5000, 1007 + us, 5001), "USVs")
    ch.meta["drawings"]["units"][1]["attributes"] = {"nome": "Muro\n  di  cinta", "disegnatore": "Persona Finta"}
    doc.save()
    plain = _volumes(doc.export_site(tmp_path / "plain", products=("proxies",)).parent)
    assert not any("name" in v or "family" in v for v in plain.values())  # the plan is not published: nor its names
    rows = [_row(12, d_stratigrafica="Strato", d_interpretativa="Crollo", schedatore="Persona Finta"),
            _row(6, "USVs", d_interpretativa="Scala")]
    entry = site_plugins.register(_names, owner="em", with_site=True)
    try:
        site = doc.export_site(tmp_path / "site", products=("units", "proxies"), unit_records=rows).parent
        bare = doc.export_site(tmp_path / "bare", products=("units", "proxies")).parent
    finally:
        site_plugins.unregister(entry)
    volumes = _volumes(site)
    assert {k: v.get("name") for k, v in volumes.items()} == {
        "US12": "Strato", "US14": "Muro di cinta", "USVs5": {"it": "Tetto", "en": "Roof"}, "USVs6": "Scala"}
    assert {k: v["family"] for k, v in volumes.items() if "family" in v} == {
        "USVs5": {"it": "Coperture", "en": "Roofs"}}
    assert _volumes(bare)["US12"]["name"] == "Nome del plugin" and "name" not in _volumes(bare)["USVs6"]
    assert "Persona Finta" not in (site / "data" / "proxies.json").read_text(encoding="utf-8")


def test_the_same_number_in_another_site_is_another_unit(tmp_path):
    """The name of a volume is that of its own unit: not the one written with the polygon of the same number in another
    site, nor the one a plugin gives for another site."""
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    units = ch.meta["drawings"]["units"]  # US 12 and US 14
    other = {**units[0], "sito": "Altro sito", "attributes": {"nome": "Pozzo di un altro sito"}}
    units[0]["attributes"] = {"nome": "Strato"}
    units.insert(0, other)
    doc.save()

    def names(_chunk):
        return [{"kind": "unit_names", "id": "em", "units": [
            {"us": "14", "sito": "Altro sito", "title": "Fossa di un altro sito", "family": "Fosse"},
            {"us": "14", "sito": f" {SITE} ", "title": "Muro"}]}]

    entry = site_plugins.register(names, owner="em")
    try:
        volumes = _volumes(doc.export_site(tmp_path / "site", products=("units", "proxies")).parent)
    finally:
        site_plugins.unregister(entry)
    assert {k: v.get("name") for k, v in volumes.items()} == {"US12": "Strato", "US14": "Muro"}
    assert "family" not in volumes["US14"]


def test_unit_names_that_are_not_a_list_are_left_out(tmp_path):
    doc = _volumes_document(tmp_path / "progetto")
    entry = site_plugins.register(lambda _chunk: [{"kind": "unit_names", "id": "em", "units": {"us": "12"}}], owner="em")
    try:
        path = doc.export_site(tmp_path / "site", products=("proxies",))
    finally:
        site_plugins.unregister(entry)
    notes = json.loads(path.read_text(encoding="utf-8"))["build"]["notes"]
    assert any("unit names em: 'units' is not a list" in n for n in notes), notes


# ------------------------------------------------------------------------------------------------ the page
def _parts_document(tmp_path):
    """Two measured units - US 12, and USM 20 in two pieces - and hypotheses USVs 2, 5 (with a look) and 10, each apart
    from the others."""
    from test_site_reconstructions import _give_look

    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    _add(ch, 20, _joined(_wall(1006, 5000, 1010, 5001), _wall(1006, 5004, 1008, 5005)), "USM")
    for us in (10, 5, 2):
        _add(ch, us, _wall(1000 + us, 5008, 1001 + us, 5009), "USVs")
    del ch.meta["proxies"][1]  # US 14
    _give_look(ch, next(e for e in ch.meta["proxies"] if e["us"] == "5"))
    doc.save()
    return doc


NAMES = {"12": "Strato", "20": "Muri", "2": "Architrave", "5": "Tetto", "10": "Scala"}
ROWS = [_row(us, {"12": "US", "20": "USM"}.get(us, "USVs"), d_stratigrafica=name) for us, name in NAMES.items()]


def _open(browser, url):
    browser.call("Page.navigate", {"url": url})
    browser.wait("window.ppgSite && ppgSite.state.view3d && ppgSite.state.view3d.ready()"
                 " && ['ready', 'error'].includes(document.documentElement.dataset.state)", 60)


def _press(browser, selector):
    """A real click in the middle of the element: it must be there to be pressed, with nothing over it."""
    x, y = browser.js(f"""(() => {{ const e = document.querySelector({selector!r}); e.scrollIntoView({{block: 'center'}});
      const r = e.getBoundingClientRect(); const at = [r.left + r.width / 2, r.top + r.height / 2];
      const top = document.elementFromPoint(...at);
      if (!e.contains(top) && !(top && top.contains(e))) throw new Error('covered: ' + {selector!r});
      return at; }})()""")
    browser.click(x, y)


ROWS_SHOWN = "[...document.querySelectorAll('#layers .part-name')].map((b) => b.firstElementChild.className === 'swatch'" \
             " ? b.children[1].textContent : b.children[0].textContent)"
SHOWN = "(({looks, volumes}) => [...looks, ...volumes].sort())(ppgSite.state.view3d.visibleKeys())"
BOX = "((b) => b.indeterminate ? 'some' : b.checked)(document.querySelector('#layers {} input'))"
PICK = ("((p) => p && p.volume ? p.volume.id : null)"
        "(ppgSite.state.view3d.pick(...ppgSite.state.view3d.project({}, {}, {})))")


def test_the_elements_one_by_one_in_the_page(tmp_path):
    """The list of the 3D view names every element, in the order of the numbers, the remains and the hypotheses apart;
    a box hides its volume and its look, which no click and no measure finds any more and which leave the memory; the
    box of a group has three states; a piece of a unit is hidden alone; an element clicked on the model has Hide and
    Only this; what is hidden is said over the model with the way back; it lasts through a reload, and the language."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc = _parts_document(tmp_path)
    site = doc.export_site(tmp_path / "site", products=("proxies", "looks"), unit_records=ROWS).parent
    every = ["US12", "USM20", "USVs10", "USVs2", "USVs5"]
    look = "ppgSite.state.view3d.models.find((m) => m.looks).looks.get('USVs5')"
    bar = "document.querySelector('#view3d .part-bar').innerText.replace(/\\s+/g, ' ').trim()"
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=(1180, 820))
        url = f"http://127.0.0.1:{port}/?view=3d&lang=it"
        try:
            _open(browser, url)
            assert browser.js(ROWS_SHOWN) == [
                "Resti", "US 12 - Strato", "USM 20 - Muri",
                "Ipotesi", "USVs 2 - Architrave", "USVs 5 - Tetto", "USVs 10 - Scala"]
            assert browser.js(SHOWN) == every
            assert browser.js("document.querySelector('#view3d .part-bar').hidden") is True
            # the roof: its look, seen and clicked before, then neither
            roof = "5.5, 8.5, 1.0"
            x, y, z = browser.js("(() => { const b = " + look + ".object; const v = ppgSite.state.view3d;"
                                 " const c = v.controls.target.clone(); b.updateWorldMatrix(true, true);"
                                 " b.traverse((o) => { if (o.isMesh && !o.userData.twin) { o.geometry.computeBoundingBox();"
                                 " o.geometry.boundingBox.getCenter(c); c.applyMatrix4(o.matrixWorld); } });"
                                 " return [c.x + v.centre.x, c.y + v.centre.y, c.z + v.centre.z]; })()")
            assert browser.js(PICK.format(x, y, z)) == "USVs5", roof
            card = "ppgSite.state.view3d.renderer.info.memory.textures"
            browser.wait(f"{card} > 0", 10)
            _press(browser, "#layers [data-volume=USVs5] input")
            assert browser.js(SHOWN) == ["US12", "USM20", "USVs10", "USVs2"]
            assert browser.js(PICK.format(x, y, z)) is None
            browser.wait(f"{card} === 0", 10)
            assert browser.js(bar) == "1 nascosto Mostra tutto"
            group = '[data-group="#hypotheses"]'
            assert browser.js(BOX.format(group)) == "some" and browser.js(BOX.format("[data-layer=volumes]")) == "some"
            # nor as its volume, nor alone in the reconstruction
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            assert browser.js(SHOWN) == ["US12", "USM20", "USVs10", "USVs2"]
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            browser.js("ppgSite.setMode('reconstruction')")
            assert browser.js(SHOWN) == ["USVs10", "USVs2"]
            assert browser.js(ROWS_SHOWN) == ["USVs 2 - Architrave", "USVs 5 - Tetto", "USVs 10 - Scala"]
            browser.js("ppgSite.setMode('remains')")
            assert browser.js(SHOWN) == ["US12", "USM20"]
            assert browser.js("document.querySelector('#view3d .part-bar').hidden") is True  # nothing of these is hidden
            browser.js("ppgSite.setMode('both')")
            # a group half hidden: shown whole first, then hidden whole
            _press(browser, f"#layers {group} input")
            assert browser.js(SHOWN) == every and browser.js(BOX.format(group)) is True
            _press(browser, f"#layers {group} input")
            assert browser.js(SHOWN) == ["US12", "USM20"] and browser.js(BOX.format(group)) is False
            assert browser.js(bar) == "3 nascosti Mostra tutto"
            _press(browser, "#view3d .part-bar [data-part=all]")
            assert browser.js(SHOWN) == every and browser.js("document.querySelector('#view3d .part-bar').hidden") is True

            # on the model: the second wall of USM 20, hidden alone
            px, py = browser.js("ppgSite.state.view3d.project(...((m) => { m.geometry.computeBoundingBox();"
                                " const v = ppgSite.state.view3d; const c = v.controls.target.clone();"
                                " m.geometry.boundingBox.getCenter(c); m.localToWorld(c);"
                                " return [c.x + v.centre.x, c.y + v.centre.y, c.z + v.centre.z]; })"
                                "(ppgSite.state.view3d.models.find((m) => m.volumes).volumes.get('USM20#2').mesh))")
            browser.click(px, py)
            browser.wait("document.querySelector('#info .record') !== null", 10)
            assert browser.js(bar) == "USM 20 - Muri, parte 2 Nascondi Solo questo"
            assert browser.js("document.querySelector('#info .part-buttons').innerText.trim().split(/\\s*\\n\\s*/)") == [
                "Nascondi", "Solo questo"]
            _press(browser, "#view3d .part-bar [data-part=hide]")
            browser.wait(f"{bar} === 'USM 20 - Muri, parte 2 Mostra Solo questo 1 nascosto Mostra tutto'", 5)
            assert browser.js(SHOWN) == every  # its first wall is there
            assert browser.js("ppgSite.state.view3d.models.find((m) => m.volumes).volumes.get('USM20#2').mesh.visible") \
                is False
            assert browser.js(BOX.format("[data-volume=USM20]")) == "some"
            assert browser.js("document.activeElement.dataset.part") == "hide"  # the keyboard stays where it was
            # its pieces in the list, folded at first
            assert browser.js("document.querySelector('#layers [data-piece]')") is None
            _press(browser, "#layers [data-volume=USM20] .part-fold")
            assert browser.js(BOX.format('[data-piece="USM20#2"]')) is False
            assert browser.js("document.querySelector('#layers [data-piece=\"USM20#2\"] .part').className") == "part off on"
            assert "parte 2 · 2 m²" in browser.js("document.getElementById('layers').innerText")

            # an element chosen in the list, shown alone
            _press(browser, "#layers [data-volume=USVs10] .part-name")
            browser.wait("(document.querySelector('#info .record') || {innerText: ''}).innerText.includes('Scala')", 10)
            assert "X (m)" not in browser.js("document.getElementById('info').innerText")
            _press(browser, "#info [data-part=only]")
            assert browser.js(SHOWN) == ["USVs10"]
            assert browser.js(bar) == "USVs 10 - Scala Nascondi Solo questo 4 nascosti Mostra tutto"

            # kept: the choices are there after a reload, and a look hidden is not even read
            browser.requests.clear()
            _open(browser, url)
            assert browser.js(SHOWN) == ["USVs10"] and browser.js(bar) == "4 nascosti Mostra tutto"
            assert not [u for u in browser.requests if "/looks/" in u and u.endswith(".glb")]
            # on the plan too: no picture of the hidden look, and the way back
            browser.js("ppgSite.setTab('plan')")
            assert browser.js("document.querySelector('#layers .part-hidden') !== null") is True
            _press(browser, "#layers .part-hidden button")
            assert browser.js("ppgSite.state.recon.plan.map((p) => p.layer.getVisible())") == [True]
            browser.js("ppgSite.setTab('3d')")
            browser.wait("ppgSite.state.view3d.ready()", 20)
            assert browser.js(SHOWN) == every
            assert browser.js("Object.keys(window.localStorage).filter((k) => k.startsWith('ppg-site-looks'))") == []

            browser.js("document.getElementById('language').click()")
            _press(browser, "#layers [data-volume=USVs2] input")
            assert browser.js(bar) == "1 hidden Show all"
            assert browser.js(ROWS_SHOWN)[0] == "Remains"
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def _two_dates(tmp_path):
    """Two dates, a chunk each, with hypotheses; the units of the first in two phases, its US 12 and USVs 5 in one."""
    doc = _parts_document(tmp_path)
    one = doc.chunk
    two = doc.add_chunk("Saggio 2")
    two.crs = one.crs
    two.meta["proxies"] = []
    (two.data_dir / "proxies").mkdir(parents=True, exist_ok=True)
    _add(two, 30, _wall(1000, 5000, 1002, 5002))
    _add(two, 31, _wall(1004, 5000, 1006, 5002), "USVs")
    one.meta["date"], two.meta["date"] = "2020-05-01", "2024-05-01"
    doc.save()
    return doc


def _two_phases(chunk):
    if chunk.label != "Saggio 1":
        return []
    return [{"kind": "unit_groups", "id": "fasi", "title": {"it": "Fasi", "en": "Phases"}, "groups": [
        {"name": "Fase 1", "title": "Fase 1", "colour": "#336699",
         "units": [{"tipo": "US", "us": "12"}, {"tipo": "USVs", "us": "5"}]},
        {"name": "Fase 2", "title": "Fase 2", "colour": "#993333",
         "units": [{"tipo": "USM", "us": "20"}, {"tipo": "USVs", "us": "2"}, {"tipo": "USVs", "us": "10"}]}]}]


def test_only_what_is_in_view_can_be_shown_alone(tmp_path):
    """An element marked that the mode, the phase or the date no longer shows has no buttons: Only this would hide all the
    others and show nothing. What a browser kept for elements that are no more, or whose pieces changed, is put right;
    Show all is for what is in view; the focus and the words for a screen reader are kept; a layer the site leaves off
    has its boxes off, and the box of one element shows that one."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc = _two_dates(tmp_path)
    entry = site_plugins.register(_two_phases, owner="em")
    try:
        site = doc.export_site(tmp_path / "site", products=("proxies", "looks"), timeline=True).parent
    finally:
        site_plugins.unregister(entry)
    one, two = [next(d for d in c["layers"] if d["type"] == "volumes")["url"]
                for c in json.loads((site / "site.json").read_text(encoding="utf-8"))["chunks"]]
    only = "document.querySelectorAll('[data-part=only]').length"
    kept = "Object.values(JSON.parse(Object.entries(localStorage).find(([k]) => k.startsWith('ppg-site-looks'))[1]))"
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=(1180, 820))
        url = f"http://127.0.0.1:{port}/?view=3d&lang=it"
        try:
            _open(browser, url)
            browser.js("ppgSite.setEpoch(0)")
            browser.wait("ppgSite.state.epoch === 0 && document.querySelector('#layers [data-volume=USVs5]') !== null", 10)
            choose = "document.querySelector('#layers [data-volume=USVs5] .part-name').click()"
            chosen = "document.querySelector('#info .part-buttons button') !== null"
            # a group of one colour has it at its head; measured units and hypotheses together have each their own
            swatches = "[...document.querySelectorAll('#layers .part-name')].filter((b) => b.querySelector('.swatch'))" \
                       ".map((b) => b.innerText.trim())"
            assert browser.js(swatches) == ["US 12", "USVs 5", "USM 20", "USVs 2", "USVs 10"]
            # the mode
            browser.js(choose)
            browser.wait(chosen, 10)
            assert browser.js(only) == 2
            browser.js("ppgSite.setMode('remains')")
            assert browser.js(only) == 0 and browser.js("document.querySelector('#view3d .part-bar').hidden") is True
            browser.js("ppgSite.setMode('both')")
            assert browser.js(only) == 2
            # the phase
            browser.js("ppgSite.setPhase('Fase 2')")
            assert browser.js(only) == 0
            browser.js("ppgSite.setPhase(null)")
            assert browser.js(only) == 2
            # the date: the mark is gone
            browser.js("ppgSite.setEpoch(1)")
            browser.wait("document.querySelector('#layers [data-volume=USVs31]') !== null", 10)
            assert browser.js(only) == 0 and browser.js("ppgSite.state.view3d.selected()") == []
            browser.js("ppgSite.setEpoch(0)")
            browser.wait("document.querySelector('#layers [data-volume=USVs5]') !== null", 10)
            assert browser.js(only) == 0
            assert browser.js("Object.keys(localStorage).filter((k) => k.startsWith('ppg-site-looks')).length") == 0

            # one node says what is hidden, the same all along
            browser.js("window.said = document.querySelector('[role=status]#parts-said'); 0")
            _press(browser, "#layers [data-volume=USVs5] input")
            assert browser.js("window.said.isConnected && window.said.textContent") == "1 nascosto"
            assert browser.js("document.querySelectorAll('[role=status]#parts-said, .part-hidden [role=status]').length") == 1

            # what a browser kept of another build: a unit that had no pieces, one that had them, one that is no more
            old = json.dumps({one: {"hidden": ["USM20", "US12#2", "US99", "USVs2"]}, two: {"opacity": 1}})
            browser.js(f"localStorage.setItem(ppgSite.state.looksKey, {old!r})")
            _open(browser, url)
            browser.js("ppgSite.setEpoch(0)")
            browser.wait("document.querySelector('#layers [data-volume=USVs5]') !== null", 10)
            shown = "ppgSite.state.view3d.models.find((m) => m.volumes && m.chunk.label === 'Saggio 1')"
            assert browser.js(f"[...{shown}.hidden].sort()") == ["US12", "USM20#1", "USM20#2", "USVs2"]
            assert browser.js(BOX.format("[data-volume=USM20]")) is False
            browser.js("ppgSite.setMode('remains')")
            _press(browser, "#view3d .part-bar [data-part=all]")
            assert browser.js(f"{kept}.map((look) => look.hidden).filter(Boolean)") == [["USVs2"]]  # of the other mode
            browser.js("ppgSite.setMode('both')")
            assert browser.js("window.document.getElementById('parts-said').textContent") == "1 nascosto"

            # on the plan the focus stays in the list
            browser.js("ppgSite.setTab('plan')")
            _press(browser, "#layers .part-hidden button")
            assert browser.js("document.querySelector('#layers .part-hidden')") is None
            assert browser.js("document.getElementById('layers').contains(document.activeElement)") is True

            # a layer the site leaves off
            manifest = json.loads((site / "site.json").read_text(encoding="utf-8"))
            for chunk in manifest["chunks"]:
                for layer in chunk["layers"]:
                    if layer["type"] == "volumes":
                        layer["visible"] = False
            (site / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
            later = (site / "site.json").stat().st_mtime + 60  # else the browser may keep the one of the same second
            os.utime(site / "site.json", (later, later))
            browser.js("localStorage.clear()")
            browser.call("Page.navigate", {"url": url})  # nothing is shown: the view is never ``ready``
            browser.wait("window.ppgSite && ppgSite.state.view3d"
                         " && document.documentElement.dataset.state === 'ready'", 60)
            browser.js("ppgSite.setEpoch(0)")
            browser.wait("document.querySelector('#layers [data-volume=USVs5]') !== null", 10)
            assert browser.js(BOX.format("[data-layer=volumes]")) is False
            _press(browser, "#layers [data-volume=US12] input")
            assert browser.js(f"[...{shown}.volumes.values()].filter((v) => v.mesh.visible).map((v) => v.id)") == ["US12"]
            assert browser.js(f"{shown}.holder.visible") is True
            _press(browser, "#layers [data-layer=volumes] input")
            assert browser.js(BOX.format("[data-layer=volumes]")) is True
            # the choice made there outlasts a reload: all of it shown, then one of it hidden
            for hidden in ([], ["US12"]):
                for us in hidden:
                    _press(browser, f"#layers [data-volume={us}] input")
                browser.call("Page.navigate", {"url": url})
                browser.wait("window.ppgSite && ppgSite.state.view3d"
                             " && document.documentElement.dataset.state === 'ready'", 60)
                browser.js("ppgSite.setEpoch(0)")
                browser.wait("document.querySelector('#layers [data-volume=USVs5]') !== null", 10)
                assert browser.js(f"[...{shown}.hidden]") == hidden and browser.js(f"{shown}.holder.visible") is True
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_the_survey_shows_the_measured_units(tmp_path):
    """With the survey model in view and Volumes off the measured units are not painted over it: they are clicked and named
    all the same, the one marked is painted, their boxes say that the survey shows them. Painted with Volumes on or
    without the model. A number of the list stays on one line beside a long name."""
    from test_site import Browser, _serving, find_browser
    from test_site_reconstructions import _give_look
    from test_site_sharp import _chunk, _flat

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    ch = _chunk(tmp_path, *_flat(300))  # a flat ground with a block in the middle, half a metre high
    (ch.data_dir / "proxies").mkdir(parents=True, exist_ok=True)
    ch.meta["proxies"] = []
    _add(ch, 1, _joined(_wall(1.9, 1.9, 2.9, 4.1, (-0.1, 0.52)), _wall(3.1, 1.9, 4.1, 4.1, (-0.1, 0.52))), "USM")
    _add(ch, 3, _wall(0.2, 0.2, 1.2, 1.2, (-0.1, 0.1)))
    _add(ch, 2, _wall(4.6, 4.6, 5.6, 5.6, (0.0, 1.0)), "USVs")
    _give_look(ch, ch.meta["proxies"][-1])
    ch.document.save()

    def said(_chunk):
        return [{"kind": "unit_names", "id": "n", "units": [
            {"tipo": t, "us": us, "family": f"Una famiglia {f} dal nome molto lungo che va a capo"}
            for t, us, f in (("USM", "1", "a"), ("US", "3", "b"))]}]

    entry = site_plugins.register(said, owner="em")
    try:
        site = ch.document.export_site(tmp_path / "site", products=("model", "proxies", "looks")).parent
    finally:
        site_plugins.unregister(entry)
    view = "ppgSite.state.view3d"
    centre = (f"((id) => {{ const v = {view}; const m = v.models.find((x) => x.volumes).volumes.get(id).mesh;"
              " m.geometry.computeBoundingBox(); const c = v.controls.target.clone(); m.geometry.boundingBox.getCenter(c);"
              " c.z; m.localToWorld(c); return v.project(c.x + v.centre.x, c.y + v.centre.y, c.z + v.centre.z); })")
    hides = "[...document.querySelectorAll('[data-part=hide]')].map((b) => b.disabled)"
    hint = "(() => { const p = document.querySelector('#layers .in-survey'); return Boolean(p) && !p.hidden; })()"
    remains = '[data-group="#remains"]'
    boxes = f"[...document.querySelectorAll('#layers {remains} input')].map((b) => [b.checked, b.disabled])"
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=(1180, 820))
        url = f"http://127.0.0.1:{port}/?view=3d&lang=it"
        try:
            _open(browser, url)
            # not painted: the picture is the one without the layer of the volumes
            assert browser.js(SHOWN) == ["USVs2"]
            at = browser.js(f"{centre}('USM1#1')")
            assert browser.js(f"{view}.pick({at[0]}, {at[1]}).volume.id") == "USM1#1"
            assert browser.js(f"{view}.pick({at[0]}, {at[1]}, {{preferVolumes: false}}).volume") is None  # a measure
            assert browser.js(hint) is True
            assert browser.js(boxes) and all(b == [True, True] for b in browser.js(boxes))
            # clicked: named, painted alone, not to be hidden
            browser.click(*at)
            browser.wait("document.querySelector('#info .part-buttons button') !== null", 10)
            assert browser.js(SHOWN) == ["USM1", "USVs2"] and browser.js(hides) == [True, True]
            assert "USM 1, parte 1" in browser.js("document.querySelector('#view3d .part-bar').innerText")
            assert "rilievo" in browser.js("document.querySelector('#info .part-buttons').innerText")
            _press(browser, "#view3d .part-bar [data-part=only]")
            assert browser.js(SHOWN) == ["USM1"]
            assert browser.js("document.querySelector('.part-hidden').innerText").startswith("1 nascosto")
            # all the hypotheses hidden, the remains in view: some of each
            assert browser.js(BOX.format("[data-layer=volumes]")) == "some"
            _press(browser, "#view3d .part-bar [data-part=all]")
            # in Remains the same, and nothing else to hide: no buttons that do nothing
            browser.js("ppgSite.setMode('remains')")
            assert browser.js(SHOWN) == ["USM1"] and browser.js(hides) == []
            browser.js("ppgSite.setMode('both')")
            browser.js(f"{view}.highlight(null, null)")
            assert browser.js(SHOWN) == ["USVs2"]

            # Volumes on: painted, hidden one by one
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            assert browser.js(SHOWN) == ["US3", "USM1", "USVs2"] and browser.js(hint) is False
            _press(browser, "#layers [data-volume=US3] input")
            assert browser.js(SHOWN) == ["USM1", "USVs2"]
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            # hidden before, in the survey now: seen, so clicked, and not counted among the hidden
            assert browser.js(f"{view}.pick(...{centre}('US3')).volume.id") == "US3"
            assert browser.js("document.querySelector('#view3d .part-bar').hidden") is True
            # the survey off, by its box or at 0 %: painted, the choice kept
            _press(browser, "#layers [data-layer=model] input")
            assert browser.js(SHOWN) == ["USM1", "USVs2"] and browser.js(hint) is False
            assert browser.js(BOX.format("[data-volume=US3]")) is False
            _press(browser, "#layers [data-layer=model] input")
            assert browser.js(SHOWN) == ["USVs2"] and browser.js(hint) is True
            browser.js(f"{view}.setOpacity(0, 0)")
            assert browser.js(SHOWN) == ["USM1", "USVs2"] and browser.js(hint) is False
            browser.js(f"{view}.setOpacity(0, 1)")
            assert browser.js(SHOWN) == ["USVs2"]

            # one line for a number, the name beside it on as many as it takes
            lines = ("[...document.querySelectorAll('#layers .part .count')].map((c) => { const r = document.createRange();"
                     " r.selectNodeContents(c); return r.getClientRects().length; })")
            browser.js("document.querySelectorAll('#layers .part .count').forEach((c) => {"
                       " if (/^[0-9]+$/.test(c.textContent)) c.textContent = '84'; })")
            assert browser.js("[...document.querySelectorAll('#layers .part .count')].some((c) =>"
                              " c.closest('.part').offsetHeight > 40)") is True
            assert set(browser.js(lines)) == {1}
            widths = "[...document.querySelectorAll('#layers .part .count')].map((c) => c.scrollWidth - c.clientWidth)"
            assert max(browser.js(widths)) <= 0
            assert browser.js("Math.max(...[...document.querySelectorAll('#layers .part .count')].map((c) =>"
                              " c.getBoundingClientRect().height))") < 25
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_the_colour_of_a_phase_is_in_the_list(tmp_path):
    """A family of one colour has it at its head when the phase over it, of several, has none; not twice."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    _add(ch, 5, _wall(1008, 5000, 1009, 5001), "USVs")
    _add(ch, 15, _wall(1010, 5000, 1011, 5001))
    _add(ch, 16, _wall(1012, 5000, 1013, 5001))
    doc.save()

    def said(_chunk):
        one = [{"us": "12"}, {"us": "14"}, {"tipo": "USVs", "us": "5"}]
        two = [{"us": "15"}, {"us": "16"}]
        return [{"kind": "unit_groups", "id": "fasi", "title": "Fasi", "groups": [
            {"name": "Fase 1", "title": "Fase 1", "colour": "#336699", "units": one},
            {"name": "Fase 2", "title": "Fase 2", "colour": "#993333", "units": two}]},
            {"kind": "unit_names", "id": "nomi", "units": [
                {"us": "12", "family": "Muri"}, {"us": "14", "family": "Muri"}, {"us": "15", "family": "Fosse"}]}]

    entry = site_plugins.register(said, owner="em")
    try:
        site = doc.export_site(tmp_path / "site", products=("proxies",)).parent
    finally:
        site_plugins.unregister(entry)
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=(1180, 820))
        try:
            _open(browser, f"http://127.0.0.1:{port}/?view=3d&lang=it")
            assert browser.js("[...document.querySelectorAll('#layers .part-name')].filter((b) => b.querySelector('.swatch'))"
                              ".map((b) => [b.querySelector('.swatch').nextElementSibling.textContent,"
                              " b.querySelector('.swatch').style.backgroundColor]).filter(([n]) => n !== 'USVs 5')") == [
                ["Muri", "rgb(51, 102, 153)"], ["Fase 2", "rgb(153, 51, 51)"]]
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_many_elements_for_a_finger(tmp_path):
    """On a tablet and on a phone: many elements are folded at first; every box and button of them is 40 px high at least
    and the page is no wider than the screen; the families a plugin gives are hidden in one go; a site built before
    (no names, no pieces) has its list as well."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    for us in range(1, 11):
        _add(ch, us, _wall(1000 + 2 * us, 5010, 1001 + 2 * us, 5011), "USVs")
    doc.save()

    def names(_chunk):
        return [{"kind": "unit_names", "id": "em", "units": [
            {"tipo": "USVs", "us": us, "title": f"Muro {us}" if us < 8 else "Un tetto dal nome lungo, di tegole e coppi",
             "family": "Muri" if us < 8 else "Tetti"} for us in range(1, 11)]}]

    entry = site_plugins.register(names, owner="em")
    try:
        site = doc.export_site(tmp_path / "site", products=("proxies",)).parent
    finally:
        site_plugins.unregister(entry)
    before = doc.export_site(tmp_path / "before", products=("proxies",)).parent
    small = """[...document.querySelectorAll('#layers .part-check, #layers .parts button, .part-bar button')]
      .map((e) => e.getBoundingClientRect()).filter((r) => r.height < 40 || r.width < 40).length"""
    browser = Browser(executable, tmp_path / "profilo", size=(1180, 820))
    try:
        browser.call("Emulation.setTouchEmulationEnabled", {"enabled": True})
        for width, height in ((1180, 820), (390, 844)):
            browser.call("Emulation.setDeviceMetricsOverride",
                         {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": True})
            with _serving(site) as port:
                _open(browser, f"http://127.0.0.1:{port}/?view=3d&lang=it")
                assert browser.js("matchMedia('(pointer: coarse)').matches") is True
                assert browser.js(ROWS_SHOWN) == ["Resti", "Ipotesi"]
                _press(browser, '#layers [data-group="#hypotheses"] .part-name')
                assert browser.js(ROWS_SHOWN) == ["Resti", "Ipotesi", "Muri", "Tetti"]
                _press(browser, '#layers [data-group="#hypotheses/Tetti"] .part-name')
                _press(browser, '#layers [data-group="#hypotheses/Tetti"] input')
                assert len(browser.js(SHOWN)) == 9
                _press(browser, "#layers [data-volume=USVs9] .part-name")
                browser.wait("document.querySelector('#view3d .part-bar [data-part=only]') !== null", 10)
                assert browser.js(small) == 0
                assert browser.js("document.documentElement.scrollWidth") <= width
                assert browser.js("(({left, right, bottom}) => [left >= 0, right <= innerWidth, bottom < innerHeight])"
                                  "(document.querySelector('#view3d .part-bar').getBoundingClientRect())") == [True] * 3
                if width < 700:  # the name on one line, cut
                    assert browser.js("document.querySelector('.part-marked').getBoundingClientRect().height") < 60
                _press(browser, "#view3d .part-bar [data-part=all]")
                assert len(browser.js(SHOWN)) == 12
        with _serving(before) as port:
            _open(browser, f"http://127.0.0.1:{port}/?view=3d&lang=it")
            _press(browser, '#layers [data-group="#hypotheses"] .part-name')
            assert browser.js(ROWS_SHOWN) == ["Resti", "Ipotesi"] + [f"USVs {us}" for us in range(1, 11)]
        assert not browser.errors, browser.errors
    finally:
        browser.close()
