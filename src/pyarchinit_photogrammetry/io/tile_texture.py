"""A texture of its own for every tile of the model of a web site (:func:`.web.export_3dtiles`).

The texture of the project cannot go on a site as it is. Its pages are many and large (several hundred MB on a
graphics card, whatever part of the model is looked at), and the generic mapping (:mod:`..engine.texturing`) gives
every pair of faces a small cell of its own: neighbours in the image are strangers on the surface, so the image can
be neither made smaller nor read outside the cell of a face. Here the faces of a tile get a new texture:

* **charts** (:func:`layout`): faces that touch and look the same way (ten directions: up, down, eight around) are
  laid flat side by side, every chart with the size of a texel the project has there; large charts are cut in pieces that pack well; a face that another
  one covers in its chart (a fold) goes in a chart of its own. The pieces are packed with a margin around them;
* **colours** (:func:`bake`): the colour of a texel is the one of its own point of the surface, read in the full pages
  of the project (:class:`Source`): on the very face, or, for a model with fewer faces, at the nearest point of the
  model. A texel larger than those of the source is the mean of several points. The texels of no face take the
  colour nearest to them, so that filtering and mipmaps never mix in anything foreign.

A coarser tile is baked from its children, whose textures are filtered already: the work falls by four a level.
Points are cast and looked for with Open3D; coordinates in single precision, around the centre of the tile.
"""
from __future__ import annotations

import cv2
import numpy as np

MARGIN = 2  # texels around a piece: the bilinear filter and the first mipmap stay within the colours of the piece
NEAR = 6  # texels from a piece that take its nearest colour; the rest takes the mean colour of the tile
PIECE = 320  # texels: charts larger than this are cut in pieces about this large
GREY = 14  # levels from 127 a face without a photo is within, in a JPEG page
FILL = 0.5  # of a texture covered by faces, about: what tells the texels a tile needs before its layout is made
SMALL = 12  # faces: a chart smaller than this goes into the chart beside it, where its faces look about the same way
FOLDS = 4  # rounds in which covered faces are moved to other charts
ROWS = 1 << 20  # texels baked at a time
LONGEST = 0.2  # of the side of a texture: a longer face is cut (larger ones pack badly: 0.15 to 0.7 were tried)
MOST_CUTS = 200_000  # faces added by cutting the long ones, at most
_D = np.sqrt(0.5)
DIRECTIONS = np.array([[0, 0, 1], [0, 0, -1], [1, 0, 0], [_D, _D, 0], [0, 1, 0], [-_D, _D, 0], [-1, 0, 0],
                       [-_D, -_D, 0], [0, -1, 0], [_D, -_D, 0]], np.float64)
_PREFER = np.array([1.2] + [1.0] * 9)  # a slope stays with the ground rather than be cut in strips


# ------------------------------------------------------------------------------------------------ charts
def _pairs(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The pairs of faces with an edge in common."""
    def shared(g):
        e = np.sort(np.concatenate([g[:, [0, 1]], g[:, [1, 2]], g[:, [2, 0]]]), axis=1)
        key = e[:, 0] * (int(g.max()) + 1) + e[:, 1]
        order = np.argsort(key, kind="stable")
        same = key[order][1:] == key[order][:-1]
        owner = order % len(g)
        return owner[:-1][same], owner[1:][same]

    if not len(f):
        return np.zeros(0, int), np.zeros(0, int)
    a, b = shared(f)
    if len(a) < len(f):  # vertices written once a face: those in the same place are one
        a, b = shared(np.unique(v, axis=0, return_inverse=True)[1].ravel()[f])
    return a, b


def _components(n: int, a: np.ndarray, b: np.ndarray, label: np.ndarray) -> np.ndarray:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    same = label[a] == label[b]
    g = coo_matrix((np.ones(int(same.sum()), np.int8), (a[same], b[same])), shape=(n, n))
    return connected_components(g, directed=False)[1]


def _directions(v, f, normal, area, a, b) -> np.ndarray:
    """The direction of :data:`DIRECTIONS` every face is laid flat along: the one it looks to, made even among
    neighbours (a rough surface is not cut to crumbs); never one the face looks away from."""
    smooth = normal * area[:, None]
    for _ in range(2):
        at = np.column_stack([np.bincount(f.ravel(), np.repeat(smooth[:, k], 3), minlength=len(v)) for k in range(3)])
        smooth = at[f].sum(1)
    cos = normal @ DIRECTIONS.T
    label = np.argmax((smooth @ DIRECTIONS.T) * _PREFER, axis=1)
    rows = np.arange(len(f))
    away = cos[rows, label] < 0.3
    label[away] = np.argmax(cos[away], axis=1)
    for _ in range(4):  # the crumbs go with what is beside them
        comp = _components(len(f), a, b, label)
        size = np.bincount(comp)[comp]
        moved = False
        for i, j in ((a, b), (b, a)):
            ok = (size[i] < SMALL) & (size[j] > size[i]) & (cos[i, label[j]] > 0.3)
            if ok.any():
                label[i[ok]] = label[j[ok]]
                moved = True
        if not moved:
            break
    return label


def _frames(normal, area, label, comp) -> tuple[np.ndarray, np.ndarray]:
    """The two axes of the plane every chart is laid on: square to the mean normal of its faces when all of them look
    that way (a slope keeps its true size), else to its direction."""
    n = int(comp.max()) + 1
    mean = np.column_stack([np.bincount(comp, normal[:, k] * area, minlength=n) for k in range(3)])
    mean /= np.maximum(np.linalg.norm(mean, axis=1, keepdims=True), 1e-30)
    least = np.full(n, np.inf)
    np.minimum.at(least, comp, (normal * mean[comp]).sum(1))
    first = np.zeros(n, int)
    first[comp] = label
    mean = np.where((least > 0.3)[:, None], mean, DIRECTIONS[first])
    flat = np.abs(mean[:, 2]) > 0.9
    side = np.where(flat[:, None], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0])
    e1 = np.cross(side, mean)
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    return e1, np.cross(mean, e1)


def _shelves(w: np.ndarray, h: np.ndarray, side: int) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Rectangles packed in rows, the highest first: their corners, the width and the height they take
    (the width over ``side`` when one of them is)."""
    total = float((w.astype(np.float64) * h).sum())
    width = max(int(min(side, np.ceil(np.sqrt(total * 1.06)))), int(w.max()))
    x, y = np.zeros(len(w), int), np.zeros(len(w), int)
    cx = cy = row = 0
    ws, hs = w.tolist(), h.tolist()
    for k in np.lexsort((-w, -h)).tolist():
        if cx + ws[k] > width:
            cx, cy, row = 0, cy + row, 0
        if not row:
            row = hs[k]
        x[k], y[k] = cx, cy
        cx += ws[k]
    return x, y, width, cy + row


def _scene(v, f):
    import open3d as o3d

    s = o3d.t.geometry.RaycastingScene()
    s.add_triangles(o3d.core.Tensor(np.ascontiguousarray(v, np.float32)),
                    o3d.core.Tensor(np.ascontiguousarray(f, np.uint32)))
    return s


def _seen(scene, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The face of the layout ``scene`` at every place (-1: none) and its barycentric coordinates there."""
    import open3d as o3d

    rays = np.zeros((len(x), 6), np.float32)
    rays[:, 0], rays[:, 1], rays[:, 2], rays[:, 5] = x, y, 1.0, -1.0
    ans = scene.cast_rays(o3d.core.Tensor(rays))
    face = ans["primitive_ids"].numpy().astype(np.int64)
    face[~np.isfinite(ans["t_hit"].numpy())] = -1
    return face, ans["primitive_uvs"].numpy()


class Layout:
    """Where the faces of a tile lie in its texture: ``uv`` (F, 3, 2) in texels from the top left corner, ``piece``
    (F,) the piece of every face, ``width`` and ``height``, ``size`` (F,) the size of a texel on every face in the units
    of the model, ``grow`` how many times larger than asked they are, to fit."""

    def __init__(self, uv, piece, width, height, size, grow):
        self.uv, self.piece, self.width, self.height = uv, piece, int(width), int(height)
        self.size, self.grow = size, float(grow)
        self._scene = None

    @property
    def texel(self) -> float:
        """The size half of the texels are within: one large face without detail does not count for more than it shows."""
        d1, d2 = self.uv[:, 1] - self.uv[:, 0], self.uv[:, 2] - self.uv[:, 0]
        order = np.argsort(self.size)
        texels = np.cumsum(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])[order])
        return float(self.size[order[min(np.searchsorted(texels, texels[-1] / 2), len(order) - 1)]])

    @property
    def scene(self):
        if self._scene is None:
            flat = np.zeros((3 * len(self.uv), 3), np.float32)
            flat[:, :2] = self.uv.reshape(-1, 2)
            self._scene = _scene(flat, np.arange(len(flat)).reshape(-1, 3))
        return self._scene

    def covered(self) -> np.ndarray:
        """The faces another one lies over."""
        d1, d2 = self.uv[:, 1] - self.uv[:, 0], self.uv[:, 2] - self.uv[:, 0]
        large = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) > 0.1  # smaller ones have no texel to lose
        out = np.zeros(len(self.uv), bool)
        for w in ((1 / 3, 1 / 3, 1 / 3), (0.8, 0.1, 0.1), (0.1, 0.8, 0.1), (0.1, 0.1, 0.8)):
            p = np.einsum("k,nkj->nj", np.array(w), self.uv)
            out |= _seen(self.scene, p[:, 0], p[:, 1])[0] != np.arange(len(p))
        return out & large


def layout(v: np.ndarray, f: np.ndarray, size, side: int, grow: float = 1.0) -> Layout:
    """The faces ``f`` of the vertices ``v`` laid flat in a texture of at most ``side`` texels a side, with texels of
    ``size`` (one, or (F,) one a face: every chart has the mean of its faces), ``grow`` times larger, or as much as it
    takes for them to fit (:attr:`Layout.grow`)."""
    size = np.broadcast_to(np.asarray(size, np.float64), (len(f),))
    v, f = np.asarray(v, np.float64), np.asarray(f, np.int64)
    normal = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    length = np.linalg.norm(normal, axis=1)
    area = np.maximum(0.5 * length, 1e-30)
    normal = np.where(length[:, None] > 1e-30, normal / np.maximum(length, 1e-30)[:, None], [0.0, 0.0, 1.0])
    a, b = _pairs(v, f)
    label = _directions(v, f, normal, area, a, b)
    comp = _components(len(f), a, b, label)
    for fold in range(FOLDS + 1):
        e1, e2 = _frames(normal, area, label, comp)
        tri = v[f]
        flat = np.stack([np.einsum("nkj,nj->nk", tri, e1[comp]), np.einsum("nkj,nj->nk", tri, e2[comp])], axis=-1)
        n = int(comp.max()) + 1
        low = np.full((n, 2), np.inf)
        np.minimum.at(low, comp, flat.min(1))
        flat -= low[comp][:, None]
        chart = np.sqrt(np.bincount(comp, area) / np.bincount(comp, area / size ** 2))[comp]
        flat /= chart[:, None, None]
        for _ in range(40):
            out = _packed(flat, comp, chart, grow, side)
            if out.width <= side and out.height <= side:
                break
            grow *= max(1.02, np.sqrt(out.width * out.height / side ** 2) * 1.005, out.width / side)
        if fold == FOLDS:
            break
        under = out.covered()
        if not under.any():
            break
        label = label.copy()
        if fold == FOLDS - 1:  # what is still folded: every face alone
            comp = np.where(under, n + np.arange(len(f)), comp)
        else:
            again = _components(len(f), a, b, np.where(under, n + comp, comp))
            comp = again
        comp = np.unique(comp, return_inverse=True)[1].ravel()
    return out


def _packed(flat: np.ndarray, comp: np.ndarray, chart: np.ndarray, grow: float, side: int) -> Layout:
    """The charts ``comp`` of faces laid flat (``flat`` (F, 3, 2), in texels of ``chart`` (F,)) made ``grow`` times smaller,
    cut in pieces and packed."""
    px = flat / grow
    size = min(PIECE, max(16, side // 3))
    cell = np.floor(px.mean(1) / size).astype(np.int64)
    span = cell.max(0) + 1
    piece = np.unique((comp * span[0] + cell[:, 0]) * span[1] + cell[:, 1], return_inverse=True)[1].ravel()
    n = int(piece.max()) + 1
    low, high = np.full((n, 2), np.inf), np.full((n, 2), -np.inf)
    np.minimum.at(low, piece, px.min(1))
    np.maximum.at(high, piece, px.max(1))
    wh = np.ceil(high - low).astype(int) + 2 * MARGIN
    uv = px - low[piece][:, None] + MARGIN
    tall = wh[:, 1] > wh[:, 0]  # every piece lying down: the rows pack better
    uv = np.where(tall[piece][:, None, None], uv[..., ::-1], uv)
    wh = np.where(tall[:, None], wh[:, ::-1], wh)
    x, y, width, height = _shelves(wh[:, 0], wh[:, 1], side)
    uv += np.column_stack([x, y])[piece][:, None]
    return Layout(uv, piece, -(-width // 4) * 4, -(-height // 4) * 4, chart * grow, grow)


# ------------------------------------------------------------------------------------------------ colours
class Source:
    """A textured surface colours are read from: vertices ``v`` (N, 3) and faces ``f``, the places ``uv`` (F, 3, 2) of
    the corners in ``images`` (RGB) in texels from the top left corner, ``page`` (F,) the image of every face, ``size``
    (F,) the size of a texel on it in the units of the model. ``plain`` (F, bool): the faces with no colour in the images, which
    have that of their vertices, ``colours`` (N, 3)."""

    def __init__(self, v, f, uv, images, page, size, plain=None, colours=None):
        self.v, self.f = np.asarray(v, np.float64), np.asarray(f, np.int64)
        self.uv, self.images, self.page = np.asarray(uv, np.float32), images, np.asarray(page)
        self.size = np.broadcast_to(np.asarray(size, np.float64), (len(self.f),))
        self._scene = None
        self.plain = plain if plain is not None and colours is not None and plain.any() else None
        self.colours = None if self.plain is None else np.asarray(colours)[:, :3]

    def part(self, faces: np.ndarray) -> "Source":
        """The surface of ``faces`` alone, the images shared."""
        used, f = np.unique(self.f[faces], return_inverse=True)
        plain = (None, None) if self.plain is None else (self.plain[faces], self.colours[used])
        return Source(self.v[used], f.reshape(-1, 3), self.uv[faces], self.images, self.page[faces],
                      self.size[faces], *plain)

    def colour(self, face: np.ndarray, u: np.ndarray, w: np.ndarray) -> np.ndarray:
        """The bilinear colour (N, 3) at the barycentric coordinates ``u``, ``w`` (of the second and third corner)."""
        out = self._textured(face, u, w)
        on = np.zeros(0, int) if self.plain is None else np.flatnonzero(self.plain[face])
        if len(on):
            c = self.colours[self.f[face[on]]].astype(np.float32)
            weights = np.stack([1 - u[on] - w[on], u[on], w[on]], 1)
            out[on] = np.clip(np.einsum("nk,nkj->nj", weights, c) + 0.5, 0, 255)
        return out

    def _textured(self, face, u, w) -> np.ndarray:
        from ..engine.visibility import sample

        q = self.uv[face]
        st = q[:, 0] + u[:, None] * (q[:, 1] - q[:, 0]) + w[:, None] * (q[:, 2] - q[:, 0])
        if len(self.images) == 1:
            return sample(self.images[0], st)
        out = np.empty((len(face), 3), np.uint8)
        on = self.page[face]
        for k in np.unique(on):
            s = on == k
            out[s] = sample(self.images[k], st[s])
        return out

    def nearest(self, p: np.ndarray, centre: np.ndarray) -> np.ndarray:
        """The colour of the surface at its points nearest to ``p`` (relative to ``centre``)."""
        return self.colour(*self._closest(p, centre))

    def size_at(self, p: np.ndarray, centre: np.ndarray) -> np.ndarray:
        """The size of a texel at the points of the surface nearest to ``p`` (see :meth:`nearest`)."""
        rows = range(0, len(p), ROWS)
        return np.concatenate([self.size[self._closest(p[r:r + ROWS], centre)[0]] for r in rows])

    def free(self) -> None:
        """The search structure let go (it is large)."""
        self._scene = None

    def _closest(self, p, centre) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        import open3d as o3d

        if self._scene is None:
            self._scene, self._centre = _scene(self.v - centre, self.f), np.asarray(centre, np.float64)
        shift = np.asarray(centre) - self._centre  # made around another centre
        p = p + shift.astype(np.float32) if shift.any() else p
        ans = self._scene.compute_closest_points(o3d.core.Tensor(np.ascontiguousarray(p, np.float32)))
        uv = ans["primitive_uvs"].numpy()
        return ans["primitive_ids"].numpy().astype(np.int64), uv[:, 0], uv[:, 1]


def shortened(v: np.ndarray, f: np.ndarray, longest, most: int | None = None):
    """The faces with an edge over ``longest`` (one length, or (F,) one a face) cut at the middle of their long edges, until none is left: a face as long
    as a wall would have no more texels than one tile. Both faces of an edge are cut at the same place, so nothing opens
    between them, also where each has its own vertex there. ``v`` (N, 3 or more): the columns after the third are halved with the place. Returns the vertices (those
    given, then the new ones), the faces, the face each comes from and its corners there (F, 3, 3: barycentric). With
    more than ``most`` faces to add (default :data:`MOST_CUTS`), ``longest`` is raised."""
    v, f = np.asarray(v, np.float64), np.asarray(f, np.int64)
    parent, at = np.arange(len(f)), np.broadcast_to(np.eye(3), (len(f), 3, 3))
    end = len(f) + (MOST_CUTS if most is None else most)
    longest, grow, one = np.broadcast_to(np.asarray(longest, np.float64), (len(f),)), 1.0, None
    while len(f):
        ends = np.stack([f, f[:, [1, 2, 0]]], -1)  # (F, 3, 2)
        length = np.linalg.norm(v[ends[..., 0], :3] - v[ends[..., 1], :3], axis=-1)
        while True:
            long = length > longest[parent][:, None] * grow
            if long.any():
                if one is None:  # the vertices in the same place are one
                    _p, first, inverse = np.unique(v[:, :3], axis=0, return_index=True, return_inverse=True)
                    one = first[inverse.ravel()]
                ends = np.sort(one[ends], axis=-1)
                key = ends[..., 0] * len(v) + ends[..., 1]
                cut = np.zeros(len(v), bool)
                cut[ends[long]] = True
                near = np.flatnonzero(cut[one[f]].sum(1) > 1)  # the faces that may have one of the edges cut
                long[near] |= np.isin(key[near], np.unique(key[long]))
            if len(f) + int(long.sum()) <= end:
                break
            grow *= 1.25
        hit = np.flatnonzero(long.any(1))
        if not len(hit):
            break
        pairs, number = np.unique(ends[long], axis=0, return_inverse=True)
        middle = np.full(long.shape, -1)
        middle[long] = len(v) + number.ravel()
        one = np.concatenate([one, len(v) + np.arange(len(pairs))])
        v = np.concatenate([v, (v[pairs[:, 0]] + v[pairs[:, 1]]) / 2])
        new_f, new_parent, new_at = [np.delete(f, hit, 0)], [np.delete(parent, hit)], [np.delete(at, hit, 0)]
        cuts = long[hit].sum(1)
        for n in (1, 2, 3):
            rows = hit[cuts == n]
            if not len(rows):
                continue
            # turned so that the cut edges come first: 0-1, then 1-2, then 2-0
            turn = np.argmax(long[rows], 1) if n == 1 else (np.argmin(long[rows], 1) + 1) % 3
            order = (turn[:, None] + np.arange(3)) % 3
            c = np.take_along_axis(f[rows], order, 1)
            m = np.take_along_axis(middle[rows], order, 1)
            b = np.take_along_axis(at[rows], order[..., None], 1)
            corner = np.concatenate([c, m], 1)  # 0-2 the corners, 3-5 the middles
            place = np.concatenate([b, (b + b[:, [1, 2, 0]]) / 2], 1)
            for t in {1: ((0, 3, 2), (3, 1, 2)), 2: ((3, 1, 4), (0, 3, 4), (0, 4, 2)),
                      3: ((0, 3, 5), (3, 1, 4), (5, 4, 2), (3, 4, 5))}[n]:
                new_f.append(corner[:, t])
                new_parent.append(parent[rows])
                new_at.append(place[:, t])
        f, parent, at = np.concatenate(new_f), np.concatenate(new_parent), np.concatenate(new_at)
    return v, f, parent, at


def joined(sources: list[Source]) -> Source:
    """Several surfaces, each with one image, as one."""
    at = np.cumsum([0] + [len(s.v) for s in sources])
    return Source(np.concatenate([s.v for s in sources]), np.concatenate([s.f + a for s, a in zip(sources, at)]),
                  np.concatenate([s.uv for s in sources]), [s.images[0] for s in sources],
                  np.repeat(np.arange(len(sources)), [len(s.f) for s in sources]),
                  np.concatenate([s.size for s in sources]))


def bake(v: np.ndarray, f: np.ndarray, lay: Layout, source: Source, step: float = 1.0, same=None) -> np.ndarray:
    """The texture (H, W, 3) of the faces ``f`` laid out as ``lay``, coloured from ``source``, whose
    texels are ``step`` times smaller. ``same`` (F,): the face of
    the source every face is (the same corners in the same order): its colour is read on it, not looked for."""
    v, f = np.asarray(v, np.float64), np.asarray(f, np.int64)
    centre = (v[f[:, 0]].min(0) + v[f[:, 0]].max(0)) / 2
    tri = (v[f] - centre).astype(np.float32)
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    w, h = lay.width, lay.height
    image = np.zeros((h, w, 3), np.uint8)
    valid = np.zeros((h, w), bool)
    k = int(np.clip(np.round(step), 1, 4))  # points a side of a texel
    rows = max(1, ROWS // (w * k * k))
    at = (np.arange(w * k) + 0.5) / k
    for r in range(0, h, rows):
        m = min(rows, h - r)
        y = np.repeat(r + (np.arange(m * k) + 0.5) / k, w * k)
        face, uv = _seen(lay.scene, np.tile(at, m * k), y)
        on = np.nonzero(face >= 0)[0]
        if not len(on):
            continue
        face, uv = face[on], uv[on]
        if same is not None:
            rgb = source.colour(same[face], uv[:, 0], uv[:, 1])
        else:
            rgb = source.nearest(tri[face, 0] + uv[:, :1] * e1[face] + uv[:, 1:] * e2[face], centre)
        if k == 1:
            image[r:r + m].reshape(-1, 3)[on] = rgb
            valid[r:r + m].reshape(-1)[on] = True
            continue
        full, hit = np.zeros((m * k * w * k, 3), np.float32), np.zeros(m * k * w * k, np.float32)
        full[on], hit[on] = rgb, 1.0
        share = hit.reshape(m, k, w, k).mean((1, 3))
        mean = full.reshape(m, k, w, k, 3).mean((1, 3)) / np.maximum(share, 1e-9)[..., None]
        valid[r:r + m] = share > 0
        image[r:r + m] = np.clip(mean + 0.5, 0, 255)
    return _filled(image, valid)


def _filled(image: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """The texels of no face: the nearest colour as far as :data:`NEAR`, then the mean one."""
    if valid.all() or not valid.any():
        return image
    distance, near = cv2.distanceTransformWithLabels((~valid).astype(np.uint8), cv2.DIST_L2, 5,
                                                     labelType=cv2.DIST_LABEL_PIXEL)
    colour = np.zeros((int(near.max()) + 1, 3), np.uint8)
    colour[near[valid]] = image[valid]
    out = np.where(valid[..., None], image, colour[near])
    out[distance > NEAR] = image[valid].mean(0).astype(np.uint8)
    return out


def unseen(uv: np.ndarray, images: list[np.ndarray], page: np.ndarray) -> np.ndarray:
    """The faces no photo saw: the texture of the project keeps its flat grey (127, see ``engine.texturing``) there,
    uneven beside a colour in a JPEG (:data:`GREY`; the few stones as grey lose nothing with the colour of their points).
    ``uv`` (F, 3, 2) in texels from the top left corner."""
    out = np.ones(len(uv), bool)
    middle = uv.mean(1)
    for k in range(4):  # near the corners and at the middle, on the face
        at = (middle if k == 3 else 0.7 * uv[:, k] + 0.3 * middle).astype(np.int64)
        for n, image in enumerate(images):
            left = np.flatnonzero(out & (page == n))
            x, y = (np.clip(at[left, j], 0, image.shape[1 - j] - 1) for j in (0, 1))
            out[left] = (np.abs(image[y, x].astype(np.int16) - 127) <= GREY).all(1)
    return out


def surface(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """The area of every face."""
    return 0.5 * np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)


def native_texel(v: np.ndarray, f: np.ndarray, uv: np.ndarray, page, sizes) -> float:
    """The size of a texel of the texture of the project on the model, in units of ``v``, on average: ``uv`` (F, 3, 2)
    from 0 to 1, ``page`` the page of every face (None: one), ``sizes`` the (width, height) of every page."""
    uv = np.asarray(uv, np.float64).reshape(-1, 3, 2)
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    px = np.array([float(w) * h for w, h in sizes])
    on = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) * (px[0] if page is None else px[np.asarray(page)])
    return float(np.sqrt(surface(v, f).sum() / max(on.sum(), 1.0)))


def sizes_of_texels(v: np.ndarray, f: np.ndarray, st: np.ndarray, texel: float) -> np.ndarray:
    """The size of a texel wanted on every face, in units of ``v``: as the texture of the project has it there (``st`` (F,
    3, 2): the corners in texels), all by one factor, with as many texels together as the model with ``texel`` all over.

    A face has the detail of the direction its texture is finest along (a wall under an orthophoto has none upwards, and
    all of it sideways), within the texels it takes; its neighbours count with it, by their area."""
    there = np.stack([np.linalg.norm(v[f[:, k]] - v[f[:, k - 1]], axis=1) for k in range(3)], 1)
    point = there.max(1) <= 1e-9 * np.linalg.norm(np.ptp(v, axis=0))  # no size: no detail, whatever its texture has
    st = np.where(point[:, None, None], st[:, :1], st)
    area = np.maximum(surface(v, f), 1e-30)
    d1, d2 = st[:, 1] - st[:, 0], st[:, 2] - st[:, 0]
    dense = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / area
    here = np.stack([np.linalg.norm(st[:, k] - st[:, k - 1], axis=1) for k in range(3)], 1)
    along = (here / np.maximum(there, 1e-30)).max(1) ** 2
    dense = np.minimum(along, np.maximum(4 * dense, (here.max(1) / np.maximum(there.max(1), 1e-30)) ** 2))
    total, weight = (np.bincount(f.ravel(), np.repeat(x, 3), minlength=len(v)) for x in (area * dense, area))
    dense = total[f].sum(1) / weight[f].sum(1)
    mean = (area * dense).sum() / area.sum()
    if not mean > 0:
        return np.full(len(f), float(texel))
    dense = np.maximum(dense, mean * 1e-12)  # of the mean: a face next to nothing has a density without bounds
    return np.sqrt((area * dense).sum() / area.sum() / dense) * texel


def encode(image: np.ndarray, quality: int) -> bytes:
    """``image`` (RGB) as JPEG, from its pixels alone (no tag, no comment)."""
    ok, data = cv2.imencode(".jpg", image[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        raise RuntimeError("the texture of a tile could not be written")
    return data.tobytes()
