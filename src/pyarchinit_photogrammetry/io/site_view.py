"""A picture of what the 3D view of a site shows, for the cards of its first page (:mod:`.site_page`): drawn from the
files of the site (the tiles of the model or of the cloud, the volumes, the looks), without a window nor a graphics
card: rays cast with Open3D on the triangles, the points splatted."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SIZE = (1100, 660)
TILES = 24  # at most: the finest level of the model that does not have more
PITCH = 38.0  # degrees above the horizon
VOLUME = (186, 170, 150)  # a thing without colours of its own


def _tiles(tileset: Path) -> list[Path]:
    """The files of the finest level of a tileset with at most :data:`TILES` of them. With tiles that add to those
    above (``"refine": "ADD"``, the points) the levels above too."""
    root = json.loads(tileset.read_text(encoding="utf-8"))["root"]
    add = root.get("refine") == "ADD"
    level, above = [root], []
    while True:
        below = [c for n in level for c in (n.get("children") or ([] if add else [n]))]
        if not below or len(below) + len(above) > TILES or all(a is b for a, b in zip(below, level)):
            break
        above += level if add else []
        level = below
    return [tileset.parent / n["content"]["uri"] for n in above + level if n.get("content")]


_TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def _matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.asarray(node["matrix"], np.float64).reshape(4, 4).T
    out = np.eye(4)
    x, y, z, w = node.get("rotation") or (0.0, 0.0, 0.0, 1.0)
    out[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    out[:3, :3] *= np.asarray(node.get("scale") or (1.0, 1.0, 1.0))
    out[:3, 3] = node.get("translation") or (0.0, 0.0, 0.0)
    return out


def _read(path: Path) -> list:
    """``(points, faces, uv, image, colours)`` of each thing in the binary glTF ``path`` as the program writes it (one
    buffer, nothing compressed), Z up; ``uv`` from the top of the image, ``faces`` None for points."""
    from PIL import Image

    blob = path.read_bytes()
    size = int.from_bytes(blob[12:16], "little")
    head, data = json.loads(blob[20:20 + size]), memoryview(blob)[28 + size:]

    def part(view: dict) -> memoryview:
        at = view.get("byteOffset", 0)
        return data[at:at + view["byteLength"]]

    def values(number: int) -> np.ndarray:
        a = head["accessors"][number]
        view = head["bufferViews"][a["bufferView"]]
        kind, width = np.dtype(_TYPES[a["componentType"]]), _WIDTH[a["type"]]
        step = view.get("byteStride") or kind.itemsize * width
        out = np.ndarray((a["count"], width), kind, part(view), a.get("byteOffset", 0), (step, kind.itemsize))
        return out / np.iinfo(kind).max if a.get("normalized") else out

    images: dict[int, np.ndarray] = {}

    def image_of(primitive: dict) -> np.ndarray | None:
        if "material" not in primitive:
            return None
        texture = head["materials"][primitive["material"]].get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if texture is None:
            return None
        number = head["textures"][texture["index"]]["source"]
        if number not in images:
            from io import BytesIO

            with Image.open(BytesIO(part(head["bufferViews"][head["images"][number]["bufferView"]]))) as im:
                images[number] = np.asarray(im.convert("RGB"))
        return images[number]

    out = []

    def walk(number: int, above: np.ndarray) -> None:
        node = head["nodes"][number]
        place = above @ _matrix(node)
        for p in head["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            mode, attrs = p.get("mode", 4), p["attributes"]
            if mode not in (0, 4):
                continue
            xyz = values(attrs["POSITION"]).astype(np.float64) @ place[:3, :3].T + place[:3, 3]
            xyz = np.column_stack([xyz[:, 0], -xyz[:, 2], xyz[:, 1]])  # Y up of glTF
            faces = uv = image = colours = None
            if mode == 4:
                faces = (values(p["indices"]) if "indices" in p else np.arange(len(xyz))).reshape(-1, 3).astype(np.int64)
                image = image_of(p) if "TEXCOORD_0" in attrs else None
                uv = values(attrs["TEXCOORD_0"]).astype(np.float64) if image is not None else None
            if "COLOR_0" in attrs:
                c = values(attrs["COLOR_0"]).astype(np.float64)[:, :3].clip(0, 1)  # linear, as glTF wants
                colours = 255.0 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
            if len(xyz):
                out.append((xyz, faces, uv, image, colours))
        for child in node.get("children") or []:
            walk(child, place)

    scene = head["scenes"][head.get("scene", 0)]
    for number in scene["nodes"]:
        walk(number, np.eye(4))
    return out


def _camera(points: np.ndarray, width: int, height: int):
    """A camera from the south-east, that the bulk of ``points`` fills: one in fifty left out on each side."""
    from ..gui.scene import OrbitCamera

    lo, hi = np.percentile(points, [2, 98], axis=0)
    near = points[((points >= lo) & (points <= hi)).all(1)]
    near = near if len(near) else points
    cam = OrbitCamera((lo + hi) / 2, max(float(np.linalg.norm(hi - lo)), 1e-3), yaw=-60.0, pitch=PITCH)
    for _ in range(6):
        x, y, _z, _ok = cam.project(near, width, height)
        (x0, x1), (y0, y1) = np.percentile(x, [1, 99]), np.percentile(y, [1, 99])
        depth = cam.distance
        cam.target = cam.unproject((x0 + x1) / 2, (y0 + y1) / 2, depth, width, height)
        cam.distance = max(depth * max((x1 - x0) / width, (y1 - y0) / height) / 0.94, 1e-6)
    return cam


def _spread(things: list, count: int = 60_000) -> np.ndarray:
    """Points spread evenly on ``things``, as many on a square metre of wall as of ground: what the camera frames."""
    rng, out = np.random.default_rng(0), []
    solid = [(x, f) for x, f, *_ in things if f is not None and len(f)]
    if solid:
        corners = np.concatenate([x[f] for x, f in solid])
        area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
        if area.sum() > 0:
            chosen = corners[rng.choice(len(corners), count, p=area / area.sum())]
            a, b = np.sqrt(rng.random(count)), rng.random(count)
            out.append(np.einsum("ni,nij->nj", np.column_stack([1 - a, a * (1 - b), a * b]), chosen))
    loose = [x for x, f, *_ in things if f is None]
    if loose:
        loose = np.concatenate(loose)
        out.append(loose[rng.permutation(len(loose))[:count]])
    return np.concatenate(out) if out else np.zeros((0, 3))


def _solid(things: list, cam, width: int, height: int, background) -> np.ndarray:
    from .._env import load_open3d_first

    load_open3d_first()
    import open3d as o3d

    scene = o3d.t.geometry.RaycastingScene()
    centre = cam.target.copy()  # 32 bit floats: from the middle of the view
    for xyz, faces, *_ in things:
        scene.add_triangles(o3d.core.Tensor((xyz - centre).astype(np.float32)),
                            o3d.core.Tensor(faces.astype(np.uint32)))
    rows, cols = np.mgrid[0:height, 0:width]
    far = cam.unproject(cols.ravel() + 0.5, rows.ravel() + 0.5, cam.distance, width, height)
    rays = np.hstack([np.broadcast_to(cam.eye - centre, far.shape), far - cam.eye]).astype(np.float32)
    hits = scene.cast_rays(o3d.core.Tensor(rays))
    thing, face = hits["geometry_ids"].numpy(), hits["primitive_ids"].numpy()
    bary, normal = hits["primitive_uvs"].numpy(), hits["primitive_normals"].numpy()
    shade = 0.6 + 0.4 * np.abs(normal @ (np.array([0.3, -0.45, 0.85]) / np.linalg.norm([0.3, -0.45, 0.85])))
    img = np.tile(np.asarray(background, np.float32), (len(rays), 1))
    for n, (_xyz, faces, uv, image, colours) in enumerate(things):
        here = np.flatnonzero(thing == n)
        if not len(here):
            continue
        corners, b = faces[face[here]], bary[here].astype(np.float64)
        weights = np.column_stack([1 - b.sum(1), b])
        if image is not None:
            at = np.einsum("ni,nij->nj", weights, np.asarray(uv, np.float64)[corners])
            h, w = image.shape[:2]
            c = np.clip(at[:, 0] * w, 0, w - 1).astype(int)
            img[here] = image[np.clip(at[:, 1] * h, 0, h - 1).astype(int), c]  # its light is in the photos
        elif colours is not None:
            img[here] = np.einsum("ni,nij->nj", weights, colours[corners])
        else:
            img[here] = np.asarray(VOLUME) * shade[here, None]
    return img.reshape(height, width, 3)


def draw(site: Path, layers: list[dict], out: Path, paper: str) -> Path | None:
    """The ``layers`` of a chunk of ``site`` (as in ``site.json``) as the picture ``out``, on the colour ``paper``;
    None when there is nothing to draw."""
    from PIL import Image, ImageColor

    things = []
    for layer in layers:
        path = site / layer["url"]
        if layer["type"] in ("tiles", "points"):
            files = _tiles(path)
        elif layer["type"] == "looks":
            files = [site / x["model"] for x in json.loads(path.read_text(encoding="utf-8")).get("looks") or []
                     if x.get("model")]
        else:
            files = [path]
        origin = np.asarray(layer.get("origin") or (0.0, 0.0, 0.0), float)
        things += [(xyz + origin, *rest) for f in files for xyz, *rest in _read(f)]
    spread = _spread(things)
    if not len(spread):
        return None
    background = ImageColor.getrgb(paper)
    width, height = SIZE[0] * 2, SIZE[1] * 2  # drawn at twice the size, then reduced
    cam = _camera(spread, width, height)
    solid = [t for t in things if t[1] is not None]
    if solid:
        image = _solid(solid, cam, width, height, background)
    else:
        from ..gui.scene import splat

        points = np.concatenate([t[0] for t in things])
        colours = np.concatenate([np.full(t[0].shape, 150.0) if t[4] is None else t[4] for t in things])
        # dots as large as the distance between the points: a surface, not a dust
        dot = int(np.clip(round(1.6 * np.sqrt(width * height / len(points))), 2, 12))
        image = splat(points, colours.astype(np.uint8), cam, width, height, size=dot, background=background)
    Image.fromarray(np.clip(image, 0, 255).astype(np.uint8)).resize(SIZE, Image.Resampling.LANCZOS).save(out)
    return out
