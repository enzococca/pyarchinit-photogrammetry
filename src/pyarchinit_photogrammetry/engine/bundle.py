"""Our own bundle adjustment, for what COLMAP's (pycolmap) cannot take:

* control points with their accuracy - pulled towards their coordinates, as in Metashape, not
  held fixed;
* scale bars as distances between the markers at their ends, weighted by their accuracy;
* camera positions measured by GNSS, with a bias per flight estimated with the block (an RTK
  base set up on a wrong point, an antenna offset not entered, a datum shift);
* rolling shutter: the camera moving and turning while the rows of the sensor are read out (most
  drones), a linear and an angular velocity per photo, the time of an observation from its row.

:func:`adjust` solves a :class:`Problem` with one of two solvers. scipy's sparse trust-region least
squares is the reference: the Jacobian by finite differences grouped by the structure of the
problem - a residual depends on one photo, one point, one camera - so a few dozen evaluations give
all of it; projection with the COLMAP camera models of pycolmap. The native solver of the core
(``ppg_core``, API 12) is the same problem solved in Rust: Levenberg-Marquardt over the camera
system reduced by the Schur complement, analytic Jacobians, a robust loss on the tie points; it is
chosen with ``solver=`` (:data:`SOLVERS`), and where it cannot run scipy adjusts the block and the
result says why (:func:`native_ready`). :func:`evaluate` gives the residuals, gradient and
Jacobian of a problem by the native engine; :func:`problem_at` a problem started where a result
ended. :func:`problem_from_chunk` builds the problem from the alignment of a chunk and its markers,
bars and camera references; :func:`write_back` puts the result in the reconstruction, the markers
and the cameras.

Units are those of the reconstruction (the internal frame of the chunk); accuracies given in
metres are divided by the scale of the chunk.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field, replace

import numpy as np

from .. import _native
from ..core.progress import Progress, as_progress

log = logging.getLogger(__name__)

MARKER_PIXEL_ACCURACY = 0.5  # px, as Metashape's default and :data:`sfm.MARKER_PIXEL_ACCURACY`
# rolling shutter: a weak prior towards a still camera (metres and radians while a frame is read)
ROLLING_SHUTTER_SIGMA_M = 1.0
ROLLING_SHUTTER_SIGMA_RAD = 0.005
# ... for a chunk, as the pixels the motion would shift the image by: a still camera unless the photos say otherwise
ROLLING_SHUTTER_SIGMA_PX = 2.0
FLIGHT_GAP_S = 20 * 60  # photos taken more than this apart belong to different flights
# the solvers of adjust(): "auto" is the native one since it passed its gate (NATIVE_BY_DEFAULT; it was scipy
# before, and PPG_ENGINE=native still asks for it by name), scipy where it cannot run (native_ready) or by name
SOLVERS = ("auto", "native", "scipy")
NATIVE_BY_DEFAULT = True
LOSSES = ("none", "huber", "cauchy")  # on the tie points; the scale in the units of the residuals
# relative decrease of the cost that ends the adjustment: scipy's ftol and the native solver's; under Huber and
# Cauchy the native solver applies at least ROBUST_FUNCTION_TOLERANCE (the cost of a wrong track is a plateau
# along which it would gain 1e-8 of the cost per iteration for ever)
FUNCTION_TOLERANCE = 1e-9
ROBUST_FUNCTION_TOLERANCE = 1e-6
# the control points against the tie points (adjust_to_references). The tie points are weighed as independent
# measurements of pixel_sigma each, and a block has millions of them: where they disagree with the control points -
# a long strip that bends between them, a lens model that is not quite the lens - they outvote a handful of
# coordinates by orders of magnitude, and the adjustment leaves the block decimetres off points said to be good to
# centimetres (Tell Tuqan, 2026-12-18: 993 photos along a ring of 2 km, 20.7 M observations, 7 control points of
# 2-3 cm; the adjustment by the stated weights, converged, ends 64 cm off them and 95 cm off the 4 check points).
# Their errors are not independent - the same lens model and the same pose behind every observation of a photo -,
# so the sigma of the tie points is raised by one factor for all of them until the block fits its control points
# as correct data would. This is no estimate of a variance (the residuals of the tie points say 1.5 px there, not
# 40): it is a de-weighting that stands in for the systematic error the model does not have, steered by the fit
# to the control points - whose errors, after it, are the target of the adjustment and no evidence of its
# accuracy: the check points are. So it is hedged:
# * the misfit (control_residuals, control_misfit) is the root mean square of the residuals of the control points
#   triangulated from their measurements in the photos, each whitened by its accuracy and by what its clicks leave
#   uncertain in its triangulation (a point seen in two neighbouring photos is no witness against the block);
# * the block is said to honour its control points when the misfit is one that correct data give: its expectation
#   for n control points on a block of the right shape is sqrt((3n - 7) / 3n) - seven of their 3n coordinates
#   place the block -, and it is accepted up to the REFERENCE_CONFIDENCE quantile of that chi-square
#   (reference_bounds); the factor aims at the expectation;
# * a control point that disagrees with the block and with the other control points alike - left out, the others
#   fit the block as one rigid body SUSPECT_GAIN times better, and it stands SUSPECT_RATIO times off where they
#   place it, in units of its own uncertainty and of that of the place (the covariance of their fit, taken to
#   the point: without it one of four correct control points was accused once in eight blocks) - is a suspect
#   (suspect_controls): a mistyped coordinate, a click on the wrong target, or the one control point that samples
#   a deformation the block really has there. The two cannot be told apart, so the suspect is named with both
#   readings, takes no part in the misfit and is left out of the adjustment; ``keep_controls`` is the user's word
#   that the control points are right (no suspect is sought). Suspects are sought on the block as given - an
#   adjustment bends it towards a wrong coordinate and hides it - and again after the adjustment by the stated
#   weights;
# * control points check each other only with redundancy. Among four, what one of them is off in height is the
#   one number by which the four are not in a plane, shared by all: no suspect is sought among fewer than
#   SUSPECT_JUDGED. Where leaving out another control point explains the data about as well (the chi-squares of
#   the two fits less than 3 SUSPECT_RATIO^2 apart: a corner too high is the opposite corner too low, the block
#   tilted about the diagonal between them) none is set aside: they are doubtful, all of them stay, and the block
#   is not judged; so is a control point SUSPECT_RATIO times off where the others place it, they fitting the
#   block without it, where the gain is not as clear as a suspect's. A suspect found on the block as given is
#   one only if the block adjusted without it still passes SUSPECT_RATIO times its uncertainty away from it:
#   else it was a deformation the other control points cured, and it comes back. A suspect is set aside only
#   if SUSPECT_JUDGED control points are left to vouch for that: with fewer it is doubtful too - named, not
#   acted upon. Two control points wrong by the same amount get a correct third one accused, and on a small
#   domed block of six targets (ALB26CN, 2026-12-18) five of them accused the one at its edge, which was right:
#   leaving it out took the sixth from 2 cm to 6 cm. And the tie points are loosened only for SUSPECT_JUDGED
#   control points or more, none doubtful: fewer could not have named a wrong one among them, and a wrong one
#   must not buy a bend. In these cases the block is the one of the stated weights with all its control
#   points - the result of adjust() -, and the record says what it rests on (judged, doubtful, reason);
# * the photos may not move, from where the stated weights leave them, more than BLOCK_SHIFT_MAX times what the
#   control points were off there: control points a few centimetres off that ask the photos to move metres have
#   coordinates worse than their stated accuracy (the default is 5 mm), and the tie points are right to resist;
# * the factor never passes TIE_SIGMA_MAX, in at most REFERENCE_STAGES adjustments, each multiplying it by what
#   is left of the misfit over its expectation, TIE_SIGMA_STEP at least, while the misfit still falls;
# * where that does not end with the control points honoured, the record says why, and the block returned is
#   the one of the stated weights unless the path came near: a loosened block within the limits is kept only if
#   its misfit is no more than REFERENCE_NEAR times the bound, whatever ended the path. Tie points loosened a long
#   way that still leave the block far off its control points say that no weighting explains them - coordinates
#   worse than stated, not a bent block (Wadi Yunus, 2026-12-18: seven stakes measured by a hand-held receiver,
#   good to a metre or two and left at 5 mm, pulled the photos 32 cm at a factor of 100 and were still 2.1 bounds
#   off) -, while a path the limit on the shift stopped a step from the bound was right to go (ALB26CN, five
#   targets of a dome: 1.09 and 1.20 bounds, the sixth target from 11.5 to 1.9 cm and from 9.3 to 1.4 cm). 1.25
#   bounds are, for five to ten control points, the 99.8 % quantile of what correct ones give, where the bound is
#   the 95 % one: a block there is still one that correct control points could have left. Between the two the
#   real blocks do not tell (ALB at 2.04 bounds was a gain, Wadi at 2.07 a harm), and the stated weights stand;
#   with the rolling shutter in the adjustment (its velocities are not in the misfit) or GNSS positions of
#   the photos (a second kind of reference, weighed by its accuracy) the block is adjusted once, as stated.
# The measurements of the markers keep their sigma: a few per photo, each made on its own. The adjustments of the
# path stop at REFERENCE_FUNCTION_TOLERANCE (Ceres' default): the last digits of such a block are a crawl along
# its weakest bend (Tuqan at 1e-9: 14 iterations to six digits of the cost, 44 more for the seventh), and they are
# asked for only where the stated weights are kept. The calibration check (judge_intrinsics) is made at the
# stated weights, the stricter of the two: at the final ones the same tie points stand beside heavier control
# points, which only adds to what the block knows of its calibration; how far the focal length moved from the
# stated-weights adjustment to the last is in the record (focal_change).
REFERENCE_CONFIDENCE = 0.95
TIE_SIGMA_STEP = 1.5
TIE_SIGMA_MAX = 100.0
REFERENCE_STAGES = 4  # adjustments with loosened tie points, at most
REFERENCE_NEAR = 1.25  # a loosened block not honoured is kept within this many bounds
MISFIT_STILL_FALLS = 0.98  # a stage that leaves the misfit above this share of the one before ends the path
BLOCK_SHIFT_MAX = 3.0
SUSPECT_RATIO = 3.0
SUSPECT_GAIN = 3.0
SUSPECT_JUDGED = 5  # control points that can check each other: to seek a suspect, to loosen the tie points
REFERENCE_FUNCTION_TOLERANCE = 1e-6
# why adjust_to_references adjusted once as stated, or ended without the control points honoured
REFERENCES_GNSS = "gnss"
REFERENCES_ROLLING_SHUTTER = "rolling_shutter"
REFERENCES_FEW = "few_controls"
REFERENCES_SHIFT = "shift"  # the photos would move far more than the control points are off
REFERENCES_CAP = "cap"  # the factor or the number of adjustments at its limit
REFERENCES_STALLED = "stalled"  # the misfit stopped falling
REFERENCES_DOUBT = "doubt"  # one of several control points is off, and the data do not say which
REFERENCES_UNCHECKED = "unchecked"  # off its control points, too few to check each other: nothing is loosened
NATIVE_MISSING = "the native core with the bundle adjustment (API 12) is not installed"
INTRINSICS_MISSING = "the native core with the covariance of the intrinsics (API 18) is not installed"
# the camera optimisation refines each group of the intrinsics of a camera only where the block determines it
# (judge_intrinsics; the rule of the rounds of the native mapper, native/engine/src/mapper/rounds.rs, taken group
# by group and on one scale): a focal length whose relative marginal sd is above FOCAL_SD_HOLD is held; each other
# group - the tangential terms, the principal point, the radial terms - is held when the marginal sd of the
# displacement it causes at the corner of the photo is above GROUP_SD_HOLD_PX pixels. The groups are judged in the
# order of JUDGED, each in the adjustment as it is left by what was held before it. The order is fixed, on what
# is known of lenses: the focal length first, with every other group free, as the mapper judges it; then from
# what a real lens needs least to what it needs most - the tangential terms, near zero in most lenses, the
# principal point, near the centre of the photo, the radial terms last. Of two groups that trade the earlier is
# given up, and the later, judged without it, may stay - also where the earlier one had passed on its own: a
# later group that fails is judged again without the earlier groups that are still free, and where it then
# passes they are held in its place (the tangential terms of a ring flown once pass at 0.5 px on a block of many
# tie points while its radial terms, judged with them free, fail at 0.9 px: the tangential terms go, the radial
# terms are refined). Only what a lens needs less goes this way: the focal length for the radial terms alone,
# never for the tangential terms or the principal point (a grid pitched a little: the focal length passes at
# 0.4 % and the tangential terms fail at 0.57 px with it free - they are held, the focal length is refined). An
# order by how far each group is beyond its limit, the worst first, was tried and
# dropped: on that ring, with the focal length held, it gave up the radial terms (3.07 px) in place of the
# tangential ones (1.63 px), left k1 at zero for a true -0.04 and the check targets at 17 mm - 9 mm in this
# order. What an adjustment then moves too far is held and the adjustment run again (runaways): a focal length
# by more than FOCAL_MOVE_HOLD of its start, the first radial term by more than K1_MOVE_HOLD
FOCAL_SD_HOLD = 0.005
GROUP_SD_HOLD_PX = 0.5
JUDGED = ("focal", "tangential", "principal_point", "radial")
FOCAL_MOVE_HOLD = 0.2
K1_MOVE_HOLD = 0.5
# the radial terms of a flat block trade with a bend of the block, and only to second order: the covariance at the
# flat block (the true lens) puts them at pixels, but off it the block is bent to suit them and the bend itself tells
# them apart - the covariance taken there gives a fraction of a pixel, the less the further off (engine-m3b Task C:
# the rendered weak ring, 0.4-0.5 px reported at the corner for estimates 1.6-2.2 px off the true lens on its seeds
# 0-4; a numeric ring of white noise, 5.9 px at the true lens and 0.35 px at 2 px from it). A radial group that
# passes is walked along that valley before it is freed (:func:`_radial_walk`): the block adjusted with its terms
# free (the optimum of the walk), then its first term moved so that the corner of the photo shifts by
# RADIAL_WALK_STEP_PX at a time, up to RADIAL_WALK_STEPS steps each way - a profile along the first term, the other
# terms of the group held at the optimum -, the block adjusted with the group held there, its covariance taken
# again; a way stops where the observations reject the shift (the chi-square of the adjustment, variance factor
# included, above the optimum by more than RADIAL_WALK_CHI2, three sigmas). Where the largest sd met is more than
# RADIAL_WALK_FACTOR times the sd at the estimate, the covariance there does not describe the block, and the
# group is judged by that largest sd - a detector of a weak direction, not a marginal sd: on a quartic valley it is
# the curvature of the flattest point the observations allow, near the true lens, and it errs towards holding.
# Only a group between RADIAL_WALK_FLOOR_PX and the line is walked: above the line it is held already, and below the
# floor the first step (half a pixel at the corner) gives a chi-square of (0.5 / sd)^2 > 9 / 0.6^2 under the local
# quadratic - the walk would stop there without a covariance taken (the margin 0.6 for a valley that is not
# quadratic). A well determined block pays nothing
RADIAL_WALK_STEP_PX = 0.5
RADIAL_WALK_STEPS = 6
RADIAL_WALK_CHI2 = 9.0
RADIAL_WALK_FACTOR = 1.5
RADIAL_WALK_FLOOR_PX = 0.6 * RADIAL_WALK_STEP_PX / np.sqrt(RADIAL_WALK_CHI2)  # 0.1 px
RADIAL_WALK_ITERATIONS = 200  # the optimum of the walk: as the optimisation's own adjustment
RADIAL_WALK_STEP_ITERATIONS = 30  # a step starts next to its own optimum (5-14 iterations measured)
WALKED = ("radial",)
# the size of a block nothing places is held, for its covariance, by a position of one photo whose sigma is this
# many times the extent of the block: a gauge that adds no information the block has (the sd of a focal length is
# the same to four digits from a tenth of the extent to a hundred times it). Not looser than the extent itself:
# beside the tie points of a block of hundreds of photos a hundred extents is below what double precision keeps,
# and the normal matrix then fails to invert now and then (400 photos: a pivot that is not positive). The rounds
# of the native mapper hold the scale the same way (GAUGE_SIGMA_EXTENTS of native/engine/src/mapper/rounds.rs)
GAUGE_SIGMA_EXTENTS = 1.0


@dataclass
class Problem:
    """A block to adjust (internal frame). Images: ``rotations`` (n, 3, 3) world -> camera,
    ``centres`` (n, 3), ``image_camera`` (n,) index into ``cameras`` [(model, params, width,
    height)]; ``points`` (p, 3) observed by ``obs_image``, ``obs_point``, ``obs_xy`` (COLMAP pixel
    coordinates); ``markers`` (m, 3) observed by ``mobs_image``, ``mobs_marker``, ``mobs_xy``;
    ``gcps`` [(marker, target (3,), sigma (3,))]; ``bars`` [(marker a, marker b, distance, sigma)];
    ``gnss`` [(image, target (3,), sigma (3,), flight)]; ``fixed_images`` / ``fixed_cameras``
    held as they are; ``free_intrinsics`` per camera, the indices of its parameters to adjust."""

    rotations: np.ndarray
    centres: np.ndarray
    image_camera: np.ndarray
    cameras: list
    points: np.ndarray
    obs_image: np.ndarray
    obs_point: np.ndarray
    obs_xy: np.ndarray
    markers: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    mobs_image: np.ndarray = field(default_factory=lambda: np.zeros(0, int))
    mobs_marker: np.ndarray = field(default_factory=lambda: np.zeros(0, int))
    mobs_xy: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))
    gcps: list = field(default_factory=list)
    bars: list = field(default_factory=list)
    gnss: list = field(default_factory=list)
    fixed_images: set = field(default_factory=set)
    free_intrinsics: list | None = None
    rolling_shutter: bool = False
    gnss_bias: bool = False
    pixel_sigma: float = 1.0
    marker_sigma: float = MARKER_PIXEL_ACCURACY
    rs_sigma: float | np.ndarray = ROLLING_SHUTTER_SIGMA_M  # units of the problem (one, or one per photo)
    rs_sigma_angular: float | np.ndarray = ROLLING_SHUTTER_SIGMA_RAD

    @property
    def absolute(self) -> bool:
        """The references place the block: three control points or more, or three GNSS positions or more
        (scale bars give it a size, not a place). Else :func:`problem_from_chunk` holds a photo - two,
        without bars - and the camera optimisation holds the focal length, which a block nothing places
        cannot tell from the depth of the scene (:func:`hold_focal_length`)."""
        return len(self.gcps) >= 3 or len(self.gnss) >= 3


def _rodrigues(rotvecs: np.ndarray) -> np.ndarray:
    from scipy.spatial.transform import Rotation

    return Rotation.from_rotvec(rotvecs).as_matrix()


def _skew_apply(w: np.ndarray, v: np.ndarray) -> np.ndarray:
    """w x v, row by row."""
    return np.cross(w, v)


class _Layout:
    """Where each unknown of the problem sits in the vector of parameters."""

    def __init__(self, pb: Problem):
        n_img, n_cam = len(pb.centres), len(pb.cameras)
        self.free_images = [i for i in range(n_img) if i not in pb.fixed_images]
        self.free_intrinsics = pb.free_intrinsics if pb.free_intrinsics is not None else \
            [list(range(len(c[1]))) for c in pb.cameras]
        pos = 0
        self.image_col = np.full(n_img, -1)
        for i in self.free_images:
            self.image_col[i] = pos
            pos += 6
        self.camera_cols = []
        for c in range(n_cam):
            self.camera_cols.append(np.arange(pos, pos + len(self.free_intrinsics[c])))
            pos += len(self.free_intrinsics[c])
        self.point_col = pos
        pos += 3 * len(pb.points)
        self.marker_col = pos
        pos += 3 * len(pb.markers)
        self.rs_col = np.full(n_img, -1)
        if pb.rolling_shutter:
            for i in range(n_img):
                self.rs_col[i] = pos
                pos += 6
        flights = sorted({g[3] for g in pb.gnss}) if pb.gnss_bias else []
        self.bias_col = {}
        for f in flights:
            self.bias_col[f] = pos
            pos += 3
        self.size = pos


class _Model:
    """Residuals of a problem for a vector of parameters (see :class:`Problem`)."""

    def __init__(self, pb: Problem):
        import pycolmap

        self.pb, self.lay = pb, _Layout(pb)
        self.pycolmap = pycolmap
        self.cams = [pycolmap.Camera(model=m, width=int(w), height=int(h), params=list(map(float, p)))
                     for m, p, w, h in pb.cameras]
        self.heights = np.array([float(pb.cameras[c][3]) for c in pb.image_camera])

    def start(self) -> np.ndarray:
        pb, lay = self.pb, self.lay
        x = np.zeros(lay.size)
        for i in lay.free_images:
            x[lay.image_col[i] + 3:lay.image_col[i] + 6] = pb.centres[i]
        for c, cols in enumerate(lay.camera_cols):
            x[cols] = np.asarray(pb.cameras[c][1], float)[lay.free_intrinsics[c]]
        x[lay.point_col:lay.point_col + 3 * len(pb.points)] = pb.points.ravel()
        x[lay.marker_col:lay.marker_col + 3 * len(pb.markers)] = pb.markers.ravel()
        return x

    def unpack(self, x: np.ndarray):
        pb, lay = self.pb, self.lay
        rot = pb.rotations.copy()
        cen = pb.centres.copy()
        if lay.free_images:
            cols = lay.image_col[lay.free_images]
            delta = x[cols[:, None] + np.arange(3)]
            rot[lay.free_images] = _rodrigues(delta) @ pb.rotations[lay.free_images]
            cen[lay.free_images] = x[cols[:, None] + np.arange(3, 6)]
        params = []
        for c, cols in enumerate(lay.camera_cols):
            p = np.asarray(pb.cameras[c][1], float).copy()
            p[lay.free_intrinsics[c]] = x[cols]
            params.append(p)
        pts = x[lay.point_col:lay.point_col + 3 * len(pb.points)].reshape(-1, 3)
        mks = x[lay.marker_col:lay.marker_col + 3 * len(pb.markers)].reshape(-1, 3)
        rs = None
        if pb.rolling_shutter:
            rs = x[lay.rs_col[:, None] + np.arange(6)]
        bias = {f: x[c:c + 3] for f, c in lay.bias_col.items()}
        return rot, cen, params, pts, mks, rs, bias

    def _project(self, rot, cen, params, rs, image, world, xy):
        """Pixels of ``world`` points seen from photos ``image`` (with the rolling shutter, at the
        time of the observed row ``xy[:, 1]``); NaN behind the camera."""
        rel = world - cen[image]
        if rs is not None:
            tau = (xy[:, 1] / self.heights[image] - 0.5)[:, None]
            rel = rel - rs[image, :3] * tau
            cam_pts = np.einsum("nij,nj->ni", rot[image], rel)
            cam_pts = cam_pts + _skew_apply(rs[image, 3:] * tau, cam_pts)
        else:
            cam_pts = np.einsum("nij,nj->ni", rot[image], rel)
        out = np.full((len(image), 2), np.nan)
        cam_of = self.pb.image_camera[image]
        for c in np.unique(cam_of):
            sel = np.flatnonzero(cam_of == c)
            pts = cam_pts[sel]
            front = pts[:, 2] > 1e-9
            if not front.any():
                continue
            cam = self.cams[c]
            cam.params = params[c]
            out[sel[front]] = np.asarray(cam.img_from_cam(pts[front]))[:, :2]
        return out

    def residuals(self, x: np.ndarray) -> np.ndarray:
        pb = self.pb
        rot, cen, params, pts, mks, rs, bias = self.unpack(x)
        parts = []
        uv = self._project(rot, cen, params, rs, pb.obs_image, pts[pb.obs_point], pb.obs_xy)
        r = (uv - pb.obs_xy) / pb.pixel_sigma
        parts.append(np.nan_to_num(r, nan=1e3).ravel())  # behind a camera: a large error, not a hole
        if len(pb.mobs_image):
            uv = self._project(rot, cen, params, rs, pb.mobs_image, mks[pb.mobs_marker], pb.mobs_xy)
            parts.append(np.nan_to_num((uv - pb.mobs_xy) / pb.marker_sigma, nan=1e3).ravel())
        for m, target, sigma in pb.gcps:
            parts.append((mks[m] - target) / sigma)
        for a, b, dist, sigma in pb.bars:
            parts.append(np.array([(np.linalg.norm(mks[a] - mks[b]) - dist) / sigma]))
        for i, target, sigma, flight in pb.gnss:  # measured = true position + bias of the flight
            parts.append((cen[i] + bias.get(flight, 0.0) - target) / sigma)
        if rs is not None:
            n = len(rs)
            sv = np.broadcast_to(np.asarray(pb.rs_sigma, float), (n,))[:, None]
            sw = np.broadcast_to(np.asarray(pb.rs_sigma_angular, float), (n,))[:, None]
            parts.append((rs / np.hstack([np.repeat(sv, 3, 1), np.repeat(sw, 3, 1)])).ravel())
        return np.concatenate(parts)

    def sparsity(self):
        """Which parameters each residual depends on (the structure the Jacobian is grouped by)."""
        from scipy.sparse import coo_matrix

        pb, lay = self.pb, self.lay
        rows, cols = [], []
        row = 0

        def add(r0, nr, cs):
            for k in range(nr):
                rows.extend([r0 + k] * len(cs))
                cols.extend(cs)

        def image_cols(i):
            cs = []
            if lay.image_col[i] >= 0:
                cs += list(range(lay.image_col[i], lay.image_col[i] + 6))
            cs += list(lay.camera_cols[pb.image_camera[i]])
            if lay.rs_col[i] >= 0:
                cs += list(range(lay.rs_col[i], lay.rs_col[i] + 6))
            return cs

        img_cols = [image_cols(i) for i in range(len(pb.centres))]
        for i, p in zip(pb.obs_image, pb.obs_point):
            add(row, 2, img_cols[i] + [lay.point_col + 3 * p + k for k in range(3)])
            row += 2
        for i, m in zip(pb.mobs_image, pb.mobs_marker):
            add(row, 2, img_cols[i] + [lay.marker_col + 3 * m + k for k in range(3)])
            row += 2
        for m, _, _ in pb.gcps:
            for k in range(3):
                add(row, 1, [lay.marker_col + 3 * m + k])
                row += 1
        for a, b, _, _ in pb.bars:
            add(row, 1, [lay.marker_col + 3 * a + k for k in range(3)] + [lay.marker_col + 3 * b + k for k in range(3)])
            row += 1
        for i, _, _, flight in pb.gnss:
            for k in range(3):
                cs = [lay.image_col[i] + 3 + k] if lay.image_col[i] >= 0 else []
                if flight in lay.bias_col:
                    cs.append(lay.bias_col[flight] + k)
                add(row, 1, cs)
                row += 1
        if pb.rolling_shutter:
            for i in range(len(pb.centres)):
                for k in range(6):
                    add(row, 1, [lay.rs_col[i] + k])
                    row += 1
        data = np.ones(len(rows), np.int8)
        return coo_matrix((data, (rows, cols)), shape=(row, lay.size)).tocsr()


@dataclass
class Result:
    """What :func:`adjust` gives: the adjusted block (``bias`` per flight, ``rolling_shutter`` (n, 6)
    when it was adjusted), the RMS of the whole residual vector and the reprojection RMS of the tie
    points before and after, and, after ``success``, what the solve was: its ``cost`` (0.5 sum
    rho(r^2) at the end: scipy's ``cost``, the native solver's), the largest entry of the gradient at
    the end, which ``solver`` ran, why the native one did not though it was wanted (``fallback``), the
    ``seconds`` of the solve alone, the native ``linear_solver`` (``dense``, ``sparse``, ``pcg``; None for
    scipy) and the ``termination`` (``function``, ``gradient``, ``parameters``, ``max_iterations``,
    ``no_progress``; scipy's status as a word)."""

    rotations: np.ndarray
    centres: np.ndarray
    camera_params: list
    points: np.ndarray
    markers: np.ndarray
    rolling_shutter: np.ndarray | None
    bias: dict
    rms_before: float
    rms_after: float
    reprojection_before: float
    reprojection_after: float
    iterations: int
    success: bool
    cost: float = float("nan")
    gradient_max: float = float("nan")
    solver: str = "scipy"
    fallback: str | None = None
    seconds: float = float("nan")
    linear_solver: str | None = None
    termination: str | None = None


@dataclass
class Evaluation:
    """A problem evaluated at the parameters it holds by the native engine (:func:`evaluate`): the
    cost ``0.5 sum(rho(r^2))``, the residuals (the rows of :meth:`_Model.residuals`), the gradient of
    the cost in the columns of :class:`_Layout` and the Jacobian of the residuals (``scipy.sparse``
    CSR) on the structure of :meth:`_Model.sparsity`."""

    cost: float
    residuals: np.ndarray
    gradient: np.ndarray
    jacobian: object


def _reprojection_rms(model: _Model, x: np.ndarray) -> float:
    pb = model.pb
    rot, cen, params, pts, _, rs, _ = model.unpack(x)
    uv = model._project(rot, cen, params, rs, pb.obs_image, pts[pb.obs_point], pb.obs_xy)
    e = np.linalg.norm(uv - pb.obs_xy, axis=1)
    e = e[np.isfinite(e)]
    return float(np.sqrt(np.mean(e * e))) if len(e) else float("nan")


def _rms(r: np.ndarray) -> float:
    return float(np.sqrt(np.mean(r * r))) if len(r) else float("nan")


# ---------------------------------------------------------------- the solvers
def _native_missing() -> str | None:
    """Why the native solver cannot run at all - switched off, not installed, older than API 12 - or None."""
    if not _native.enabled():
        return "the native core is switched off by PPG_NATIVE=0"
    if not _native.has("bundle") or (_native.api() or 0) < _native.BUNDLE_API:
        return NATIVE_MISSING
    return None


def native_ready(pb: Problem) -> str | None:
    """``None`` when the native solver can take ``pb``, else why not: the core switched off, missing or
    older than API 12, or a camera model that is not among the six of its projection kernels."""
    reason = _native_missing()
    if reason is not None:
        return reason
    for model, *_ in pb.cameras:
        if not _native.supports(model):
            return f"camera model {model} is not in the native solver"
    return None


def _native_function(name: str):
    """``ppg_core.name`` (``bundle_adjust``, ``bundle_evaluate``); RuntimeError when the core cannot run."""
    reason = _native_missing()
    if reason is not None:
        raise RuntimeError(reason)
    return _native.kernel(name)


def _referenced(pb: Problem) -> bool:
    """``pb`` has residuals besides the tie points: measured markers, control points, scale bars, GNSS
    positions or the rolling shutter. scipy would weigh them by a robust loss too (the native solver weighs
    the tie points only), so a robust loss on such a block needs the native solver."""
    return bool(len(pb.mobs_image) or pb.gcps or pb.bars or pb.gnss or pb.rolling_shutter)


def _choose(solver: str, pb: Problem, loss: str) -> tuple[str, str, str | None]:
    """The solver that runs for the word ``solver``, the loss it runs with, and, when the native one was
    wanted and cannot run, the reason: a warning in the log when it was asked for (``"native"``, or
    ``PPG_ENGINE=native``), a line when ``"auto"`` had turned to it on its own. A fallback is never an
    error: a robust loss on a block with references (:func:`_referenced`) is dropped for the squared loss,
    and the reason says so - a warning whichever way the native solver was wanted."""
    asked = os.environ.get("PPG_ENGINE", "").strip().lower() == "native"
    wanted = solver if solver != "auto" else ("native" if NATIVE_BY_DEFAULT or asked else "scipy")
    if wanted == "scipy":
        return "scipy", loss, None
    reason = native_ready(pb)
    if reason is None:
        return "native", loss, None
    dropped = loss != "none" and _referenced(pb)
    if dropped:
        reason += (f"; scipy adjusts the block with the squared loss instead of {loss} (a robust loss on a block "
                   "with references needs the native core)")
        loss = "none"
        line = reason
    else:
        line = f"{reason}; scipy adjusts the block instead"
    level = logging.WARNING if solver == "native" or asked or dropped else logging.INFO
    log.log(level, "Bundle adjustment: %s", line)
    return "scipy", loss, reason


def _adjustable(pb: Problem) -> np.ndarray:
    """Which tie points have at least two observations in front of a camera at the start of ``pb``. A
    point with fewer cannot be adjusted: the native solver holds it, scipy would move it along its ray;
    :func:`adjust` leaves it out of both and in the result where it started."""
    rel = pb.points[pb.obs_point] - pb.centres[pb.obs_image]
    depth = np.einsum("nj,nj->n", pb.rotations[pb.obs_image, 2, :], rel)
    seen = np.bincount(pb.obs_point[depth > 1e-9], minlength=len(pb.points))
    return seen >= 2


def _without_held(pb: Problem, keep: np.ndarray) -> Problem:
    """``pb`` without the tie points not in ``keep`` and their observations."""
    index = np.cumsum(keep) - 1
    sel = keep[pb.obs_point]
    return replace(pb, points=pb.points[keep], obs_image=pb.obs_image[sel], obs_point=index[pb.obs_point[sel]],
                   obs_xy=pb.obs_xy[sel])


def _start(model: _Model, progress: Progress, solver: str, held: int) -> tuple[np.ndarray, np.ndarray, float]:
    """The start of an adjustment: its parameters, residuals and reprojection RMS, reported."""
    pb = model.pb
    x0 = model.start()
    r0 = model.residuals(x0)
    note = f" ({held} seen by fewer than two photos held)" if held else ""
    progress(0.1, f"Bundle adjustment ({solver}): {len(pb.centres)} photos, {len(pb.points)} points{note}, "
                  f"{len(pb.obs_image)} observations, {model.lay.size} unknowns")
    return x0, r0, _reprojection_rms(model, x0)


_SCIPY_STATUS = {-1: "improper_input", 0: "max_iterations", 1: "gradient", 2: "function", 3: "parameters",
                 4: "function_and_parameters"}


def _adjust_scipy(pb: Problem, max_iterations: int, progress: Progress, loss: str, loss_scale: float,
                  held: int, function_tolerance: float = FUNCTION_TOLERANCE) -> Result:
    """The trust-region least squares of scipy (the reference). scipy weighs every residual by a robust
    loss where the native solver weighs the tie points only: a loss is taken on a problem of tie points alone."""
    from scipy.optimize import least_squares

    if loss != "none" and _referenced(pb):
        raise ValueError(f"loss {loss!r} with the scipy solver: scipy would weigh the measured markers, control "
                         "points, scale bars, GNSS positions or rolling shutter by the loss too; it takes a robust "
                         "loss on tie points alone, the native solver on any problem")
    model = _Model(pb)
    x0, r0, rep0 = _start(model, progress, "scipy", held)
    t0 = time.perf_counter()
    sol = least_squares(model.residuals, x0, jac_sparsity=model.sparsity(), method="trf", tr_solver="lsmr",
                        x_scale="jac", max_nfev=max_iterations, xtol=1e-9, ftol=function_tolerance, gtol=1e-9,
                        loss="linear" if loss == "none" else loss, f_scale=loss_scale)
    seconds = time.perf_counter() - t0
    rot, cen, params, pts, mks, rs, bias = model.unpack(sol.x)
    out = Result(rot, cen, params, pts, mks, rs, {f: np.asarray(v, float) for f, v in bias.items()}, _rms(r0),
                 _rms(sol.fun), rep0, _reprojection_rms(model, sol.x), int(sol.nfev), bool(sol.success),
                 cost=float(sol.cost), gradient_max=float(np.abs(sol.grad).max()) if sol.grad.size else 0.0,
                 solver="scipy", seconds=seconds, termination=_SCIPY_STATUS.get(int(sol.status), str(sol.status)))
    progress(1.0, f"Reprojection error {out.reprojection_before:.3f} -> {out.reprojection_after:.3f} px "
                  f"(scipy, {out.iterations} evaluations, {out.termination})")
    return out


def _adjust_native(pb: Problem, max_iterations: int, progress: Progress, loss: str, loss_scale: float,
                   held: int, function_tolerance: float = FUNCTION_TOLERANCE) -> Result:
    """The Levenberg-Marquardt of the core (``ppg_core.bundle_adjust``), reported once per iteration."""
    fn = _native_function("bundle_adjust")
    model = _Model(pb)
    x0, r0, rep0 = _start(model, progress, "native", held)
    options = {"max_iterations": int(max_iterations), "loss": loss, "loss_scale": float(loss_scale),
               "linear_solver": "auto", "function_tolerance": float(function_tolerance)}
    span = max(int(max_iterations), 1)

    def report(iteration: int, cost: float) -> None:  # raises on cancel, as every step's progress does
        progress(0.1 + 0.8 * min(iteration / span, 1.0), f"Bundle adjustment: iteration {iteration}, cost {cost:.6g}")

    problem = _to_native(pb)
    t0 = time.perf_counter()
    out = fn(problem, options, report)
    seconds = time.perf_counter() - t0
    rot, cen, params, pts, mks, rs, bias = _from_native(out)
    # the residuals at the end as the reference computes them (the velocities and biases set in its vector)
    end = _Model(_problem_at(pb, rot, cen, params, pts, mks))
    x1 = end.start()
    if rs is not None:
        x1[end.lay.rs_col[:, None] + np.arange(6)] = rs
    for flight, col in end.lay.bias_col.items():
        x1[col:col + 3] = bias[flight]
    termination = str(out["termination"])
    res = Result(rot, cen, params, pts, mks, rs, bias, _rms(r0), _rms(end.residuals(x1)), rep0,
                 _reprojection_rms(end, x1), int(out["iterations"]),
                 termination not in ("max_iterations", "no_progress"), cost=float(out["cost"]),
                 gradient_max=float(out["gradient_max"]), solver="native", seconds=seconds,
                 linear_solver=str(out["linear_solver"]), termination=termination)
    tolerance = function_tolerance if loss == "none" else max(function_tolerance, ROBUST_FUNCTION_TOLERANCE)
    progress(1.0, f"Reprojection error {res.reprojection_before:.3f} -> {res.reprojection_after:.3f} px (native, "
                  f"{res.linear_solver}, {res.iterations} iterations, {termination}, function tolerance {tolerance:g})")
    return res


def _to_native(pb: Problem) -> dict:
    """``pb`` as the dict ``ppg_core.bundle_adjust`` and ``bundle_evaluate`` read: the arrays in the dtypes
    the bindings extract (float64, int64, bool), the lists of tuples as arrays, ``fixed_images`` as a flag
    per photo, ``rs_sigma`` and ``rs_sigma_angular`` one value per photo."""
    n = len(pb.centres)
    free = pb.free_intrinsics if pb.free_intrinsics is not None else [list(range(len(c[1]))) for c in pb.cameras]

    def f64(a, shape):
        return np.ascontiguousarray(np.asarray(a, np.float64)).reshape(shape)

    def i64(a):
        return np.ascontiguousarray(np.asarray(a, np.int64)).reshape(-1)

    def triples(values):
        return f64([np.broadcast_to(np.asarray(v, np.float64), (3,)) for v in values], (-1, 3))

    return {
        "rotations": f64(pb.rotations, (n, 3, 3)), "centres": f64(pb.centres, (n, 3)),
        "image_camera": i64(pb.image_camera),
        "camera_models": [str(c[0]) for c in pb.cameras],
        "camera_params": [[float(v) for v in c[1]] for c in pb.cameras],
        "camera_sizes": f64([[c[2], c[3]] for c in pb.cameras], (-1, 2)),
        "free_intrinsics": [[int(k) for k in f] for f in free],
        "points": f64(pb.points, (-1, 3)), "obs_image": i64(pb.obs_image), "obs_point": i64(pb.obs_point),
        "obs_xy": f64(pb.obs_xy, (-1, 2)),
        "markers": f64(pb.markers, (-1, 3)), "mobs_image": i64(pb.mobs_image), "mobs_marker": i64(pb.mobs_marker),
        "mobs_xy": f64(pb.mobs_xy, (-1, 2)),
        "gcp_marker": i64([m for m, _, _ in pb.gcps]), "gcp_target": triples(t for _, t, _ in pb.gcps),
        "gcp_sigma": triples(s for _, _, s in pb.gcps),
        "bar_a": i64([a for a, *_ in pb.bars]), "bar_b": i64([b for _, b, *_ in pb.bars]),
        "bar_distance": f64([d for _, _, d, _ in pb.bars], (-1,)), "bar_sigma": f64([s for *_, s in pb.bars], (-1,)),
        "gnss_image": i64([i for i, *_ in pb.gnss]), "gnss_target": triples(t for _, t, *_ in pb.gnss),
        "gnss_sigma": triples(s for _, _, s, _ in pb.gnss), "gnss_flight": i64([f for *_, f in pb.gnss]),
        "fixed_images": np.array([i in pb.fixed_images for i in range(n)], bool),
        "rolling_shutter": bool(pb.rolling_shutter), "gnss_bias": bool(pb.gnss_bias),
        "pixel_sigma": float(pb.pixel_sigma), "marker_sigma": float(pb.marker_sigma),
        "rs_sigma": f64(np.broadcast_to(np.asarray(pb.rs_sigma, np.float64), (n,)), (n,)),
        "rs_sigma_angular": f64(np.broadcast_to(np.asarray(pb.rs_sigma_angular, np.float64), (n,)), (n,)),
    }


def _from_native(out: dict) -> tuple:
    """The block of a dict ``ppg_core.bundle_adjust`` returned, as :meth:`_Model.unpack` orders it."""
    rs = out["rolling_shutter"]
    return (np.asarray(out["rotations"], float), np.asarray(out["centres"], float),
            [np.asarray(p, float) for p in out["camera_params"]], np.asarray(out["points"], float).reshape(-1, 3),
            np.asarray(out["markers"], float).reshape(-1, 3), None if rs is None else np.asarray(rs, float),
            {int(f): np.asarray(b, float) for f, b in out["bias"].items()})


def adjust(pb: Problem, max_iterations: int = 100, progress: Progress | None = None, solver: str = "auto",
           loss: str = "none", loss_scale: float = 1.0, function_tolerance: float | None = None) -> Result:
    """Least squares of every residual of ``pb`` (see the module docstring) by ``solver``: ``"scipy"``
    the trust-region least squares of scipy (the reference), ``"native"`` the Levenberg-Marquardt of the
    core (API 12), ``"auto"`` the native one since it passed its gate (:data:`NATIVE_BY_DEFAULT`; it was
    scipy before, and ``PPG_ENGINE=native`` still asks for the native one by name). Where the native
    solver cannot run (:func:`native_ready`) scipy adjusts the block, ``Result.fallback`` says why and the
    log has a line (a warning when the native solver was asked for by name): never an error. ``loss`` ``"huber"`` or
    ``"cauchy"`` with ``loss_scale`` (in the units of the residuals: pixels over ``pixel_sigma``) weighs the
    tie points robustly; scipy applies a loss to every residual, so asked for by name it takes a robust
    loss on a problem of tie points alone (ValueError otherwise), and on the fallback from the native
    solver a block with references is adjusted with the squared loss, ``fallback`` saying so. Tie points
    with fewer than two observations in front of a camera cannot be adjusted: they are left out of the
    adjustment and stay where they start (the RMS figures of the result are of the rest).
    ``function_tolerance``: the relative decrease of the cost that ends the adjustment (None:
    :data:`FUNCTION_TOLERANCE`)."""
    if solver not in SOLVERS:
        raise ValueError(f"solver {solver!r}: auto, native or scipy")
    if loss not in LOSSES:
        raise ValueError(f"loss {loss!r}: none, huber or cauchy")
    if not loss_scale > 0:
        raise ValueError(f"loss_scale must be positive, not {loss_scale}")
    progress = as_progress(progress)
    chosen, loss, fallback = _choose(solver, pb, loss)
    keep = _adjustable(pb)
    held = int(len(keep) - keep.sum())
    solved = pb if held == 0 else _without_held(pb, keep)
    run = _adjust_native if chosen == "native" else _adjust_scipy
    tolerance = FUNCTION_TOLERANCE if function_tolerance is None else float(function_tolerance)
    if not tolerance > 0:
        raise ValueError(f"function_tolerance must be positive, not {function_tolerance}")
    res = run(solved, max_iterations, progress, loss, loss_scale, held, tolerance)
    res.fallback = fallback
    if held:
        points = np.array(pb.points, float)
        points[keep] = res.points
        res.points = points
    return res


_adjust_for_the_walk = adjust  # the radial walk (_radial_walk) adjusts with this one, whatever replaces adjust


def reference_bounds(n: int) -> tuple[float, float]:
    """The misfit (:func:`control_misfit`) that ``n`` correct control points give on a block of the right shape:
    its expectation sqrt((3n - 7) / 3n) - seven of the 3n coordinates place the block - and the largest that
    still passes for it, the :data:`REFERENCE_CONFIDENCE` quantile of the chi-square with 3n - 7 degrees of
    freedom."""
    from scipy.stats import chi2

    dof = max(3 * n - 7, 1)
    return float(np.sqrt(dof / (3 * n))), float(np.sqrt(chi2.ppf(REFERENCE_CONFIDENCE, dof) / (3 * n)))


def control_residuals(pb: Problem) -> list[dict]:
    """The control points of ``pb`` against the block as it is: every control point with two measurements in the
    photos or more is triangulated from them on the cameras of the problem (the marker of the adjustment is not
    asked: it is pulled by the coordinates it is compared with). Per control point, in the order of ``pb.gcps``:
    ``marker`` (its index), ``clicks``, ``position``, ``residual`` (position - coordinates), ``covariance`` (3 x 3:
    the accuracy of the coordinates plus what the clicks leave uncertain in the triangulation - their sigma the
    larger of ``pb.marker_sigma`` and what their own reprojection residuals say, all control points together and
    by their median: one click on the wrong target does not make every control point look loosely measured),
    ``chi2`` (the residual whitened by it, squared) and ``ratio`` (sqrt(chi2 / 3): the residual in units of its
    uncertainty, per axis). A control point whose clicks do not fix a point (one photo, or rays that do not meet)
    is left out."""
    import pycolmap

    from ..core import geometry

    cams = [pycolmap.Camera(model=m, width=int(w), height=int(h), params=list(map(float, p)))
            for m, p, w, h in pb.cameras]
    rows, parts, freedom = [], [], 0
    for m, target, sigma in pb.gcps:
        sel = np.flatnonzero(pb.mobs_marker == m)
        if len(sel) < 2:
            continue
        images = pb.mobs_image[sel].astype(int)
        views, rays = [], []
        for k, i in zip(sel, images):
            world_from_cam = np.eye(4)
            world_from_cam[:3, :3] = pb.rotations[i].T
            world_from_cam[:3, 3] = pb.centres[i]
            views.append(geometry.PinholeView(world_from_cam))
            rays.append(np.asarray(cams[int(pb.image_camera[i])].cam_from_img(pb.mobs_xy[k][None]))[0, :2])
        rays = np.asarray(rays, float)
        try:
            position = geometry.triangulate(views, rays)
        except ValueError:  # fewer than two measurements the lens model can invert
            continue
        ok = np.isfinite(rays).all(axis=1)
        local = np.einsum("nij,nj->ni", pb.rotations[images[ok]], position - pb.centres[images[ok]])
        if len(local) < 2 or not (local[:, 2] > 0).all():
            continue
        focal = np.array([cams[int(pb.image_camera[i])].mean_focal_length() for i in images[ok]])
        # the projection in pixels and its derivative by the point (the distortion left out of the derivative)
        errors = focal[:, None] * (local[:, :2] / local[:, 2:3] - rays[ok])
        jac = np.zeros((len(local), 2, 3))
        jac[:, 0, 0] = jac[:, 1, 1] = 1.0
        jac[:, :, 2] = -local[:, :2] / local[:, 2:3]
        jac = (focal / local[:, 2])[:, None, None] * np.einsum("nij,njk->nik", jac, pb.rotations[images[ok]])
        normal = np.einsum("nij,nik->jk", jac, jac)
        parts.append(np.abs(errors).ravel())
        freedom += 2 * len(local) - 3
        rows.append({"marker": int(m), "clicks": int(len(local)), "position": position,
                     "residual": position - np.asarray(target, float), "normal": normal,
                     "sigma": np.broadcast_to(np.asarray(sigma, float), (3,)).copy()})
    click = float(pb.marker_sigma)
    if freedom > 0:  # the median of the absolute residuals as a sigma, and what the triangulations took of it
        parts = np.concatenate(parts)
        click = max(click, float(1.4826 * np.median(parts) * np.sqrt(len(parts) / freedom)))
    out = []
    for row in rows:
        normal = row.pop("normal")
        if np.linalg.cond(normal) > 1e12:  # rays that do not meet at a point
            continue
        row["covariance"] = np.diag(row.pop("sigma") ** 2) + click ** 2 * np.linalg.inv(normal)
        row["chi2"] = float(row["residual"] @ np.linalg.solve(row["covariance"], row["residual"]))
        row["ratio"] = float(np.sqrt(row["chi2"] / 3.0))
        row["click_sigma"] = click
        out.append(row)
    return out


def _misfit(rows: list[dict], exclude=()) -> float | None:
    used = [r for r in rows if r["marker"] not in exclude]
    if len(used) < 3:
        return None
    return float(np.sqrt(sum(r["chi2"] for r in used) / (3 * len(used))))


def control_misfit(pb: Problem, exclude=()) -> float | None:
    """How far the block of ``pb`` is from its control points, in units of what they are known to: the root mean
    square of the whitened residuals of :func:`control_residuals`, the three axes together, without the control
    points whose marker index is in ``exclude``. None with fewer than three: they do not place a block."""
    return _misfit(control_residuals(pb), exclude)


def _rigid_misfit(rows: list[dict], fitted: list[int], judged: list[int]) -> float:
    """The whitened root mean square of what is left of ``judged`` after the block is laid, as one rigid body
    with a scale, on the control points ``fitted`` (indices into ``rows``): the least-squares fit by their
    covariances (a weighted Umeyama and one step from it). A point of ``judged`` that is not among ``fitted`` is
    whitened by its own covariance and by that of the fit taken to where it is: what is left of it is then, for
    correct data, one in units of what is known. Raises a ValueError where ``fitted`` do not place a body."""
    from ..core import geometry

    src = np.array([rows[k]["position"] for k in fitted])
    dst = np.array([rows[k]["position"] - rows[k]["residual"] for k in fitted])
    weights = np.array([3.0 / np.trace(rows[k]["covariance"]) for k in fitted])
    m = geometry.umeyama(src, dst, with_scale=True, weights=weights)
    centre = (src @ m[:3, :3].T + m[:3, 3]).mean(axis=0)

    def laid(k):  # the point on the fitted body, what is left of it, and its derivative by the seven of the fit
        at = m[:3, :3] @ rows[k]["position"] + m[:3, 3]
        q = at - centre
        jac = np.zeros((3, 7))
        jac[:, :3] = np.eye(3)
        jac[:, 3:6] = [[0.0, q[2], -q[1]], [-q[2], 0.0, q[0]], [q[1], -q[0], 0.0]]
        jac[:, 6] = q
        return at - (rows[k]["position"] - rows[k]["residual"]), jac

    normal, rhs = np.zeros((7, 7)), np.zeros(7)
    for k in fitted:
        left, jac = laid(k)
        whitened = np.linalg.solve(rows[k]["covariance"], jac)
        normal += jac.T @ whitened
        rhs -= whitened.T @ left
    if np.linalg.cond(normal) > 1e12:
        raise ValueError("the control points do not place a rigid body")
    fit = np.linalg.inv(normal)
    step = fit @ rhs
    total = 0.0
    for k in judged:
        left, jac = laid(k)
        left = left + jac @ step
        covariance = rows[k]["covariance"] if k in fitted else rows[k]["covariance"] + jac @ fit @ jac.T
        total += float(left @ np.linalg.solve(covariance, left))
    return float(np.sqrt(total / (3 * len(judged))))


def _seek_suspects(rows: list[dict]) -> tuple[list[int], list[int]]:
    """:func:`suspect_controls` and, where the search ended on control points it could not tell apart, those
    (marker indices, sorted; else empty)."""
    left = list(range(len(rows)))
    suspects = []
    while len(left) >= SUSPECT_JUDGED:
        try:
            together = _rigid_misfit(rows, left, left)
        except (ValueError, np.linalg.LinAlgError):
            break
        without, alone = {}, {}
        for k in left:
            others = [j for j in left if j != k]
            try:
                without[k] = _rigid_misfit(rows, others, others)
                alone[k] = _rigid_misfit(rows, others, [k])
            except (ValueError, np.linalg.LinAlgError):
                continue
        found = [k for k in without if together > SUSPECT_GAIN * without[k]
                 and alone[k] > SUSPECT_RATIO * max(without[k], 1.0)]
        if not found:
            # no one to name; but a control point the others place elsewhere, and fit the block without, is
            # reason enough not to judge the block by them all, and not to loosen anything for them
            limit = reference_bounds(len(left) - 1)[1]
            weak = [k for k in without if alone[k] > SUSPECT_RATIO and without[k] <= limit]
            return suspects, sorted(rows[k]["marker"] for k in weak)
        worst = max(found, key=alone.get)
        # the chi-square of the others without it, against that without any other: about as low, and the data
        # do not say which of the two is off
        apart = 3.0 * SUSPECT_RATIO ** 2 / (3 * (len(left) - 1))
        rivals = [k for k in without if k != worst and without[k] ** 2 - without[worst] ** 2 < apart]
        if rivals or len(left) - 1 < SUSPECT_JUDGED:  # or too few would be left to vouch for setting it aside
            return suspects, sorted(rows[k]["marker"] for k in [worst] + rivals)
        suspects.append(rows[worst]["marker"])
        left.remove(worst)
    return suspects, []


def suspect_controls(rows: list[dict]) -> list[int]:
    """The control points (their marker indices) that disagree with the block and with the other control points
    alike, among the ``rows`` of :func:`control_residuals`: left out, the others fit the block as one rigid body
    :data:`SUSPECT_GAIN` times better than with it, and it stands more than :data:`SUSPECT_RATIO` times off where
    they place it, in units of its uncertainty and of that of the place (the covariance of their fit: few
    control points place another loosely, and what is no more than that looseness accuses nobody). One at a time,
    the worst first, while :data:`SUSPECT_JUDGED` are left without it: fewer do not check each other (among
    four, an error in height is the one number by which they are not in a plane, and it is everyone's), and a
    control point that would leave fewer is doubtful, not a suspect. Where leaving out
    another control point explains the data about as well, none of the two is named, and a control point that
    stands off where the others place it without the gain being that clear is not named either
    (:func:`_seek_suspects` returns those as doubtful). Two errors of about one size hide each other, or get a
    correct control point named in their place. A control point that samples alone a deformation the block
    really has (the centre of a dome among corners) cannot be told from a wrong one and is named too: the reader
    of the name is told both."""
    return _seek_suspects(rows)[0]


def _tie_sigmas(pb: Problem, factor: float) -> Problem:
    """``pb`` with the sigma of its tie points multiplied by ``factor``. The measurements of the markers keep
    theirs: a handful per photo, each made on its own."""
    return pb if factor == 1.0 else replace(pb, pixel_sigma=pb.pixel_sigma * factor)


def adjust_to_references(pb: Problem, max_iterations: int = 100, progress: Progress | None = None,
                         solver: str = "auto", keep_controls: bool = False) -> tuple[Result, dict]:
    """:func:`adjust` of a block that has to honour its control points (the comment at
    :data:`REFERENCE_CONFIDENCE` says what is done and why it is hedged). The block is adjusted by the stated
    weights; if its control points - the suspects among them set aside (:func:`suspect_controls`) - are then
    farther from it than correct ones would be (:func:`reference_bounds`), the sigma of the tie points is raised
    by one factor and the block adjusted again from there, without the suspects, until the misfit is one correct
    data give. The path ends without that where the photos would move more than :data:`BLOCK_SHIFT_MAX` times
    what the control points were off, the factor would pass :data:`TIE_SIGMA_MAX`, :data:`REFERENCE_STAGES`
    adjustments were made or the misfit stopped falling; the block returned is then the one of the stated
    weights - or the last loosened one within the limits, if its misfit is within :data:`REFERENCE_NEAR` times
    the bound. Where the data do not
    say which of several control points is off, or setting one aside would leave fewer than
    :data:`SUSPECT_JUDGED`, none is set aside (``doubtful``: all stay in the adjustment) and the block is that of
    the stated weights, not judged; and the tie points are never loosened for fewer than :data:`SUSPECT_JUDGED`
    control points. ``keep_controls``: no suspect
    is sought - the word of who knows the control points to be right, where one of them was set aside because it
    alone samples a deformation of the block.

    A block that honours its control points by the stated weights is the block :func:`adjust` gives. A block with
    GNSS positions of its photos, with its rolling shutter in the adjustment, or without three control points to
    triangulate, is adjusted once, as stated (``reason`` says which).

    Returns the result - its iterations and seconds those of all the adjustments made, its reprojection error
    before that of the block as given; its ``cost`` and RMS are in units of the sigmas of its own adjustment -
    and the record: ``misfit_before`` (the block as given), ``misfit_after``, ``expected`` and ``bound`` (of
    correct data), ``factor`` (of the block returned), ``honoured`` (None when it was not judged), ``reason``
    (None, or one of the ``REFERENCES_*`` words), ``suspects`` (marker indices), ``doubtful`` (marker indices: one
    of them is off, the data do not say which), ``judged`` (how many control points the misfit is of: those
    triangulated, without the suspects), ``keep_controls`` (as asked), ``controls`` (per control point
    of the block returned: ``marker``, ``clicks``, ``error`` - the length of its residual, units of the problem -,
    ``ratio``, ``suspect``, ``doubtful``), ``click_sigma`` (pixels), ``shift`` and ``shift_allowed`` (how far the
    photos moved from the stated-weights adjustment, root mean square, and how far they may), ``focal_change``
    (the largest relative change of a focal length between the two) and ``stages`` (per adjustment: ``factor``,
    ``misfit``, ``shift``, ``iterations``, ``seconds``, ``termination``, ``function_tolerance``, ``kept``)."""
    progress = as_progress(progress)
    record = {"misfit_before": None, "misfit_after": None, "expected": None, "bound": None, "factor": 1.0,
              "honoured": None, "reason": None, "suspects": [], "doubtful": [], "judged": None,
              "keep_controls": bool(keep_controls), "controls": [], "click_sigma": None, "shift": None,
              "shift_allowed": None, "focal_change": None, "stages": []}
    rows = control_residuals(pb) if pb.gcps else []
    before = _misfit(rows)
    if pb.gnss or pb.rolling_shutter or before is None:
        record["reason"] = REFERENCES_GNSS if pb.gnss else REFERENCES_ROLLING_SHUTTER if pb.rolling_shutter \
            else REFERENCES_FEW
        if pb.gcps and not pb.gnss and before is not None:
            log.info("camera optimisation: with the rolling shutter in the adjustment the control points are "
                     "weighed as stated")
        return adjust(pb, max_iterations=max_iterations, progress=progress, solver=solver), record
    expected, bound = reference_bounds(len(rows))
    record.update(misfit_before=before, expected=expected, bound=bound)
    stages = record["stages"]

    def run(problem, factor, tolerance, done, share):
        extra = {} if tolerance == FUNCTION_TOLERANCE else {"function_tolerance": tolerance}
        res = adjust(_tie_sigmas(problem, factor), max_iterations=max_iterations,
                     progress=progress.sub(done, share), solver=solver, **extra)
        stages.append({"factor": float(factor), "misfit": None, "shift": 0.0, "iterations": int(res.iterations),
                       "seconds": float(res.seconds), "termination": res.termination,
                       "function_tolerance": float(tolerance), "kept": True})
        return res

    def set_aside(found):
        for m in found:
            log.warning("camera optimisation: control point %d disagrees with the block and with the other control "
                        "points, and is left out of the adjustment. Either its coordinates or its measurements in "
                        "the photos are wrong - correct them, or switch it off, and optimise again -, or it is "
                        "right and the block is really deformed where it alone can tell: then optimise again "
                        "keeping every control point (keep_controls)", m)
        suspects.extend(found)
        return replace(pb, gcps=[g for g in pb.gcps if g[0] not in suspects])

    def doubt(markers):
        log.warning("camera optimisation: control point %s: the others place it elsewhere, but they are too few to "
                    "say for sure that it is the wrong one, or which if they are several - or it is right, and "
                    "the block is really deformed there. All stay in the adjustment, the control points are not "
                    "said to be honoured and the tie points keep their sigma. If its coordinates or its "
                    "measurements in the photos are wrong, correct them or switch it off and optimise again; if "
                    "they are right, optimise again keeping every control point (keep_controls); more control "
                    "points would tell", ", ".join(str(m) for m in markers))
        return [int(m) for m in markers]

    # suspects are sought on the block as given, which no adjustment has yet bent towards a wrong coordinate
    suspects, doubtful, loose = [], [], pb
    if not keep_controls:
        found, doubtful = _seek_suspects(rows)
        if doubtful:
            doubtful = doubt(doubtful)
        if found and _misfit(rows, found) is not None:
            loose = set_aside(found)
    # by the stated weights; a block off its control points as given is taken there without the last digits, which
    # are asked for only if it then honours them (the adjustment adjust() makes)
    settled = bool(doubtful) or len(rows) - len(suspects) < SUSPECT_JUDGED  # the stated weights will be kept
    tolerance = FUNCTION_TOLERANCE if settled or (before <= bound and not suspects) \
        else REFERENCE_FUNCTION_TOLERANCE
    stated = run(loose, 1.0, tolerance, 0.0, 0.3)
    first = stated
    rows = control_residuals(problem_at(pb, stated))
    misfit = _misfit(rows, suspects)
    if misfit is None:  # the control points no longer triangulate: the result stands, unjudged
        record["reason"] = REFERENCES_FEW
        return stated, record
    stages[-1]["misfit"] = misfit
    back = [m for m in suspects for r in rows if r["marker"] == m and r["ratio"] <= SUSPECT_RATIO]
    if back:  # the block adjusted on the others passes by them: it was deformed there, they were not wrong
        log.info("camera optimisation: control point %s fits the block adjusted without it and is taken back in",
                 ", ".join(str(m) for m in back))
        suspects[:] = [m for m in suspects if m not in back]
        loose = replace(pb, gcps=[g for g in pb.gcps if g[0] not in suspects])
        stages[-1]["kept"] = False
        stated = run(problem_at(loose, stated), 1.0, tolerance, 0.3, 0.05)
        rows = control_residuals(problem_at(pb, stated))
        misfit = _misfit(rows, suspects)
        if misfit is None:
            record["reason"] = REFERENCES_FEW
            return stated, record
        stages[-1]["misfit"] = misfit
    if not keep_controls and not doubtful:  # and again where the stated weights leave the block
        found, doubtful = _seek_suspects([r for r in rows if r["marker"] not in suspects])
        if doubtful:
            doubtful = doubt(doubtful)
        if found and _misfit(rows, suspects + found) is not None:
            loose = set_aside(found)
            stages[-1]["kept"] = False
            stated = run(problem_at(loose, stated), 1.0, tolerance, 0.3, 0.1)
            rows = control_residuals(problem_at(pb, stated))
            misfit = _misfit(rows, suspects)
            if misfit is None:
                record["reason"] = REFERENCES_FEW
                return stated, record
            stages[-1]["misfit"] = misfit
    driving = [r for r in rows if r["marker"] not in suspects]
    expected, bound = reference_bounds(len(driving))
    record.update(expected=expected, bound=bound, suspects=[int(m) for m in suspects], doubtful=doubtful,
                  judged=len(driving))
    undecided = bool(doubtful)  # they vouch for no block, loosened or not
    unchecked = len(driving) < SUSPECT_JUDGED  # too few to have named a wrong one: nothing is loosened for them
    if tolerance != FUNCTION_TOLERANCE and (misfit <= bound or undecided or unchecked):
        tolerance = FUNCTION_TOLERANCE  # the stated weights are kept: to the last digit
        stages[-1]["kept"] = False
        stated = run(problem_at(loose, stated), 1.0, tolerance, 0.4, 0.2)
        rows = control_residuals(problem_at(pb, stated))
        misfit = _misfit(rows, suspects)
        if misfit is None:
            record["reason"] = REFERENCES_FEW
            return stated, record
        stages[-1]["misfit"] = misfit
        driving = [r for r in rows if r["marker"] not in suspects]
    start = len(stages) - 1  # the stage of the stated weights the others are measured from
    log.info("camera optimisation: tie points at their sigma, %d control points at %.2f times their uncertainty "
             "(correct ones: %.2f, %.2f at most; %d iterations, %s)", len(driving), misfit, expected, bound,
             stated.iterations, stated.termination)
    best, best_rows, best_stage, reason = stated, rows, start, None
    if undecided:
        reason = REFERENCES_DOUBT
    elif misfit > bound and unchecked:
        reason = REFERENCES_UNCHECKED
    elif misfit > bound:
        allowed = BLOCK_SHIFT_MAX * float(np.sqrt(np.mean([r["residual"] @ r["residual"] for r in driving])))
        record["shift_allowed"] = allowed
        current, factor, lowest, done = stated, 1.0, misfit, 0.6 if tolerance == FUNCTION_TOLERANCE else 0.4
        while True:
            if factor >= TIE_SIGMA_MAX or len(stages) - 1 - start >= REFERENCE_STAGES:
                reason = REFERENCES_CAP
                break
            factor = min(factor * max(stages[-1]["misfit"] / expected, TIE_SIGMA_STEP), TIE_SIGMA_MAX)
            share = 0.5 * (1.0 - done)
            res = run(problem_at(loose, current), factor, REFERENCE_FUNCTION_TOLERANCE, done, share)
            done += share
            now_rows = control_residuals(problem_at(pb, res))
            now = _misfit(now_rows, suspects)
            shift = float(np.sqrt(np.mean(np.sum((res.centres - stated.centres) ** 2, axis=1))))
            stages[-1].update(misfit=now, shift=shift)
            log.info("camera optimisation: tie points at %.3g times their sigma, control points at %s times their "
                     "uncertainty, photos moved %.3g (%.3g allowed; %d iterations, %s)", factor,
                     "?" if now is None else f"{now:.2f}", shift, allowed, res.iterations, res.termination)
            if now is None or shift > allowed:
                reason = REFERENCES_SHIFT if now is not None else REFERENCES_STALLED
                break
            if now > MISFIT_STILL_FALLS * stages[-2]["misfit"]:  # no nearer: not a block to prefer to the last
                reason = REFERENCES_STALLED
                break
            current, best, best_rows, best_stage, lowest = res, res, now_rows, len(stages) - 1, now
            if now <= bound:
                break
        if lowest > REFERENCE_NEAR * bound:  # not near: no weighting explains them, and nothing is loosened
            best, best_rows, best_stage, lowest = stated, rows, start, stages[start]["misfit"]
        misfit = lowest
    for k, stage in enumerate(stages):
        stage["kept"] = k == best_stage
    honoured = None if undecided else bool(misfit <= bound)
    kept = stages[best_stage]
    focal_change = max((float(abs(float(b[0]) / float(a[0]) - 1.0))
                        for a, b in zip(stated.camera_params, best.camera_params) if len(a) and float(a[0])),
                       default=0.0)
    record.update(misfit_after=misfit, factor=kept["factor"], honoured=honoured,
                  reason=None if honoured else reason, shift=kept["shift"], focal_change=focal_change,
                  click_sigma=best_rows[0]["click_sigma"] if best_rows else None,
                  controls=[{"marker": r["marker"], "clicks": r["clicks"],
                             "error": float(np.linalg.norm(r["residual"])), "ratio": r["ratio"],
                             "suspect": r["marker"] in suspects, "doubtful": r["marker"] in doubtful}
                            for r in best_rows])
    if honoured is False:
        log.warning("camera optimisation: the control points stay at %.2f times their uncertainty (correct ones: "
                    "%.2f at most) - %s: their coordinates, their accuracy and their measurements in the photos "
                    "are to check; the block is left as the tie points at %.3g times their sigma give it",
                    misfit, bound, {REFERENCES_SHIFT: "to fit them the photos would move far more than the "
                                    "control points are off, as with coordinates worse than their stated accuracy",
                                    REFERENCES_CAP: "the tie points cannot be loosened further",
                                    REFERENCES_STALLED: "loosening the tie points no longer brings the block "
                                    "nearer",
                                    REFERENCES_UNCHECKED: f"{len(driving)} control points are too few to check "
                                    f"each other (a wrong one among them could not be named), so the tie points "
                                    f"are not loosened for them: {SUSPECT_JUDGED} or more are needed"
                                    }.get(reason, "not honoured"), kept["factor"])
    best.iterations = sum(s["iterations"] for s in stages)
    best.seconds = sum(s["seconds"] for s in stages)
    best.reprojection_before, best.rms_before = first.reprojection_before, first.rms_before
    progress(1.0, f"Reprojection error {best.reprojection_before:.3f} -> {best.reprojection_after:.3f} px, control "
                  f"points at {misfit:.2f} times their uncertainty")
    return best, record


def evaluate(pb: Problem, loss: str = "none", loss_scale: float = 1.0) -> Evaluation:
    """``pb`` evaluated at the parameters it holds by the native engine (API 12; RuntimeError without
    it): the cost, the residual vector of the reference (:meth:`_Model.residuals`), the gradient of the
    cost in the columns of :class:`_Layout` and the Jacobian of the residuals on the structure of
    :meth:`_Model.sparsity`; ``loss`` with ``loss_scale`` on the tie points, as :func:`adjust` takes them.
    The problem is evaluated as given: the tie points :func:`adjust` leaves out (seen by fewer than two
    photos) count here, so on a problem with such points the cost is not that of a :class:`Result`."""
    from scipy.sparse import csr_matrix

    if loss not in LOSSES:
        raise ValueError(f"loss {loss!r}: none, huber or cauchy")
    fn = _native_function("bundle_evaluate")
    residuals, gradient, rows, cols, values, cost = fn(_to_native(pb), loss, float(loss_scale))
    jacobian = csr_matrix((values, (rows, cols)), shape=(len(residuals), _Layout(pb).size))
    return Evaluation(float(cost), np.asarray(residuals, float), np.asarray(gradient, float), jacobian)


def covariance_ready(pb: Problem) -> str | None:
    """``None`` when the native core can give the covariance of the free intrinsics of ``pb``
    (:func:`intrinsics_covariance`), else why not: the core switched off, missing or older than API 18, or a camera
    model that is not among the six of its projection kernels."""
    if not _native.enabled():
        return "the native core is switched off by PPG_NATIVE=0"
    if not _native.has("intrinsics_covariance") or (_native.api() or 0) < _native.INTRINSICS_API:
        return INTRINSICS_MISSING
    for model, *_ in pb.cameras:
        if not _native.supports(model):
            return f"camera model {model} is not in the native core"
    return None


def intrinsics_covariance(pb: Problem, loss: str = "none", loss_scale: float = 1.0,
                          reference_flight: int | None = None) -> tuple[np.ndarray, list[int]]:
    """The covariance of the free intrinsics of the cameras of ``pb`` at the parameters it holds, by the native
    engine (API 18; RuntimeError where it cannot run, :func:`covariance_ready`): the ``k x k`` block of the inverse
    of the normal matrix at their columns, taken from the system reduced to the cameras, in the order of the
    cameras and, within each, of its ``free_intrinsics`` - and how many of those columns each camera has. Its
    diagonal is the variance of each intrinsic; the other terms are what a function of several intrinsics needs -
    the displacement of a pixel by the radial terms together. ``loss`` with
    ``loss_scale`` on the tie points, as :func:`adjust` takes them. The accuracies of ``pb`` are taken as they
    are: a variance factor goes into them first (:func:`judge_intrinsics` does). ``reference_flight``: with
    ``gnss_bias``, the flight whose bias is held at zero - without control points the biases of all the flights
    and a shift of the block trade off. A normal matrix that cannot be inverted (a gauge left free, an intrinsic
    the observations do not hold) is a RuntimeError: nothing is regularised."""
    if loss not in LOSSES:
        raise ValueError(f"loss {loss!r}: none, huber or cauchy")
    reason = covariance_ready(pb)
    if reason is not None:
        raise RuntimeError(reason)
    fn = _native.kernel("bundle_intrinsics_covariance")
    flight = None if reference_flight is None else int(reference_flight)
    matrix, counts = fn(_to_native(pb), loss, float(loss_scale), flight)
    return np.asarray(matrix, float), [int(n) for n in counts]


def _free_intrinsics(pb: Problem) -> list:
    """The free intrinsics of each camera of ``pb`` (every parameter when the problem names none)."""
    return pb.free_intrinsics if pb.free_intrinsics is not None else [list(range(len(c[1]))) for c in pb.cameras]


def focal_free(pb: Problem) -> list[bool]:
    """Per camera of ``pb``, whether an adjustment of it refines its focal length (fx or fy of a model with two)."""
    free = _free_intrinsics(pb)
    return [any(k in _focal_indices(model) for k in free[c]) for c, (model, *_rest) in enumerate(pb.cameras)]


def runaways(model: str, start, end, free) -> dict:
    """The groups of a camera of ``model`` that an adjustment moved too far, from its parameters ``start`` to
    ``end``, among those it refined (``free``, the indices of its free intrinsics): ``"focal"`` with the largest
    share by which a focal length moved (fx and fy of a model with two) when that is above
    :data:`FOCAL_MOVE_HOLD`, ``"radial"`` with the change of the first radial term when that is above
    :data:`K1_MOVE_HOLD`; infinite for a value that is not a number."""
    groups, out = intrinsic_groups(model), {}
    start, end = np.asarray(start, float), np.asarray(end, float)
    focal = [k for k in groups["focal"] if k in free]
    if focal:
        share = np.abs(end[focal] / start[focal] - 1.0)
        share = float(share.max()) if np.all(np.isfinite(share)) else float("inf")
        if share > FOCAL_MOVE_HOLD:
            out["focal"] = share
    if groups["radial"] and groups["radial"][0] in free:
        change = abs(float(end[groups["radial"][0]] - start[groups["radial"][0]]))
        change = change if np.isfinite(change) else float("inf")
        if change > K1_MOVE_HOLD:
            out["radial"] = change
    return out


def tie_variance_factor(pb: Problem) -> float:
    """The variance factor of the tie points of ``pb`` at the parameters it holds: ``v^T P v / r`` of their own
    residuals (in units of ``pixel_sigma``), ``r`` their rows less the unknowns they determine - six per free
    photo, the free intrinsics, three per point. Observations behind their camera are left out; 1 when there is
    nothing to estimate it from (no redundancy, no residual). The square of what the tie points are worth against
    the accuracy the problem states for them: the factor the covariance of an adjustment is scaled by."""
    model = _Model(pb)
    rot, cen, params, pts, _mks, rs, _bias = model.unpack(model.start())
    uv = model._project(rot, cen, params, rs, pb.obs_image, pts[pb.obs_point], pb.obs_xy)
    r = (uv - pb.obs_xy) / pb.pixel_sigma
    seen = np.isfinite(r).all(axis=1)
    lay = model.lay
    unknowns = 6 * len(lay.free_images) + sum(len(f) for f in lay.free_intrinsics) + 3 * len(pb.points)
    redundancy = 2 * int(seen.sum()) - unknowns
    total = float(np.sum(r[seen] ** 2))
    return total / redundancy if redundancy > 0 and total > 0 else 1.0


def _held_markers(pb: Problem) -> Problem:
    """``pb`` without the markers that nothing holds - measured in fewer than two photos and not a control point
    (the end of a scale bar seen once) -, their observations and the bars that end on them: a marker like that
    has no position of its own."""
    if not len(pb.markers):
        return pb
    keep = np.bincount(np.asarray(pb.mobs_marker, int), minlength=len(pb.markers)) >= 2
    for m, _target, _sigma in pb.gcps:
        keep[m] = True
    if keep.all():
        return pb
    index = np.cumsum(keep) - 1
    sel = keep[np.asarray(pb.mobs_marker, int)]
    return replace(pb, markers=pb.markers[keep], mobs_image=pb.mobs_image[sel],
                   mobs_marker=index[np.asarray(pb.mobs_marker, int)[sel]], mobs_xy=pb.mobs_xy[sel],
                   gcps=[(int(index[m]), target, sigma) for m, target, sigma in pb.gcps],
                   bars=[(int(index[a]), int(index[b]), length, sigma) for a, b, length, sigma in pb.bars
                         if keep[a] and keep[b]])


def _with_gauge(pb: Problem) -> tuple[Problem, int | None]:
    """``pb`` as the covariance of its adjustment is taken (:func:`judge_intrinsics`): the same block, with nothing
    in it that the observations do not hold - the normal matrix must invert - and a gauge that adds nothing the
    block does not have. The tie points that cannot be adjusted are left out (:func:`_adjustable`), as are the
    markers nothing holds (:func:`_held_markers`); a photo with fewer than three observations has no pose of its
    own and is held as it is. What places the block is counted by what the photos see: three control points whose
    markers two photos or more measure, or three positions of photos that are not held (:attr:`Problem.absolute`
    counts what is stated). A block that nothing places has its first photo held, its place and its orientation,
    and - without a scale bar between measured markers - a position of the photo farthest from it whose sigma is
    :data:`GAUGE_SIGMA_EXTENTS` times their distance, its size: the two photos :func:`problem_from_chunk` holds
    for the solvers are more than a gauge, and a sd taken with them is too small. Positions with a bias per flight
    and no measured control point: the bias of one flight is held at zero (the frame of the positions; the biases
    of all the flights and a shift of the block would trade off). Returns the problem and that flight (None:
    none)."""
    keep = _adjustable(pb)
    out = replace(_held_markers(pb if keep.all() else _without_held(pb, keep)), gnss=list(pb.gnss))
    n = len(out.centres)
    seen = np.bincount(out.obs_image, minlength=n) + np.bincount(np.asarray(out.mobs_image, int), minlength=n)
    loose = {int(i) for i in np.flatnonzero(seen < 3)}
    measured = np.bincount(np.asarray(out.mobs_marker, int), minlength=len(out.markers)) >= 2
    placed = (sum(1 for m, _target, _sigma in out.gcps if measured[m]) >= 3
              or sum(1 for g in out.gnss if g[0] not in loose) >= 3)
    held = [i for i in range(n) if i not in loose]
    flight = None
    if placed or len(held) < 2:
        out.fixed_images = set(out.fixed_images) | loose
    else:
        first = held[0]
        distance = np.linalg.norm(out.centres[held] - out.centres[first], axis=1)
        far = held[int(np.argmax(distance))]
        out.fixed_images = loose | {first}
        if not any(measured[a] and measured[b] for a, b, *_rest in out.bars):
            flight = min((g[3] for g in out.gnss), default=1) - 1  # a flight of its own, without a bias
            sigma = GAUGE_SIGMA_EXTENTS * max(float(distance.max()), 1e-3)
            out.gnss.append((far, np.array(out.centres[far], float), np.full(3, sigma), flight))
    if out.gnss_bias and not any(measured[m] for m, _target, _sigma in out.gcps) and flight is None and out.gnss:
        flight = min(g[3] for g in out.gnss)
    return out, (flight if out.gnss_bias else None)


def corner_jacobians(model: str, params, width: float, height: float, indices) -> np.ndarray:
    """How the pixels at the four corners of a photo move with the parameters ``indices`` of its camera (``model``,
    ``params`` in COLMAP's order): ``d(u, v) / d(params[indices])`` at each corner, 4 x 2 x n, in the order
    ``(0, 0)``, ``(width, 0)``, ``(0, height)``, ``(width, height)`` - by central differences on COLMAP's
    projection of the rays that the camera without distortion sees there."""
    import pycolmap

    params = np.asarray(params, float)
    groups = intrinsic_groups(model)
    fx, fy = params[groups["focal"][0]], params[groups["focal"][-1]]
    cx, cy = (params[k] for k in groups["principal_point"])
    rays = np.array([[(u - cx) / fx, (v - cy) / fy, 1.0] for v in (0.0, height) for u in (0.0, width)])

    def pixels(values) -> np.ndarray:
        cam = pycolmap.Camera(model=model, width=int(width), height=int(height), params=[float(v) for v in values])
        return np.asarray(cam.img_from_cam(rays), float)[:, :2]

    out = np.zeros((4, 2, len(indices)))
    for j, k in enumerate(indices):
        step = 1e-6 * max(1.0, abs(float(params[k])))
        up, down = params.copy(), params.copy()
        up[k] += step
        down[k] -= step
        out[:, :, j] = (pixels(up) - pixels(down)) / (2.0 * step)
    return out


def corner_sd(model: str, params, width: float, height: float, indices, covariance) -> float:
    """The sd, in pixels, of the displacement that the parameters ``indices`` of a camera cause at a corner of its
    photo, ``covariance`` theirs: the square root of the trace of ``J C J^T`` (:func:`corner_jacobians`), at the
    corner where it is largest - the radial terms move the four corners alike, the tangential ones do not."""
    worst = max(float(np.trace(jac @ covariance @ jac.T))
                for jac in corner_jacobians(model, params, width, height, indices))
    return float(np.sqrt(max(worst, 0.0)))


def _conditional_covariance(matrix: np.ndarray, kept: list, gone: list) -> np.ndarray | None:
    """The covariance of the columns ``kept`` of ``matrix`` once the columns ``gone`` are held - what the
    covariance of the adjustment without them gives: ``S_kk - S_kg S_gg^-1 S_gk``. None where the block of the
    columns to hold cannot be inverted."""
    if not gone:
        return matrix[np.ix_(kept, kept)]
    block = matrix[np.ix_(gone, gone)]
    scale = np.sqrt(block.diagonal())
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0.0):
        return None
    cross = matrix[np.ix_(kept, gone)] / scale  # the columns to hold at unit variance: one scale for all of them
    try:
        solved = np.linalg.solve(block / np.outer(scale, scale), cross.T)
    except np.linalg.LinAlgError:
        return None
    return matrix[np.ix_(kept, kept)] - cross @ solved


def _radial_walk(probe: Problem, flight, c: int, terms: list, free: list, progress: Progress) -> dict:
    """The radial terms ``terms`` of camera ``c`` of ``probe`` (the problem as :func:`judge_intrinsics` takes its
    covariance: gauge, variance factor in the accuracies; ``flight`` its reference flight) walked along their
    valley (:data:`RADIAL_WALK_STEP_PX`), ``free`` the intrinsics free in the adjustment. Returns the record of the
    walk: ``optimum`` ("converged", "not converged", "failed"), ``at_optimum`` (the sd of the group at the optimum
    of the walk, None without it), ``largest`` (the largest sd met, None without any), ``steps`` ([shift at the
    corner in px, chi-square above the optimum, sd or None]) and ``stopped`` ({"-": why, "+": why}: "chi2",
    "not converged", "no covariance", "end", or "no optimum"). A walk that stops for anything but the chi-square
    or its end says so in the log. :class:`..core.progress.Cancelled` from ``progress`` goes through."""
    from ..core.progress import Cancelled

    record = {"optimum": "failed", "at_optimum": None, "largest": None, "steps": [],
              "stopped": {"-": "no optimum", "+": "no optimum"}}
    n = len(probe.cameras)
    index = {(o, k): j for j, (o, k) in enumerate((o, k) for o in range(n) for k in free[o])}
    columns = [index[(c, k)] for k in terms]

    def sd_at(problem: Problem) -> float | None:
        try:
            cov, _counts = intrinsics_covariance(problem, reference_flight=flight)
        except Cancelled:
            raise
        except RuntimeError:
            return None
        model, params, width, height = problem.cameras[c]
        value = corner_sd(model, params, float(width), float(height), terms, cov[np.ix_(columns, columns)])
        return float(value) if np.isfinite(value) else None

    total = 2 * RADIAL_WALK_STEPS + 1
    progress(0.0, "Checking the radial terms along their valley")
    try:
        best = _adjust_for_the_walk(replace(probe, free_intrinsics=free), max_iterations=RADIAL_WALK_ITERATIONS,
                                    progress=progress.sub(0.0, 1.0 / total))
    except Cancelled:
        raise
    except (RuntimeError, ValueError) as exc:
        log.info("camera optimisation: the radial terms of camera %d not walked along their valley: %s", c, exc)
        return record
    if not best.success:
        record["optimum"] = "not converged"
        log.info("camera optimisation: the radial terms of camera %d not walked along their valley: its adjustment "
                 "did not converge in %d iterations", c, RADIAL_WALK_ITERATIONS)
        return record
    record["optimum"] = "converged"
    start = problem_at(replace(probe, free_intrinsics=free), best)
    record["at_optimum"] = sd_at(start)
    model, params, width, height = start.cameras[c]
    gain = max(float(np.linalg.norm(jac[:, 0]))
               for jac in corner_jacobians(model, params, float(width), float(height), terms[:1]))
    held_here = [[k for k in free[o] if o != c or k not in terms] for o in range(n)]
    largest = record["at_optimum"]
    done = 1
    for side, sign in (("-", -1.0), ("+", 1.0)):
        record["stopped"][side] = "end"
        for step in range(1, RADIAL_WALK_STEPS + 1):
            shift = sign * step * RADIAL_WALK_STEP_PX
            progress(done / total, f"Checking the radial terms along their valley: step {done}")
            moved = [list(p) for p in best.camera_params]
            moved[c][terms[0]] += shift / gain
            trial = _problem_at(replace(start, free_intrinsics=held_here), start.rotations, start.centres, moved,
                                start.points, start.markers)
            try:
                res = _adjust_for_the_walk(trial, max_iterations=RADIAL_WALK_STEP_ITERATIONS,
                                           progress=progress.sub(done / total, 1.0 / total))
            except Cancelled:
                raise
            except (RuntimeError, ValueError):
                res = None
            done += 1
            if res is None or not res.success:
                record["stopped"][side] = "not converged"
                break
            rise = 2.0 * (res.cost - best.cost)
            if rise > RADIAL_WALK_CHI2:
                record["steps"].append([shift, float(rise), None])
                record["stopped"][side] = "chi2"
                break
            value = sd_at(replace(problem_at(trial, res), free_intrinsics=free))
            record["steps"].append([shift, float(rise), value])
            if value is None:
                record["stopped"][side] = "no covariance"
                break
            largest = value if largest is None else max(largest, value)
    record["largest"] = largest
    for side, why in record["stopped"].items():
        if why not in ("chi2", "end"):
            log.info("camera optimisation: the walk of the radial terms of camera %d along their valley stopped on "
                     "the %s side: %s", c, "negative" if side == "-" else "positive", why)
    progress(1.0, "Checking the radial terms along their valley: done")
    return record


def judge_intrinsics(pb: Problem, together: bool = False, marker_weight: float | None = None,
                     only: tuple | None = None, progress: Progress | None = None, walks: dict | None = None,
                     walk: bool = True) -> tuple[list, list, float | None]:
    """Which groups of the intrinsics of each camera an adjustment of ``pb`` determines, at the parameters of the
    problem (the rule of the rounds of the native mapper, group by group and on one scale). Per camera and per
    group of :data:`JUDGED` that the problem frees, the marginal sd of the group in the adjustment:

    * ``focal``: the relative sd of the focal length - the square root of the largest variance of its focal
      columns (fx and fy of a model with two) over its focal length; held above :data:`FOCAL_SD_HOLD`;
    * ``tangential``, ``principal_point``, ``radial``: the sd, in pixels, of the displacement the group causes at
      the corner of the photo (:func:`corner_sd`, from the covariance of the terms of the group); held above
      :data:`GROUP_SD_HOLD_PX`.

    Marginal: every intrinsic that is still to be refined is free with the group (a conditional sd, with the
    terms that trade with it held, is always smaller). The groups are judged in the order of :data:`JUDGED`, and
    what is held leaves the adjustment before the next group is judged - the covariance is taken again without
    it: the radial terms of a block that cannot tell its focal length from its height are determined once that
    focal length is held, and judged with it free they would look as lost as it is. The order is fixed - the
    focal length first, then from what a real lens needs least to what it needs most: the tangential terms, the
    principal point, the radial terms -, so that of two groups that trade with each other the earlier is given up
    and the later, judged without it, may stay; it does not follow how far each group is beyond its limit (the
    tangential terms of a ring flown once are less far beyond theirs than its radial terms are while they are
    free, and are the ones to give up).

    An earlier group that passed is given up as well for a later one that fails, where a lens needs it less: the
    later group is judged again without the earlier groups of its camera that are still free - the tangential
    terms first, then the principal point too - and where it then passes they are held in its place and it is
    refined; where it fails even without them it is held, and they stay free. The focal length stands first for
    what a flat block cannot tell, not because a lens can do without it: it is given up for the radial terms
    alone, when nothing else is enough, and never for the tangential terms or the principal point.

    A radial group that passes with an sd of at least :data:`RADIAL_WALK_FLOOR_PX` is walked along its valley
    first (:func:`_radial_walk`, once per camera, the walk reused by the re-judgements of ruling R25): on a flat
    block the covariance at radial terms off the true lens is taken on a block bent to suit them and finds them
    determined by that bend; where the largest sd met along the valley, as far as the observations allow, is more
    than :data:`RADIAL_WALK_FACTOR` times the sd at the parameters of the problem (the sd at the optimum of the walk
    among those met), the radial terms are judged - and their
    sd given - by it (engine-m3b Task C). ``walks``: a dict filled with the record of each walk, by camera
    (:func:`_radial_walk`, with ``plain``, the sd at the parameters of the problem, and ``sd``, the one the group is
    judged by); ``walk`` False: no walk, the cameras that would have been walked noted ``{"deferred": True}`` (a
    caller that judges the block again elsewhere walks there). ``progress``: the walk says each step and stops on a
    cancel (:class:`..core.progress.Cancelled`).

    ``together``: a group held for one camera is held for every camera that would refine it (COLMAP's adjustment
    refines a group for all its cameras or for none), and a later group is refined only where giving up the
    earlier groups of every camera lets it pass for all of them. Without a covariance (a normal matrix that
    cannot be inverted: an intrinsic the block does not hold at all) the group being judged is held for every
    camera, and the next one is judged without it.

    The covariance is scaled by the variance factor of the tie points (:func:`tie_variance_factor`: it goes into
    ``pixel_sigma``; the references keep the accuracy they state) and taken with the gauge of
    :func:`_with_gauge`. ``marker_weight``: the measurements of the markers are tie point observations, each
    counted so many times (COLMAP's adjustment has them so): their accuracy is that of the tie points, variance
    factor included, over its square root. Returns, per camera, ``{group: sd}`` (the sd the group is refined
    with, or the one it was held at; None for a group the problem does not free, or without a covariance) and
    ``{group: why}`` for the groups to hold - ``("sd", sd)``, ``("no covariance", message)``, ``("with",
    camera)`` or ``("for", (later group, its sd with this one free, its sd without))`` -, and the variance factor
    (None when the problem frees nothing that is judged: the core is not asked). RuntimeError where the core
    cannot give a covariance at all (:func:`covariance_ready`).

    ``only``: the groups to judge, the others left as free as the problem has them and not judged -
    ``("focal",)`` gives the sd of the focal length of a block from one covariance, every other intrinsic free
    with it."""
    n = len(pb.cameras)
    groups = [intrinsic_groups(model) for model, *_rest in pb.cameras]
    free = [list(f) for f in _free_intrinsics(pb)]
    sds = [dict.fromkeys(JUDGED) for _camera in range(n)]
    held: list = [{} for _camera in range(n)]
    wanted = [group for group in JUDGED if only is None or group in only]

    def refined(c: int, group: str) -> list:
        return [k for k in free[c] if k in groups[c][group]]

    if not any(refined(c, group) for c in range(n) for group in wanted):
        return sds, held, None
    reason = covariance_ready(pb)
    if reason is not None:
        raise RuntimeError(reason)
    probe, flight = _with_gauge(pb)
    factor = tie_variance_factor(probe)
    probe.pixel_sigma = float(probe.pixel_sigma) * float(np.sqrt(factor))
    if marker_weight:
        probe.marker_sigma = probe.pixel_sigma / float(np.sqrt(marker_weight))

    def covariance():
        """The covariance of what is still free with the column of each ``(camera, parameter)``, or None with why."""
        probe.free_intrinsics = [list(f) for f in free]
        try:
            matrix, _counts = intrinsics_covariance(probe, reference_flight=flight)
        except RuntimeError as exc:
            return None, str(exc)
        return matrix, {(c, k): j for j, (c, k) in enumerate((c, k) for c in range(n) for k in free[c])}

    def judged(c: int, group: str, block) -> tuple[float, float]:
        """The sd of ``group`` of camera ``c``, ``block`` the covariance of its terms that are free, and its limit."""
        model, params, width, height = pb.cameras[c]
        if block is None:
            return float("nan"), 0.0
        if group == "focal":
            return float(np.sqrt(max(float(block.diagonal().max()), 0.0))) / abs(float(params[0])), FOCAL_SD_HOLD
        return corner_sd(model, params, float(width), float(height), refined(c, group), block), GROUP_SD_HOLD_PX

    def without_earlier(group: str, failing: dict, earlier: list) -> dict:
        """Ruling R25: the cameras of ``failing`` ({camera: the sd ``group`` fails with}) whose ``group`` passes
        once earlier groups that are still free are held, with those groups and the sd it then has. The earlier
        groups are given up one more at a time (``earlier``, in the order they go), for the camera itself - for
        every camera with ``together``, where the group must then pass for all the cameras that fail."""
        saved: dict = {}
        for count in range(1, len(earlier) + 1):
            given = earlier[:count]
            pending = [c for c in failing if c not in saved]
            if not pending:
                break
            trial = {}
            for c in pending:
                owners = range(n) if together else [c]
                gone = [columns[(o, k)] for o in owners for e in given for k in refined(o, e)]
                if not gone:
                    continue
                kept = [columns[(c, k)] for k in refined(c, group)]
                sd, limit = judged(c, group, _conditional_covariance(matrix, kept, gone))
                if np.isfinite(sd):
                    sd = walked(c, group, sd, {o: given for o in owners})
                if np.isfinite(sd) and sd <= limit:
                    trial[c] = (list(given), sd)
            if together and len(trial) < len(pending):
                continue  # not for every camera: more is given up, or the group is held
            saved.update(trial)
        return saved

    progress = as_progress(progress)
    walks = {} if walks is None else walks

    def walked(c: int, group: str, sd: float, gone: dict) -> float:
        """The sd ``group`` of camera ``c`` is judged by: ``sd``, the one at the parameters of the problem, or the
        largest along its valley (:func:`_radial_walk`) where it is a radial group between the floor and the line
        and that walk finds the covariance there does not describe the block. ``gone`` ({camera: groups}): what is
        held besides what is held already, for a camera that has not been walked yet."""
        if group not in WALKED or not RADIAL_WALK_FLOOR_PX <= sd <= GROUP_SD_HOLD_PX:
            return sd
        if c not in walks:
            if not walk:
                walks[c] = {"deferred": True, "plain": float(sd), "sd": float(sd)}
                return sd
            now = [[k for k in free[o] if not any(k in groups[o][g] for g in gone.get(o, ()))] for o in range(n)]
            record = _radial_walk(probe, flight, c, [k for k in now[c] if k in groups[c][group]], now,
                                  progress.sub(0.0, 1.0))
            record["plain"] = float(sd)
            walks[c] = record
        record = walks[c]
        if record.get("deferred"):
            return sd
        # against the sd at the parameters of the problem, not at the optimum of the walk: the optimum is itself a
        # point of the valley (a flat ring 2 px off: 0.35 px at the problem, 0.65 px at the optimum, 3.7 px along
        # the valley), and its sd counts among those met (``largest``)
        judged_by = record["largest"] if (record["largest"] is not None
                                          and record["largest"] > RADIAL_WALK_FACTOR * sd) else sd
        record["sd"] = float(max(record.get("sd", 0.0), judged_by))
        return judged_by

    matrix, columns = covariance()  # without a covariance: None and the reason in place of the columns
    for position, group in enumerate(JUDGED):
        if group not in wanted:
            continue
        failing: dict = {}
        for c in range(n):
            terms = refined(c, group)
            if not terms:
                continue
            if matrix is None:
                held[c][group] = ("no covariance", str(columns))
                continue
            index = [columns[(c, k)] for k in terms]
            sd, limit = judged(c, group, matrix[np.ix_(index, index)])
            if not np.isfinite(sd):
                held[c][group] = ("no covariance", "its variance is not a number")
                continue
            sd = walked(c, group, sd, {})
            sds[c][group] = sd
            if sd > limit:
                failing[c] = sd
        # the earlier groups that go for it, the first to go first, and only those a lens needs less than this
        # one: the focal length - first in the order for what a flat block cannot tell, not because a lens can
        # do without it - goes for the radial terms alone, and last
        earlier = [g for g in JUDGED[:position] if g != "focal" and g in wanted]
        if group == JUDGED[-1]:
            earlier += [g for g in JUDGED[:position] if g == "focal" and g in wanted]
        saved = without_earlier(group, failing, earlier) if failing and matrix is not None else {}
        given_up: dict = {}  # {camera: [earlier groups held in place of this one]}
        for c, sd in failing.items():
            if c in saved:
                given, after = saved[c]
                sds[c][group] = after
                for owner in (range(n) if together else [c]):
                    for e in given:
                        if refined(owner, e) and e not in held[owner]:
                            held[owner][e] = ("for", (group, sd, after)) if owner == c else ("with", c)
                            given_up.setdefault(owner, []).append(e)
            else:
                held[c][group] = ("sd", sd)
        holders = [c for c in range(n) if group in held[c]]
        if holders and together:
            for c in range(n):
                if refined(c, group) and group not in held[c]:
                    held[c][group] = ("with", holders[0])
        for c in range(n):
            gone = set(given_up.get(c, ())) | ({group} if group in held[c] else set())
            free[c] = [k for k in free[c] if not any(k in groups[c][g] for g in gone)]
        still = [later for later in JUDGED[position + 1:] if later in wanted]
        if (holders or given_up) and any(refined(c, later) for c in range(n) for later in still):
            matrix, columns = covariance()  # what is still to judge, in the adjustment without what was held
    return sds, held, factor


def _problem_at(pb: Problem, rotations, centres, camera_params, points, markers) -> Problem:
    cameras = [(model, [float(v) for v in params], width, height)
               for (model, _old, width, height), params in zip(pb.cameras, camera_params)]
    return replace(pb, rotations=np.array(rotations, float), centres=np.array(centres, float), cameras=cameras,
                   points=np.array(points, float).reshape(-1, 3), markers=np.array(markers, float).reshape(-1, 3))


def problem_at(pb: Problem, res: Result) -> Problem:
    """``pb`` started where ``res`` ended: its rotations, centres, intrinsics, points and markers replaced
    by those of ``res`` and nothing else (the other fields are shared with ``pb``; the rolling-shutter
    velocities and the GNSS biases of a result have no place in a problem, which starts them at zero; the
    tie points :func:`adjust` left out are kept, where they started)."""
    return _problem_at(pb, res.rotations, res.centres, res.camera_params, res.points, res.markers)


# ---------------------------------------------------------------- a chunk as a problem
def flights(cameras) -> dict:
    """Camera key -> flight number: the photos in the order they were taken, a new flight after a
    pause longer than :data:`FLIGHT_GAP_S` (and per sensor); photos without a date: flight 0."""
    from datetime import datetime

    def when(c):
        t = (c.meta or {}).get("datetime")
        try:
            return datetime.strptime(str(t)[:19], "%Y:%m:%d %H:%M:%S").timestamp()
        except (TypeError, ValueError):
            return None

    out, last, number = {}, {}, 0
    dated = sorted(((when(c), c) for c in cameras if when(c) is not None), key=lambda p: p[0])
    for t, c in dated:
        prev = last.get(c.sensor_key)
        if prev is None or t - prev[0] > FLIGHT_GAP_S:
            number += 1
            last[c.sensor_key] = (t, number)
        else:
            last[c.sensor_key] = (t, prev[1])
        out[c.key] = last[c.sensor_key][1]
    for c in cameras:
        out.setdefault(c.key, 0)
    return out


# the COLMAP camera models with one focal length (f, cx, cy, ...): the others have two (fx, fy, cx, cy, ...)
_SINGLE_FOCAL = ("SIMPLE_PINHOLE", "SIMPLE_RADIAL", "RADIAL", "SIMPLE_RADIAL_FISHEYE", "RADIAL_FISHEYE")


# the radial and the tangential terms of the camera models of the native core, by their indices in COLMAP's order
_RADIAL = {"SIMPLE_RADIAL": (3,), "RADIAL": (3, 4), "OPENCV": (4, 5), "FULL_OPENCV": (4, 5, 8, 9, 10, 11)}
_TANGENTIAL = {"OPENCV": (6, 7), "FULL_OPENCV": (6, 7)}


def intrinsic_groups(model_name: str) -> dict:
    """The parameters of a COLMAP camera model by group, by their indices: ``focal`` (one or two),
    ``principal_point``, ``radial`` (the first of them k1) and ``tangential`` - the last two for the six models
    of the native core (empty for another model): what the camera optimisation holds or refines together."""
    return {"focal": _focal_indices(model_name), "principal_point": _principal_point(model_name),
            "radial": _RADIAL.get(model_name, ()), "tangential": _TANGENTIAL.get(model_name, ())}


def _principal_point(model_name: str) -> tuple[int, int]:
    """The indices of the principal point among the parameters of a COLMAP camera model."""
    return (1, 2) if model_name in _SINGLE_FOCAL else (2, 3)


def _focal_indices(model_name: str) -> tuple[int, ...]:
    """The indices of the focal length among the parameters of a COLMAP camera model: one (f) or two (fx, fy)."""
    return (0,) if model_name in _SINGLE_FOCAL else (0, 1)


def hold_focal_length(pb: Problem) -> None:
    """The focal length of every camera of ``pb`` taken out of its free parameters, in place (what ``hold_focal``
    of :func:`problem_from_chunk` does as the problem is built); the rest of the calibration stays as free as it
    was. The camera optimisation does this to a block whose references do not place it (:attr:`Problem.absolute`
    False): photos of flat ground taken from one height cannot tell the focal length from the depth of the scene,
    the two scale together at the same cost, and a Newton solver walks that valley."""
    if pb.free_intrinsics is None:  # the solvers' default: every parameter free
        pb.free_intrinsics = [list(range(len(c[1]))) for c in pb.cameras]
    for n, (model_name, *_rest) in enumerate(pb.cameras):
        focal = _focal_indices(model_name)
        pb.free_intrinsics[n] = [k for k in pb.free_intrinsics[n] if k not in focal]


def problem_from_reconstruction(rec) -> tuple[Problem, dict]:
    """The plain adjustment of a reconstruction (its internal frame): the tie points of its posed images and
    nothing else - no markers, no references -, every camera with its focal length and distortion free and
    its principal point held, the first posed image and the one farthest from it held as the place and the
    size of the block. It is the tie part of :func:`problem_from_chunk`, which starts from it, and the
    problem ``ppg bench adjust`` gives COLMAP, the native solver and scipy alike. Returns the problem and
    the ids :func:`write_back` needs (``markers`` empty). A reconstruction with rigs (faces of 360-degree
    photos) is refused (ValueError)."""
    if any(len(list(f.image_ids)) > 1 for f in rec.frames.values()):
        raise ValueError("the reconstruction has rigs (faces of 360-degree photos): use COLMAP's adjustment")
    image_ids = [iid for iid, img in rec.images.items() if img.has_pose]
    index = {iid: n for n, iid in enumerate(image_ids)}
    cam_ids = sorted({rec.images[iid].camera_id for iid in image_ids})
    cam_index = {c: n for n, c in enumerate(cam_ids)}
    rotations, centres = [], []
    for iid in image_ids:
        pose = rec.images[iid].cam_from_world()
        m = np.asarray(pose.matrix())
        rotations.append(m[:3, :3])
        centres.append(-m[:3, :3].T @ m[:3, 3])
    cameras = [(rec.cameras[c].model.name, list(rec.cameras[c].params), rec.cameras[c].width, rec.cameras[c].height)
               for c in cam_ids]
    # tie points: the observations are read photo by photo (the features of a photo that have a point: one call
    # each; by the tracks, an element at a time, a block of twenty million observations took two minutes) and
    # put in the order of their points
    point_ids = list(rec.points3D)
    sorted_ids = np.array(point_ids, np.int64)
    by_id = np.argsort(sorted_ids, kind="stable")
    sorted_ids = sorted_ids[by_id]
    oi, op, oxy = [], [], []
    for n, iid in enumerate(image_ids):
        seen = rec.images[iid].get_observation_points2D()
        if not seen:
            continue
        ids_seen = np.fromiter((p.point3D_id for p in seen), np.int64, len(seen))
        at = np.minimum(np.searchsorted(sorted_ids, ids_seen), len(sorted_ids) - 1)
        held = sorted_ids[at] == ids_seen if len(sorted_ids) else np.zeros(len(seen), bool)  # a point the model has
        oxy.append(np.array([p.xy for p in seen], float).reshape(-1, 2)[held])
        op.append(by_id[at[held]] if len(sorted_ids) else np.zeros(0, int))
        oi.append(np.full(int(held.sum()), n, int))
    oi = np.concatenate(oi) if oi else np.zeros(0, int)
    op = np.concatenate(op).astype(int) if op else np.zeros(0, int)
    oxy = np.concatenate(oxy) if oxy else np.zeros((0, 2))
    order = np.argsort(op, kind="stable")  # the observations of a point together, its photos in their order
    points = np.array([rec.points3D[pid].xyz for pid in point_ids], float).reshape(-1, 3)
    image_camera = np.array([cam_index[rec.images[i].camera_id] for i in image_ids])
    pb = Problem(np.array(rotations), np.array(centres), image_camera, cameras, points, oi[order], op[order],
                 oxy[order])
    pb.free_intrinsics = [[k for k in range(len(params)) if k not in _principal_point(model)]
                          for model, params, _width, _height in cameras]
    if len(image_ids) >= 2:  # the block needs a place and a size: the first photo and the farthest hold them
        far = int(np.argmax(np.linalg.norm(pb.centres - pb.centres[0], axis=1)))
        pb.fixed_images = {0, far}
    return pb, {"images": image_ids, "cameras": cam_ids, "points": point_ids, "markers": []}


def problem_from_chunk(chunk, rec, use_markers: bool = True, gnss: str = "off", rolling_shutter: bool = False,
                       fit_principal_point: bool = False, hold_focal: bool = False) -> tuple[Problem, dict]:
    """The adjustment of ``chunk`` (its reconstruction ``rec``, internal frame): tie points
    (:func:`problem_from_reconstruction`, whose gauge and free calibration give way to the chunk's own: the
    photos and sensors held, the focal length and the principal point as asked, a photo held only when the
    block has no references to place it); with ``use_markers`` the measured projections of the markers, the
    control points (enabled reference, not check points) with their accuracy and the enabled control scale
    bars; with ``gnss`` "plain" or "bias" the camera references (with a bias per flight); rolling shutter.
    ``hold_focal``: the focal lengths are not refined (photos looking down from one height cannot
    tell them from the distance to the ground). Returns the problem and the ids that
    :func:`write_back` needs."""
    from ..markers import gcp
    from .sfm import _rec_fixed_cameras

    pb, ids = problem_from_reconstruction(rec)
    s = float(chunk.scale) if chunk.transform is not None else 1.0
    names = chunk.meta["sfm"]["names"]
    key_of = {v: int(k) for k, v in names.items()}
    image_ids, cam_ids, cameras = ids["images"], ids["cameras"], pb.cameras
    index = {iid: n for n, iid in enumerate(image_ids)}
    pb.rolling_shutter, pb.gnss_bias = rolling_shutter, gnss == "bias"
    if rolling_shutter:  # the prior as pixels of shift: the depth of the scene and the focal length of each photo
        focal = np.array([float(cameras[c][1][0]) for c in pb.image_camera])
        depth = np.ones(len(image_ids))
        for n in range(len(image_ids)):
            sel = pb.obs_point[pb.obs_image == n]
            if len(sel):
                z = (pb.points[sel] - pb.centres[n]) @ pb.rotations[n][2]
                depth[n] = float(np.median(z[z > 0])) if (z > 0).any() else 1.0
        pb.rs_sigma = ROLLING_SHUTTER_SIGMA_PX * depth / focal
        pb.rs_sigma_angular = ROLLING_SHUTTER_SIGMA_PX / focal
    # what stays as it is (in place of the gauge and the free calibration of the plain problem)
    fixed = _rec_fixed_cameras(chunk, rec)  # the COLMAP camera ids whose calibration is held
    pb.fixed_images = set()  # no pose is held here: the gauge is decided below, from the references of the block
    pb.free_intrinsics = []
    for c in cam_ids:
        model_name = rec.cameras[c].model.name
        n = len(rec.cameras[c].params)
        held = {chunk.sensors[chunk.camera(key_of[rec.images[i].name]).sensor_key].fixed
                for i in image_ids if rec.images[i].camera_id == c and rec.images[i].name in key_of}
        if True in held or c in fixed:
            pb.free_intrinsics.append([])
            continue
        principal = _principal_point(model_name)
        focal = _focal_indices(model_name) if hold_focal else ()
        pb.free_intrinsics.append([k for k in range(n) if (fit_principal_point or k not in principal) and k not in focal])
    marker_keys = []
    if use_markers:
        controls = {m.key: m for m in gcp.control_markers(chunk)}
        bars = gcp.control_scalebars(chunk)
        wanted = set(controls) | {k for sb in bars for k in (sb.marker_a, sb.marker_b)}
        mi, mm, mxy, positions = [], [], [], []
        by_name = {rec.images[i].name: index[i] for i in image_ids}
        for m in chunk.markers:
            if m.key not in wanted:
                continue
            obs = [(by_name[names[str(k)]], p.x, p.y) for k, p in m.projections.items()
                   if p.measured and names.get(str(k)) in by_name]
            if m.position is None and m.key not in controls:
                continue
            start = np.asarray(m.position, float) if m.position is not None else \
                chunk.to_internal(np.asarray([m.reference.location], float))[0]
            if len(obs) == 0 and m.key not in controls:
                continue
            n = len(marker_keys)
            marker_keys.append(m.key)
            positions.append(start)
            for i, x, y in obs:
                mi.append(i)
                mm.append(n)
                mxy.append((x, y))
        pb.markers = np.array(positions, float).reshape(-1, 3)
        pb.mobs_image, pb.mobs_marker = np.array(mi, int), np.array(mm, int)
        pb.mobs_xy = np.array(mxy, float).reshape(-1, 2)
        mpos = {k: n for n, k in enumerate(marker_keys)}
        for k, m in controls.items():
            if k in mpos:
                target = chunk.to_internal(np.asarray([m.reference.location], float))[0]
                sigma = np.maximum(np.asarray(m.reference.accuracy, float), 1e-6) / s
                pb.gcps.append((mpos[k], target, sigma))
        for sb in bars:
            if sb.marker_a in mpos and sb.marker_b in mpos:
                pb.bars.append((mpos[sb.marker_a], mpos[sb.marker_b], sb.distance / s, max(sb.accuracy, 1e-6) / s))
    if gnss in ("plain", "bias"):
        groups = flights(chunk.cameras)
        cams = {iid: chunk.camera(key_of[rec.images[iid].name]) for iid in image_ids if rec.images[iid].name in key_of}
        # each position in the coordinate system of the chunk (one read in longitude and latitude is converted; one
        # that cannot be, on a chunk still in local coordinates, is left out)
        positions, _crs = gcp.camera_references(chunk, [c for c in cams.values() if c.reference.enabled], chunk.crs)
        for iid, cam in cams.items():
            if cam.key in positions:
                target = chunk.to_internal(np.asarray([positions[cam.key]], float))[0]
                sigma = np.maximum(np.asarray(cam.reference.accuracy, float), 1e-6) / s
                pb.gnss.append((index[iid], target, sigma, groups.get(cam.key, 0)))
    if not pb.absolute and not pb.fixed_images and len(image_ids) >= 2:  # nothing places the block
        pb.fixed_images = {0}  # the block needs a place: the first photo holds it
        if not pb.bars:  # and a size: the second one too
            far = int(np.argmax(np.linalg.norm(pb.centres - pb.centres[0], axis=1)))
            pb.fixed_images.add(far)
    ids["markers"] = marker_keys
    return pb, ids


def write_back(chunk, rec, ids: dict, result: Result) -> None:
    """The adjusted poses, calibrations and points into ``rec``, the markers into the chunk, the
    rolling-shutter velocities into the cameras' ``meta["rolling_shutter"]``."""
    import pycolmap

    for n, iid in enumerate(ids["images"]):
        r = result.rotations[n]
        pose = pycolmap.Rigid3d(pycolmap.Rotation3d(r), -r @ result.centres[n])
        image = rec.images[iid]  # one photo per frame (checked): the frame takes the pose of its camera
        rec.frames[image.frame_id].set_cam_from_world(image.camera_id, pose)
    for n, c in enumerate(ids["cameras"]):
        rec.cameras[c].params = list(map(float, result.camera_params[n]))
    for n, pid in enumerate(ids["points"]):
        rec.points3D[pid].xyz = result.points[n]
    for n, key in enumerate(ids["markers"]):
        chunk.marker_by_key(key).position = np.asarray(result.markers[n], float)
    if result.rolling_shutter is not None:
        names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
        for n, iid in enumerate(ids["images"]):
            key = names.get(rec.images[iid].name)
            if key is not None:
                chunk.camera(key).meta["rolling_shutter"] = [float(v) for v in result.rolling_shutter[n]]
