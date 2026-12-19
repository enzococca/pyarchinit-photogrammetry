"""The 3D view drawn for a plate at print resolution (:mod:`..io.print_sheet`), as :mod:`.view_prints` does the 2D one.

:func:`shown_model` says what the 3D view (:class:`.model_view.ModelView`) shows now, in the shape of
:func:`.view_prints.shown`; :func:`model_source` draws the window of a sheet at its size in pixels, strip by strip.

The kinds of view (:func:`kind_of`): ``plan`` (orthographic, straight down: the plane of the sheet is that of the plan of
the 2D view, with the same grid), ``elevation`` (orthographic and level: ``x`` is the distance from the middle of the
view, ``y`` the height), ``ortho3d`` (any other orthographic view: metres on the plane of the view, from its middle) and
``perspective``. A plan or an elevation may be off by a tenth of a degree in the view: it is drawn exactly so.

The view is never touched. The VTK scene is drawn in a window off the screen, one for the whole process
(:class:`_Stage`), by actors of its own on the same data: no camera, size, visibility or background to put back, nothing
that flickers, and the view may go on being used. The whole page has one camera, and each tile takes its part of the
projection: the light of a surface is the same on both sides of a join. The tiles are drawn twice as fine, with a margin
wider than the widest point or line (OpenGL leaves out a point whose centre is outside), and cut; they are squares all
of one size, because VTK makes a line thicker or thinner with the shape of the window. Points, lines and names have on
paper the size they have on a screen of 96 dpi.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterator

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF

from ..core.progress import as_progress
from ..io import print_sheet
from ..io.report_content import Words
from . import chunk_views, i18n, scene
from .i18n import decimal_comma, tr
from .model_measure import is_metric
from .scene import OrbitCamera
from .view_prints import INK, RAMP, SCREEN_DPI, STRIP, Shown, _height_unit, _matrix, _shown, _System, _to_world

TOLERANCE = 0.1  # degrees off the vertical or the horizontal that still make a plan or an elevation
TILE = 1024  # side of the squares the VTK scene is drawn in, pixels of the print, at most
FINER = 2  # the VTK scene is drawn this many times finer, and averaged (as it is where the points would be too wide)
PROBE = 512  # pixels of the point drawn to know how wide the graphics card makes them
SAMPLES = 4  # ... with so many samples each for the edges
DEPTH_SIDE = 1200  # pixels of the longer side of the depths that tell which markers are hidden
SPLATS = (350_000, 2_000_000)  # points sampled on a surface for the software canvas: least and most
MARK, CHECK, BAR = (80, 220, 90), (255, 160, 40), (0, 229, 255)  # markers, check points, scale bars, as on the screen
MIXED = ("distance", "chunk")  # the other chunks coloured by these: the colours of the active one do not show


# ------------------------------------------------------------------------------------------------ what the view shows
def _off(a, b) -> float:
    """Degrees between two directions."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), a @ b))


def _kind(cam: OrbitCamera, sd) -> str:
    if not cam.ortho:
        return "perspective"
    z = np.array([0.0, 0.0, 1.0])
    if _off(sd.up, z) > 1e-3:  # a chunk that is not levelled: its z is no height, what is "above" a guess
        return "ortho3d"
    if _off(cam.R[2], -z) <= TOLERANCE:
        return "plan"
    if abs(_off(cam.R[2], z) - 90.0) <= TOLERANCE and _off(-cam.R[1], z) <= TOLERANCE:
        return "elevation"
    return "ortho3d"


def _empty(view) -> bool:
    sd = view.sd
    return view.chunk is None or sd is None or view.canvas is None or (view.canvas._only_cameras() and not sd.cameras)


def kind_of(view) -> str | None:
    """``plan``, ``elevation``, ``ortho3d`` or ``perspective``; None when the view shows nothing."""
    return None if _empty(view) else _kind(view.canvas.get_cam(), view.sd)


def north_of(view) -> float | None:
    """Where the north of the grid is on the page: degrees clockwise from the top; None on anything but a plan of a
    survey in a known system."""
    shown = shown_model(view)
    return None if shown is None else shown.north


@dataclass(frozen=True)
class _Plane:
    """The plane of the sheet in the scene when :func:`shown_model` was asked: its axes (unit vectors), the point in the
    middle of the view, the units of the scene in a metre, the camera and the size of the view. ``tr``: an affine whose
    first column is the direction of the right of the page, for :func:`.view_prints._to_world`."""

    tr: tuple
    right: np.ndarray
    up: np.ndarray
    forward: np.ndarray
    middle: np.ndarray
    unit: float
    cam: OrbitCamera
    size: tuple
    offset: np.ndarray


def _refused(view, kind: str, system: _System, at) -> str:
    """Why the view has no scale, for the user; "" when it has (or is a perspective, which never has)."""
    if kind == "perspective":
        return ""
    if not is_metric(view.chunk):
        return tr("Il chunk non ha una scala: la vista si può stampare solo non in scala. Aggiungi barre di scala o marker "
                  "con coordinate, oppure dichiara che il modello è in metri.")
    factor = view.canvas.vertical_exaggeration()
    if factor is not None and kind != "plan":
        return tr("Con l'esagerazione verticale x{0} la vista non è in scala: togli l'esagerazione, guarda dall'alto, o "
                  "stampa la tavola non in scala.", decimal_comma(f"{factor:g}"))
    unit = ""
    if system.known:
        try:
            ux, uy, local = system.metres(*at)
        except ValueError:
            ux, uy, local = system.unit, system.unit, True
        if system.geographic:
            unit = tr("gradi")
        elif local:
            unit = tr("metri che non sono quelli del terreno")
        elif kind != "plan" and (abs(ux - 1) > 1e-9 or _height_unit(system, view.chunk.crs) != "m"):
            unit = tr("piedi")
    if not unit:
        return ""
    return tr("La vista 3D non si può stampare in scala: il sistema del chunk, {0}, è in {1}. Porta il chunk in un sistema "
              "metrico (per esempio UTM), o stampa la tavola non in scala.", system.name, unit)


def _arrays(sd) -> list:
    """The coordinates of what the scene shows."""
    out = [sd.points, sd.mesh_vertices, *(ly.coords() for ly in sd.others), sd.context and sd.context.mesh_vertices,
           *(f[2] for f in sd.free)]
    out = [np.asarray(a) for a in out if a is not None and len(a)]
    return out or [np.asarray(c) for c in sd.cameras]


def _seen(sd, plane: _Plane) -> tuple[float, float]:
    """Half of the width and of the height, metres, of the part of the view with something in it, around its middle."""
    half = plane.cam.distance * math.tan(math.radians(plane.cam.fov) / 2) / plane.unit
    limits = np.array([half * plane.size[0] / plane.size[1], half])
    axes = np.stack([plane.right, plane.up], 1) / plane.unit
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for a in _arrays(sd):
        for i in range(0, len(a), 1_000_000):
            xy = (a[i:i + 1_000_000] - plane.middle) @ axes
            lo, hi = np.minimum(lo, xy.min(0)), np.maximum(hi, xy.max(0))
    lo, hi = np.maximum(lo, -limits), np.minimum(hi, limits)
    found = np.maximum(np.abs(lo), np.abs(hi)) if (hi > lo).all() else limits
    return tuple(float(v) for v in np.maximum(found, limits * 1e-3))


def title_of(view, kind: str, forward, known: bool) -> str:
    """What the view is, for the title of a plate: from where it looks (``forward``, the side only where the north is
    ``known``), or the name of the file or of the version shown."""
    if view.paths:
        return view.version_label.text()
    if kind == "perspective":
        return tr("Prospettiva")
    if kind == "plan":
        return tr("Vista dall'alto")
    if kind != "elevation":
        return tr("Assonometria")
    if not known:
        return tr("Vista di lato")
    sides = (tr("Vista da nord"), tr("Vista da nord-est"), tr("Vista da est"), tr("Vista da sud-est"), tr("Vista da sud"),
             tr("Vista da sud-ovest"), tr("Vista da ovest"), tr("Vista da nord-ovest"))
    return sides[round(math.degrees(math.atan2(-forward[0], -forward[1])) / 45.0) % 8]


def shown_model(view) -> Shown | None:
    """What ``view`` (the 3D view) shows now, for the window of the prints, as :func:`.view_prints.shown` for the 2D one;
    None when it shows nothing. ``window`` is around ``centre``, the middle of the view, and holds all that is seen; None
    for a perspective (nothing of it is in metres). ``refused``: why the view cannot be in scale, "" when it can; a plate
    without a ratio can always be made, with :meth:`~.view_prints.Shown.unscaled_fields`. In units of the model instead
    of metres when the chunk has no scale (``refused`` then). Pass what this gives to :func:`model_source`: the plate is
    then of this view, also when it has been turned since."""
    if _empty(view):
        return None
    sd, cam, size = view.sd, view.canvas.get_cam(), tuple(view.canvas.view_size())
    kind, offset = _kind(cam, sd), np.asarray(sd.offset, float)
    own = _System(view.chunk.crs)
    middle = np.asarray(cam.target, float).copy()
    at = middle + offset
    refused = _refused(view, kind, own, at[:2])
    z = np.array([0.0, 0.0, 1.0])
    forward = -z if kind == "plan" else cam.R[2] if kind != "elevation" else cam.R[2] * (1, 1, 0)
    forward = forward / np.linalg.norm(forward)
    up = z if kind == "elevation" else -cam.R[1]
    R = OrbitCamera.looking(forward, up)
    system = own if kind == "plan" and not refused else _System()
    unit = 1.0 / system.metres(*at[:2])[0] if system.known else 1.0
    tr_ = (R[0][0] * unit, 0.0, 0.0, R[0][1] * unit, 0.0, 0.0) if kind == "plan" else (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    plane = _Plane(tr_, R[0], -R[1], R[2], middle, unit, cam, size, offset)
    base = Shown(kind, None, (0.0, 0.0), None, None, own.name, own.known, title_of(view, kind, R[2], own.known),
                 None, kind in ("plan", "elevation"),
                 refused, _legend(view), view.canvas.vertical_exaggeration(), False, view.chunk.crs, plane, system)
    if kind == "perspective":
        return base
    m, centre = np.eye(3), (0.0, 0.0)
    if kind == "plan":
        m = _to_world(plane, system, at[:2])[0]
        centre = tuple(float(v) for v in (np.linalg.inv(m) @ (at[0], at[1], 1.0))[:2])
    elif kind == "elevation":
        centre = (0.0, float(at[2]))
    w, h = _seen(sd, plane)
    return _shown(base, m, [(centre[0] - w, centre[1] - h), (centre[0] + w, centre[1] + h)], centre)


# ------------------------------------------------------------------------------------------------ the colours by value
def _both(text) -> tuple[str, str]:
    """What ``text()`` gives in Italian and in English."""
    out = []
    for code in ("it", "en"):
        with i18n.speaking(code):
            out.append(i18n.translate(text()))
    return tuple(out)


def _hex(rgb) -> tuple:
    return tuple("#%02x%02x%02x" % tuple(int(round(float(c))) for c in row) for row in rgb)


def _patches(name: tuple, colours, labels) -> print_sheet.Legend | None:
    return print_sheet.Legend(name, "", _hex(colours), labels=tuple(labels)) if len(colours) else None


def _legend(view) -> print_sheet.Legend | None:
    """What the colours of the view stand for; None when they are no values (photos, shading, the colours of a file of a
    plugin, whose values are not known here)."""
    sd, chunk = view.sd, view.chunk
    unit = _height_unit(_System(chunk.crs), chunk.crs) if is_metric(chunk) else ""
    other = view.others_combo.currentData() if sd.others else None
    if other in MIXED:
        def faded(rgb):  # on the paper
            return 255.0 + (np.asarray(rgb, float) - 255.0) * float(sd.others_opacity)

        if other == "chunk":
            doc = view._document()
            own = chunk_views.rgb_of(chunk_views.chunk_colour(doc, chunk))
            return _patches(("Chunk", "Chunk"), [own, *(faded(chunk_views.rgb_of(ly.colour)) for ly in sd.others)],
                            [chunk.label, *(ly.label for ly in sd.others)])
        if all(ly.distances is None for ly in sd.others):
            return None
        limit = float(chunk_views.distance_limit(sd.others))
        rgb = chunk_views.distance_colors(np.linspace(-limit, limit, RAMP), limit)
        return print_sheet.Legend(("Distanza dal chunk attivo", "Distance from the active chunk"), unit, _hex(faded(rgb)),
                                  -limit, limit)
    mode = view.color_mode()
    if mode == "class" and sd.points is not None:
        codes = [c for c in sorted(sd.class_counts) if c not in view._hidden("class")]
        pal = scene.class_palette()
        return _patches(("Classi", "Classes"), [pal[c] for c in codes],
                        [_both(lambda c=c: scene.class_name(c, sd.class_labels)) for c in codes])
    if mode == "confidence" and sd.bin_counts:
        hidden, names = view._hidden("confidence"), dict(scene.confidence_legend())
        bins = [b for b in sorted(sd.bin_counts) if b not in hidden]
        return _patches(("Confidenza", "Confidence"), [scene.CONFIDENCE_COLORS[b] for b in bins],
                        [_both(lambda b=b: names[b]) for b in bins])
    if sd.value_range is None:
        return None
    what, low, high = sd.value_range
    values = np.linspace(low, high, RAMP)
    if what == "hag":
        return print_sheet.Legend(("Altezza dal suolo", "Height above the ground"), unit, _hex(scene.hag_colors(values, high)),
                                  low, high)
    return print_sheet.Legend(("Quota", "Elevation"), unit, _hex(scene.elevation_colors(values, (low, high))), low, high,
                              heights=True)


# ------------------------------------------------------------------------------------------------ the camera of the page
@dataclass(frozen=True)
class _Frame:
    """The camera of the whole page: where it is, its axes, and half of what it shows across and up (scene units, or
    tangents for a perspective), on ``size`` pixels."""

    eye: np.ndarray
    right: np.ndarray
    up: np.ndarray
    forward: np.ndarray
    ortho: bool
    half: tuple
    size: tuple

    def project(self, pts) -> tuple:
        """Pixels of the page (the corner of the first at 0), depth, and whether they are in front."""
        d = np.asarray(pts, float) - self.eye
        x, y, z = d @ self.right, d @ self.up, d @ self.forward
        ok = np.ones(len(z), bool)
        if not self.ortho:
            ok = z > 1e-6 * max(float(np.abs(z).max(initial=0.0)), 1e-12)
            with np.errstate(divide="ignore", invalid="ignore"):
                x, y = x / z, y / z
        w, h = self.size
        return (x / self.half[0] + 1) * w / 2, (1 - y / self.half[1]) * h / 2, z, ok

    def depths(self, bounds) -> tuple[float, float]:
        """The nearest and the farthest of a box (x0, x1, y0, y1, z0, z1)."""
        corners = np.array([(x, y, z) for x in bounds[:2] for y in bounds[2:4] for z in bounds[4:]]) - self.eye
        z = corners @ self.forward
        return float(z.min()), float(z.max())

    def pixel(self, depth: float) -> float:
        """Scene units of a pixel at a depth."""
        return 2 * self.half[1] / self.size[1] * (1.0 if self.ortho else depth)


def _screen_frame(cam: OrbitCamera, view_size, size) -> _Frame:
    """The framing of the screen on a page of another shape: all of it is there, with more at the sides or above and
    below."""
    half = math.tan(math.radians(cam.fov) / 2) * (cam.distance if cam.ortho else 1.0)
    half *= max(1.0, (view_size[0] / view_size[1]) / (size[0] / size[1]))
    return _Frame(np.asarray(cam.target if cam.ortho else cam.eye, float), cam.R[0], -cam.R[1], cam.R[2], cam.ortho,
                  (half * size[0] / size[1], half), tuple(size))


def _sheet_frame(sheet, plane: _Plane, size) -> _Frame:
    """Exactly the window of the sheet, whatever the shape of the widget."""
    win = print_sheet.window(sheet)
    x, y = (win.x0 + win.x1) / 2, (win.y0 + win.y1) / 2
    if sheet.kind == "plan":
        world = win.grid(x, y)
        at = np.array([world[0] - plane.offset[0], world[1] - plane.offset[1], plane.middle[2]])
    else:
        if sheet.kind == "elevation":
            y -= plane.offset[2] + plane.middle[2]
        at = plane.middle + (x * plane.right + y * plane.up) * plane.unit
    half = (win.x1 - win.x0) / 2 * plane.unit, (win.y1 - win.y0) / 2 * plane.unit
    return _Frame(at, plane.right, plane.up, plane.forward, True, half, tuple(size))


# ------------------------------------------------------------------------------------------------ the scene of VTK
def _texture_copy(texture):
    from vtkmodules.vtkRenderingCore import vtkTexture

    out = vtkTexture()
    texture.Update()
    out.SetInputData(texture.GetInput())
    for name in ("Interpolate", "Mipmap", "Wrap", "ColorMode", "Quality", "BlendingMode", "PremultipliedAlpha",
                 "UseSRGBColorSpace", "MaximumAnisotropicFiltering", "RestrictPowerOf2ImageSmaller", "LookupTable",
                 "Transform", "BorderColor"):
        if hasattr(texture, f"Get{name}"):
            getattr(out, f"Set{name}")(getattr(texture, f"Get{name}")())
    return out


def _actor_copy(actor, width: float | None = None):
    """An actor on the same data, with a mapper, a property and a texture of its own (what is on the graphics card belongs
    to one window). ``width``: the width of its lines instead of their own."""
    from vtkmodules.vtkRenderingCore import vtkActor, vtkProperty

    out, prop, mapper = vtkActor(), vtkProperty(), actor.GetMapper().NewInstance()
    mapper.ShallowCopy(actor.GetMapper())
    actor.GetMapper().Update()
    mapper.SetInputDataObject(actor.GetMapper().GetInputDataObject(0, 0))  # not every mapper copies its input
    out.ShallowCopy(actor)
    out.SetMapper(mapper)
    prop.DeepCopy(actor.GetProperty())
    if width is not None:
        prop.SetLineWidth(width)
    if hasattr(prop, "SetLineJoin"):  # the notches at the vertices do not show on the screen: they would at 300 dpi
        prop.SetLineJoin(prop.LineJoinType.RoundCapRoundJoin)
    out.SetProperty(prop)
    if actor.GetTexture() is not None:
        out.SetTexture(_texture_copy(actor.GetTexture()))
    return out


def _renderer_copy(renderer):
    """An empty renderer with the lights and the ways of drawing of another, on white."""
    from vtkmodules.vtkRenderingCore import vtkLight, vtkRenderer

    out = vtkRenderer()
    for name in ("AutomaticLightCreation", "LightFollowCamera", "TwoSidedLighting", "Ambient", "UseDepthPeeling",
                 "MaximumNumberOfPeels", "OcclusionRatio", "UseOIT", "UseFXAA", "Layer"):
        if hasattr(renderer, f"Get{name}"):
            getattr(out, f"Set{name}")(getattr(renderer, f"Get{name}")())
    lights = renderer.GetLights()
    for i in range(lights.GetNumberOfItems()):
        light = vtkLight()
        light.DeepCopy(lights.GetItemAsObject(i))
        out.AddLight(light)
    out.SetBackground(1.0, 1.0, 1.0)
    out.GetCullers().RemoveAllItems()
    out.SetInteractive(False)
    return out


class _Stage:
    """The window off the screen where the prints are drawn: one, made at the first print and kept until the program ends.

    A window for each print would be cleaner, but on macOS the Cocoa view of a closed one is freed later, by the event
    loop, when it still asks things of its vtkRenderWindow: the program dies if that is gone; and without a turn of the
    loop its OpenGL context stays, with all that was on the card. So it is never closed, nor freed when Python ends (its
    reference count is raised once): the system takes it back with the process.

    It belongs to the last scene that asked for it (:meth:`take`): two prints may be open at once, each takes it for a
    tile, and the textures and the meshes of the other leave the card.

    Its context is never left the current one (:meth:`rest`): a 3D view that closes deletes its buffers by number in the
    context that is current, and would delete those of the prints, which then come out as noise."""

    def __init__(self):
        self.window, self.owner, self.renderers, self._widest = None, None, [], None

    def take(self, scene_):
        """The window with the renderers of ``scene_`` and nothing else in it."""
        if self.window is None:
            import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 - the window of OpenGL
            from vtkmodules.vtkRenderingCore import vtkRenderWindow

            self.window = vtkRenderWindow()
            self.window.Register(None)
            self.window.SetOffScreenRendering(True)
            self.window.SetMultiSamples(SAMPLES)
        if self.owner is not scene_:
            self._empty()
            self._fill(scene_, [renderer for renderer, _actors in scene_.copies])
        return self.window

    def rest(self) -> None:
        """Between a strip and the next, when the rest of the program runs."""
        if self.window is not None:
            self.window.ReleaseCurrent()

    def leave(self, scene_) -> None:
        """``scene_`` is done: nothing of it stays here nor on the card."""
        if self.owner is scene_:
            self._empty()
            self.window.SetSize(16, 16)  # the buffers of a large tile are not kept
            self.window.Render()
        self.rest()

    def widest_point(self) -> float:
        """How many pixels wide the card draws a point, :data:`PROBE` at most: it makes a larger one so wide and says
        nothing (64 pixels on some)."""
        if self._widest is None:
            from vtkmodules.util.numpy_support import vtk_to_numpy
            from vtkmodules.vtkCommonCore import vtkPoints, vtkUnsignedCharArray
            from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
            from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer

            points, cells, data = vtkPoints(), vtkCellArray(), vtkPolyData()
            points.InsertNextPoint(0.0, 0.0, 0.0)
            cells.InsertNextCell(1, [0])
            data.SetPoints(points)
            data.SetVerts(cells)
            mapper, actor, renderer = vtkPolyDataMapper(), vtkActor(), vtkRenderer()
            mapper.SetInputData(data)
            actor.SetMapper(mapper)
            actor.GetProperty().SetPointSize(PROBE)
            actor.GetProperty().LightingOff()
            renderer.AddActor(actor)
            probe = _Probe([(renderer, [actor])])
            window = self.take(probe)
            window.SetSize(PROBE, PROBE)
            window.Render()
            seen = vtkUnsignedCharArray()
            window.GetPixelData(0, 0, PROBE - 1, PROBE - 1, 0, seen, 0)
            row = vtk_to_numpy(seen).reshape(PROBE, PROBE, 3)[PROBE // 2]
            self._widest = float(max((row[:, 0] > 127).sum(), 1))
            self.leave(probe)
        return self._widest

    def _fill(self, scene_, renderers: list) -> None:
        self.window.SetNumberOfLayers(max(len(renderers), 1))
        for renderer in renderers:
            self.window.AddRenderer(renderer)
        self.owner, self.renderers = scene_, renderers

    def _empty(self) -> None:
        if self.renderers:
            self.window.MakeCurrent()  # or what is freed here would be freed in the context of a view
        for renderer in self.renderers:
            self.window.RemoveRenderer(renderer)  # frees what its actors have on the card
        self.owner, self.renderers = None, []


@dataclass(eq=False)
class _Probe:
    copies: list


_STAGE = _Stage()


def _has_points(actor) -> bool:
    """Whether some of an actor is drawn as points."""
    data = actor.GetMapper().GetInputDataObject(0, 0)
    verts = data.GetVerts().GetNumberOfCells() if hasattr(data, "GetVerts") else 1
    return bool(verts) or actor.GetProperty().GetRepresentation() == 0


class _VtkScene:
    """What the VTK canvas shows, to be drawn in the window off the screen (:class:`_Stage`)."""

    painted = False  # the drawings are in the scene

    def __init__(self, canvas):
        from .model_view import LINE_WIDTH, SELECTED_WIDTH

        drawn = {a.GetAddressAsString("") for a in canvas._free_actors}
        layers = [(canvas.plotter.renderer, [
            (a, LINE_WIDTH if a.GetAddressAsString("") in drawn and a.GetProperty().GetLineWidth() == SELECTED_WIDTH else None)
            for a in canvas.survey_actors()])]
        if canvas._photo_actor is not None:  # the photo looked through
            layers.append((canvas._photo_renderer, [(canvas._photo_actor, None)]))
        # the copies are made now, the view may change before the first strip
        self.copies = [(_renderer_copy(ren), [_actor_copy(a, width) for a, width in actors]) for ren, actors in layers]

    def open(self, frame: _Frame, k: float) -> None:
        from vtkmodules.vtkRenderingCore import vtkCamera

        self.frame, self.side, self.cameras, widest = frame, 1, [], 1.0
        point = max((a.GetProperty().GetPointSize() for _r, actors in self.copies for a in actors if _has_points(a)),
                    default=0.0) * k
        self.finer = FINER if not point or point * FINER <= _STAGE.widest_point() else 1
        for renderer, actors in self.copies:
            bounds = [a.GetBounds() for a in actors]
            bounds = np.array([b for b in bounds if b is not None and b[0] <= b[1]])
            for a in actors:
                prop = a.GetProperty()
                widest = max(widest, prop.GetPointSize(), prop.GetLineWidth())
                prop.SetPointSize(prop.GetPointSize() * k * self.finer)
                prop.SetLineWidth(prop.GetLineWidth() * k * self.finer)
                renderer.AddActor(a)
            camera = vtkCamera()
            renderer.SetActiveCamera(camera)
            box = np.ravel([bounds[:, ::2].min(0), bounds[:, 1::2].max(0)], order="F") if len(bounds) else np.zeros(6)
            self.cameras.append((camera, *self._placed(box)))
        self.margin = math.ceil(widest * k) + 2

    def _placed(self, box) -> tuple:
        """The eye for a box of the scene (behind all of it in a parallel projection, where it does not matter), and the
        nearest and the farthest depth."""
        near, far = self.frame.depths(box)
        pad = max(far - near, 1e-3) * 0.02
        if self.frame.ortho:
            eye = self.frame.eye + (near - 2 * pad) * self.frame.forward
            return eye, pad, far - near + 3 * pad
        far = max(far + pad, 1e-6)
        return self.frame.eye, max(near - pad, far * 1e-3), far

    def _render(self, box, size):
        """The part ``box`` of the page (x0, y0, x1, y1, its pixels) on ``size`` pixels of the window, which is given
        back to be read at once: the next tile may be of another print."""
        from vtkmodules.vtkCommonMath import vtkMatrix4x4

        f, (w, h) = self.frame, self.frame.size
        left, right = (2 * x / w - 1 for x in (box[0], box[2]))
        top, bottom = (1 - 2 * y / h for y in (box[1], box[3]))
        left, right, top, bottom = left * f.half[0], right * f.half[0], top * f.half[1], bottom * f.half[1]
        for camera, eye, near, far in self.cameras:
            m = np.zeros((4, 4))
            m[0, 0], m[1, 1] = 2 / (right - left), 2 / (top - bottom)
            across, up = (right + left) / (right - left), (top + bottom) / (top - bottom)
            if f.ortho:
                m[0, 3], m[1, 3], m[2, 2], m[2, 3], m[3, 3] = -across, -up, -2 / (far - near), -(far + near) / (far - near), 1
            else:
                m[0, 2], m[1, 2], m[2, 2], m[2, 3], m[3, 2] = across, up, -(far + near) / (far - near), \
                    -2 * far * near / (far - near), -1
            matrix = vtkMatrix4x4()
            matrix.DeepCopy(m.ravel().tolist())
            camera.SetPosition(*eye)
            camera.SetFocalPoint(*(eye + f.forward * far))
            camera.SetViewUp(*f.up)
            camera.SetParallelProjection(f.ortho)
            camera.SetParallelScale((top - bottom) / 2)
            camera.SetViewAngle(min(math.degrees(2 * math.atan(f.half[1])), 179.0) if not f.ortho else 30.0)
            camera.SetClippingRange(near, far)
            camera.SetExplicitProjectionTransformMatrix(matrix)
            camera.UseExplicitProjectionTransformMatrixOn()
        window = _STAGE.take(self)
        window.SetSize(*size)
        window.Render()
        if tuple(window.GetSize()) != tuple(size):
            raise RuntimeError(tr("La scheda grafica non disegna la vista 3D a questa risoluzione: riprova con una più "
                                  "bassa."))
        return window

    def tile(self, x: int, y: int, side: int) -> np.ndarray:
        """The square of the page with its first pixel at (x, y); beyond the page too, so that all are of one size."""
        from vtkmodules.util.numpy_support import vtk_to_numpy
        from vtkmodules.vtkCommonCore import vtkUnsignedCharArray

        m = self.margin
        n, c = (side + 2 * m) * self.finer, m * self.finer
        window = self._render((x - m, y - m, x + side + m, y + side + m), (n, n))
        data = vtkUnsignedCharArray()
        window.GetPixelData(0, 0, n - 1, n - 1, 0, data, 0)
        rgb = vtk_to_numpy(data).reshape(n, n, 3)[::-1]
        return cv2.resize(rgb[c:n - c, c:n - c], (side, side), interpolation=cv2.INTER_AREA)

    def strip(self, top: int, rows: int) -> np.ndarray:
        w = self.frame.size[0]
        side = self.side = min(TILE, max(rows, self.side))  # the last strip is shorter, its squares are not
        out = np.empty((rows, w, 3), np.uint8)
        for y in range(0, rows, side):
            for x in range(0, w, side):
                part = out[y:y + side, x:x + side]
                part[:] = self.tile(x, top + y, side)[:part.shape[0], :part.shape[1]]
        _STAGE.rest()
        return out

    def visible(self, pts) -> np.ndarray:
        """Which of some points of the scene are not behind it."""
        from vtkmodules.util.numpy_support import vtk_to_numpy
        from vtkmodules.vtkCommonCore import vtkFloatArray

        w, h = self.frame.size
        f = min(1.0, DEPTH_SIDE / max(w, h))
        sw, sh = max(1, round(w * f)), max(1, round(h * f))
        window = self._render((0, 0, w, h), (sw, sh))
        data = vtkFloatArray()
        window.GetZbufferData(0, 0, sw - 1, sh - 1, data)
        _STAGE.rest()
        z = vtk_to_numpy(data).reshape(sh, sw)[::-1].astype(float)
        _camera, eye, near, far = self.cameras[0]
        z = near + z * (far - near) if self.frame.ortho else far * near / (far - z * (far - near))
        x, y, depth, ok = self.frame.project(pts)
        depth = depth - (eye - self.frame.eye) @ self.frame.forward
        out = np.zeros(len(depth), bool)
        for i in np.nonzero(ok)[0]:
            c, r = int(x[i] / w * sw), int(y[i] / h * sh)
            part = z[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2] if -1 <= c <= sw and -1 <= r <= sh else np.zeros(0)
            near_enough = 0.003 * (far - near) + 3 * self.frame.pixel(depth[i]) * w / sw
            out[i] = part.size > 0 and depth[i] <= part.max() + near_enough
        return out

    def close(self) -> None:
        if _STAGE is not None:  # Python ends with a print open: the module is emptied already
            _STAGE.leave(self)
        self.copies = []


# ------------------------------------------------------------------------------------------------ the scene of numpy
class _SoftwareScene:
    """What the software canvas shows: its points, and its surfaces sampled anew, as dense as the page asks."""

    painted = True  # the drawings go over it, as on the screen

    def __init__(self, canvas):
        sd = canvas.sd
        self.size, self.alpha = canvas.point_size, float(sd.others_opacity)
        self.surfaces = [(sd, 1.0)] if sd.mesh_vertices is not None else []
        self.clouds = [(canvas.pts, canvas.cols, 1.0)] if sd.mesh_vertices is None and canvas.pts is not None else []
        for ly in sd.others:
            if ly.mesh_vertices is not None:
                self.surfaces.append((scene.SceneData(sd.offset, mesh_vertices=ly.mesh_vertices, mesh_faces=ly.mesh_faces,
                                                      mesh_colors=ly.colors), self.alpha))
            elif ly.points is not None and len(ly.points):
                self.clouds.append((ly.points, ly.colors, self.alpha))
        if sd.context is not None and sd.context.mesh_vertices is not None:
            self.surfaces.append((sd.context, self.alpha))

    def open(self, frame: _Frame, k: float) -> None:
        self.frame, self.sets = frame, []
        own = max(1, round(self.size * k))
        for sd, alpha in self.surfaces:
            tri = np.asarray(sd.mesh_vertices, float)[sd.mesh_faces]
            area = float(np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum() / 2)
            pixel = frame.pixel(max(float(((tri.mean(1) - frame.eye) @ frame.forward).mean()), 1e-9))
            del tri
            n = int(min(max(3 * area / (own * pixel) ** 2, SPLATS[0]), SPLATS[1]))
            pts, cols = scene.sample_mesh_colors(sd, n)
            # no holes: as large as the points are apart, 2 mm at most
            self._add(pts, cols, alpha, max(own, min(math.ceil(1.6 * math.sqrt(area / n) / pixel), round(8 * k))))
        for pts, cols, alpha in self.clouds:
            self._add(pts, cols, alpha, own)
        self.sets.sort(key=lambda s: -s[-1])  # the active chunk, opaque, first

    def _add(self, pts, cols, alpha: float, size: int) -> None:
        x, y, z, ok = self.frame.project(pts)
        w, h = self.frame.size
        ok &= (x > -size) & (x < w + size) & (y > -size) & (y < h + size)
        order = np.nonzero(ok)[0][np.argsort(-z[ok], kind="stable")]  # the farthest first
        # the square of a point around it, not beside it
        corner = [np.floor(v[order] - (size - 1) / 2.0).astype(np.int32) for v in (x, y)]
        self.sets.append((*corner, z[order].astype(np.float32), np.asarray(cols)[order], size, alpha))

    def strip(self, top: int, rows: int) -> np.ndarray:
        w = self.frame.size[0]
        img, depth = np.full((rows * w, 3), 255.0, np.float32), np.full(rows * w, np.inf, np.float32)
        for x, y, z, cols, size, alpha in self.sets:
            near = np.nonzero((y > top - size) & (y < top + rows))[0]
            nearest = np.full(rows * w, -1, np.int64)  # on each pixel the last of them, so the nearest
            for dy in range(size):
                for dx in range(size):
                    px, py = x[near] + dx, y[near] + dy - top
                    ok = (px >= 0) & (px < w) & (py >= 0) & (py < rows)
                    at, who = py[ok].astype(np.int64) * w + px[ok], near[ok]
                    newer = who > nearest[at]
                    nearest[at[newer]] = who[newer]
            pix = np.nonzero(nearest >= 0)[0]
            pix = pix[z[nearest[pix]] < depth[pix]]
            who = nearest[pix]
            img[pix] = alpha * cols[who].astype(np.float32) + (1 - alpha) * img[pix]
            depth[pix] = z[who]
        return np.clip(img + 0.5, 0, 255).astype(np.uint8).reshape(rows, w, 3)

    def visible(self, pts) -> np.ndarray:
        return np.ones(len(pts), bool)  # the software canvas draws the markers over everything

    def close(self) -> None:
        self.sets = []


def _scene_of(canvas):
    return _VtkScene(canvas) if hasattr(canvas, "plotter") else _SoftwareScene(canvas)


# ------------------------------------------------------------------------------------------------ what is painted over it
class _Over:
    """What is painted over the scene, in pixels of a screen of 96 dpi: in the software canvas the photo looked through,
    the drawings, the cameras when there is nothing else; in both the markers and the scale bars when they are asked for."""

    def __init__(self, canvas, markers: bool, painted: bool, language: str):
        sd = canvas.sd
        self.photo = canvas.photo if painted else None
        self.drawings = self._drawings(sd) if painted else ([], [])
        self.cameras = list(sd.cameras) if painted and canvas.show_cameras and canvas._only_cameras() else []
        self.markers = list(sd.markers) if markers else []
        mark = "," if language == "it" else "."  # written by the program in the language of the interface
        self.bars = [(re.sub(r"(?<=\d)[.,](?=\d)", mark, text), *rest) for text, *rest in sd.scalebars if markers]
        self.font = QFont(canvas.font().family())
        self.font.setPixelSize(12)

    @staticmethod
    def _drawings(sd) -> tuple:
        from .model_view import free_lines

        return free_lines(sd, tools=False)

    def __bool__(self) -> bool:
        return bool(self.photo or any(self.drawings) or self.cameras or self.markers or self.bars)

    def open(self, frame: _Frame, k: float, visible) -> None:
        """Everything put on the page once: the same in every strip."""
        from .model_view import screen_runs

        def at(pts):
            x, y, _z, ok = frame.project(np.asarray(pts, float).reshape(-1, 3))
            return x / k, y / k, ok

        self.lines, self.dots, self.shapes, self.rect = [], {}, [], None
        if self.photo is not None:
            x, y, ok = at(self.photo[1])
            if ok.all():
                self.rect = QRectF(x.min(), y.min(), np.ptp(x), np.ptp(y))
        for fr in self.cameras:
            x, y, ok = at(fr)
            if ok.all():
                q = [QPointF(a, b) for a, b in zip(x.tolist(), y.tolist())]
                self.lines += [(QPolygonF([q[1], q[2], q[3], q[4], q[1], q[0], q[2]]), QColor(90, 170, 255), 1.0),
                               (QPolygonF([q[3], q[0], q[4]]), QColor(90, 170, 255), 1.0)]
        for pts, colour, _selected in self.drawings[0]:
            self.lines += [(QPolygonF(run), QColor(colour), 2.0) for run in screen_runs(*at(pts)) if len(run) >= 2]
        for pt, colour, _selected in self.drawings[1]:
            x, y, ok = at(pt)
            if ok[0]:
                self.dots.setdefault(colour, []).append(QPointF(float(x[0]), float(y[0])))
        ends = [p for _label, p, _check in self.markers] + [p for _text, a, b, _check in self.bars for p in (a, b)]
        if not ends:
            return
        seen, (x, y, ok) = visible(ends), at(ends)
        q = [QPointF(a, b) if good else None for a, b, good in zip(x.tolist(), y.tolist(), ok)]
        n = len(self.markers)
        for i, (text, _a, _b, check) in enumerate(self.bars):
            a, b = n + 2 * i, n + 2 * i + 1
            if q[a] is not None and q[b] is not None and (seen[a] or seen[b]):
                self._line([q[a], q[b]], CHECK if check else BAR, bool(check))
                self._text(q[a] + (q[b] - q[a]) * 0.4 + QPointF(6, -6), text)  # off the middle: crossing bars
        for i, (label, _xyz, check) in enumerate(self.markers):
            if q[i] is not None and seen[i]:
                self._line([q[i], q[i] + QPointF(0, -16), q[i] + QPointF(9, -12), q[i] + QPointF(0, -8)],
                           CHECK if check else MARK)
                self._text(q[i] + QPointF(11, -10), label)

    def _line(self, points: list, rgb: tuple, dashed: bool = False) -> None:
        """A line as a shape (Qt would begin its dashes again in each strip), with a dark edge: the paper is white."""
        path = QPainterPath()
        path.addPolygon(QPolygonF(points))
        pen = QPainterPathStroker()
        for width, colour in ((3.2, QColor(INK)), (2.0, QColor(*rgb))):
            if dashed:  # the dashes are measured in widths
                pen.setDashPattern([8.0 / width, 4.0 / width])
            pen.setWidth(width)
            self.shapes.append((pen.createStroke(path), colour))

    def _text(self, at: QPointF, text: str) -> None:
        path = QPainterPath()
        path.addText(at, self.font, text)
        halo = QPainterPathStroker()
        halo.setWidth(3.0)
        halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self.shapes += [(halo.createStroke(path), QColor("white")), (path, QColor(INK))]

    def paint(self, rgb: np.ndarray, top: int, k: float) -> np.ndarray:
        h, w = rgb.shape[:2]
        rgb = np.ascontiguousarray(rgb)
        image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).convertToFormat(QImage.Format.Format_RGB32)
        p = QPainter(image)
        try:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(0, -top)
            p.scale(k, k)
            if self.rect is not None:
                p.setOpacity(self.photo[2])
                p.drawImage(self.rect, self.photo[0])
                p.setOpacity(1.0)
            for polygon, colour, width in self.lines:
                p.setPen(QPen(colour, width))
                p.drawPolyline(polygon)
            for colour, points in self.dots.items():
                p.setPen(QPen(QColor(colour), 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPoints(QPolygonF(points))
            for path, colour in self.shapes:
                p.fillPath(path, colour)
        finally:
            p.end()
        bits = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :4 * w]
        return bits.reshape(h, w, 4)[..., 2::-1].copy()


# ------------------------------------------------------------------------------------------------ the strips
def model_source(view, sheet, dpi: float, shown: Shown | None = None, markers: bool = False, progress=None,
                 strip: int = STRIP) -> Iterator:
    """The image of ``sheet`` drawn from the 3D view: ``(top, array)``, RGB, ``strip`` rows at a time, for
    :func:`~..io.print_sheet.write`. What :meth:`grab_clean` of the canvas shows, on white: no cameras, region, trackball
    nor texts of the view; the markers and the scale bars with their names only with ``markers``.

    ``shown``: what :func:`shown_model` gave for this sheet; needed for an elevation and an oblique view with a ratio (the
    sheet does not say from which side they are), by default the view as it is now for the others. The scene is that of the
    moment this is called, whatever happens to the view while the strips are asked for, in the thread of the interface.
    Refused here (``ValueError``, in words for the user): nothing shown, a ratio where there is none
    (``Shown.refused``), a sheet of another view, a legend that is not that of the colours. ``progress`` is told after
    each strip, and can cancel. Several may be open at once, a preview and a save: each is drawn as if it were alone."""
    now = shown if shown is not None else shown_model(view)
    if now is None or _empty(view):
        raise ValueError(tr("La vista 3D è vuota: mostra prima una nuvola o un modello."))
    if int(strip) < 1:
        raise ValueError("strip: one row at least")
    size, plane = print_sheet.pixels(sheet, dpi), now._view
    scaled = sheet.kind != "perspective" and sheet.scale is not None
    if sheet.kind != ("ortho3d" if not scaled and now.kind != "perspective" else now.kind):
        raise ValueError(f"kind: the view is {now.kind!r}, not {sheet.kind!r}")
    if scaled:
        if now.refused:
            raise ValueError(now.refused)
        if shown is None and sheet.kind != "plan":  # nothing in the sheet says from which side it was made
            raise ValueError(f"shown: a sheet of kind {sheet.kind!r} needs what shown_model gave when it was made")
        ours, theirs = (_matrix(t or (1, 0, 0, 0, 1, 0))[:2, :2] for t in (now.transform, sheet.transform))
        if np.abs(ours - theirs).max() > 1e-6 * np.abs(ours).max():
            raise ValueError(tr("La vista è cambiata durante la stampa: ripeti."))
    if sheet.show_legend and sheet.legend is not None:
        legend, said = _legend(view), sheet.legend
        if legend is None or (legend.colours, legend.low, legend.high) != (said.colours, said.low, said.high):
            raise ValueError(tr("La legenda della tavola non è quella dei colori della vista: aggiornala."))
    frame = _sheet_frame(sheet, plane, size) if scaled else _screen_frame(plane.cam, plane.size, size)
    drawn = _scene_of(view.canvas)
    over = _Over(view.canvas, markers, drawn.painted, Words(sheet.language).language)
    return _strips(drawn, frame, size, float(dpi) / SCREEN_DPI, over, int(strip), as_progress(progress))


def _strips(drawn, frame: _Frame, size: tuple, k: float, over: _Over | None, rows: int, progress) -> Iterator:
    h = size[1]
    try:
        progress(0.0)
        drawn.open(frame, k)
        if over:
            over.open(frame, k, drawn.visible)
        for top in range(0, h, rows):
            progress(top / h)
            part = drawn.strip(top, min(rows, h - top))
            yield top, over.paint(part, top, k) if over else part
        progress(1.0)
    finally:
        drawn.close()


__all__ = ["kind_of", "north_of", "shown_model", "title_of", "model_source"]
