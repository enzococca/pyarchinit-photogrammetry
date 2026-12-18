"""Make an Agisoft Metashape Professional project (.psx) from this folder (written by PyArchInit Photogrammetry).

Run it with Metashape Professional (the Standard edition has no Python):

    MetashapePro -r import_to_metashape.py [--save NAME] [--optimize] [--free-calibration] [--folder DIR]
                                           [--exit-code]

(on Windows ``metashape.exe -r ...``, on Linux ``metashape.sh -r ...``), or from *Tools > Run Script* with the same
arguments. It does the steps of README.txt with Metashape's public Python API only:

1. a new document with one chunk; the photos (``import_to_metashape.json``: their paths relative to this folder),
   labelled as in ``list.txt``;
2. the aligned cameras and the tie points of ``cameras.out`` (*Import Cameras*, Bundler, with ``list.txt``);
3. one sensor per ``calibration_<sensor>.xml``, the calibration loaded and kept fixed (``--free-calibration`` leaves
   it free for an optimisation);
4. the coordinate system (``crs.txt``), the camera reference (``reference_cameras.csv``, omega phi kappa), the
   markers (``reference_markers.csv``: Enabled 0 = check point) and where they were measured in the photos
   (``marker_projections.csv``, pinned);
5. *Update Transform*; with ``--optimize`` also *Optimize Cameras*;
6. the products present: dense cloud (LAZ/LAS), model (OBJ), DEM and orthomosaic (GeoTIFF);
7. the project saved as ``NAME.psx`` (the chunk label by default; an existing project is never overwritten: the
   first free ``NAME_<n>.psx`` is used).

What was done goes to ``import_to_metashape_result.json`` (counts, warnings, the path of the project) and
``import_to_metashape.log``. On an error the result says so, the project this run began is removed (never a half
project), and - only with ``--exit-code``, which the program passes when it launches Metashape - Metashape exits with a
code other than 0; from *Tools > Run Script* the script just returns and Metashape stays open. While it runs the result
says ``"state": "running"`` with the path of the project begun, so that a program that stops Metashape can remove it.

Pixels: Metashape puts the centre of the first pixel at (0.5, 0.5), as this program does (COLMAP): the
coordinates of ``marker_projections.csv`` are used as they are.
"""
import csv
import json
import os
import shutil
import sys
import time
import traceback

SETUP = "import_to_metashape.json"
RESULT = "import_to_metashape_result.json"
LOG = "import_to_metashape.log"


class Run:
    """The record of a run: steps, counts, warnings; written to the result JSON and the log."""

    def __init__(self, folder):
        self.folder = folder
        self.created = None  # the project this run began (its name was free): removed if the run fails
        self.data = {"ok": False, "state": "starting", "steps": [], "warnings": [], "counts": {}, "products": [], "psx": None,
                     "metashape": None, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.lines = []

    def log(self, text):
        line = time.strftime("%H:%M:%S ") + str(text)
        self.lines.append(line)
        print(line)
        sys.stdout.flush()

    def step(self, text):
        self.data["steps"].append(text)
        self.log(text)

    def warn(self, text):
        self.data["warnings"].append(text)
        self.log("warning: " + text)

    def write(self):
        self.data["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(self.folder, RESULT), "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=1)
        with open(os.path.join(self.folder, LOG), "w", encoding="utf-8") as fh:
            fh.write("\n".join(self.lines) + "\n")


def parse_args(argv):
    import argparse

    p = argparse.ArgumentParser(prog="import_to_metashape.py", description="Metashape project from this folder")
    p.add_argument("--folder", default=None, help="the export folder (default: the folder of this script)")
    p.add_argument("--save", default=None, help="name of the project (without .psx; default: the chunk label)")
    p.add_argument("--optimize", action="store_true", help="also Optimize Cameras after Update Transform")
    p.add_argument("--free-calibration", action="store_true", help="leave the calibrations free (not fixed)")
    p.add_argument("--no-products", action="store_true", help="leave out the dense cloud, model, DEM, orthomosaic")
    p.add_argument("--exit-code", action="store_true",
                   help="on an error end Metashape with code 2 (for a launch with -r; never from Tools > Run Script)")
    return p.parse_args(argv)


def read_csv(path):
    """Rows of a CSV of the export, without the header (its first cell starts with #)."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.reader(fh) if r]
    return [r for r in rows if not r[0].startswith("#")]


def free_name(folder, name):
    """``name.psx`` in ``folder``, or the first ``name_<n>.psx`` that does not exist."""
    path = os.path.join(folder, name + ".psx")
    n = 2
    while os.path.exists(path) or os.path.exists(path[:-4] + ".files"):
        path = os.path.join(folder, "%s_%d.psx" % (name, n))
        n += 1
    return path


def safe_name(text):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(text)).strip(".") or "project"


def find_photo(folder, photo):
    """The file of a photo: its path relative to the folder, else ``images/<name>`` or ``<name>`` in it."""
    for rel in (photo.get("path"), "images/" + photo["name"], photo["name"]):
        if rel:
            path = os.path.normpath(os.path.join(folder, rel))
            if os.path.isfile(path):
                return path
    return None


def coordinate_system(Metashape, crs):
    """Metashape's coordinate system of ``crs`` (the ``crs`` entry of the setup)."""
    if crs.get("local"):
        return Metashape.CoordinateSystem('LOCAL_CS["Local Coordinates (m)",LOCAL_DATUM["Local Datum",0],'
                                          'UNIT["metre",1,AUTHORITY["EPSG","9001"]]]')
    if crs.get("epsg"):
        return Metashape.CoordinateSystem("EPSG::%d" % int(crs["epsg"]))
    cs = Metashape.CoordinateSystem()
    cs.init(crs["wkt1"])
    return cs


def build(Metashape, folder, setup, args, run):
    files = setup["files"]
    run.data["metashape"] = Metashape.app.version
    run.step("Metashape %s, folder %s" % (Metashape.app.version, folder))
    name = safe_name(args.save or setup.get("project") or setup.get("chunk") or "project")
    if name.lower().endswith(".psx"):
        name = name[:-4]
    psx = free_name(folder, name)
    if os.path.basename(psx) != name + ".psx":
        run.warn("%s.psx exists already: the project is saved as %s" % (name, os.path.basename(psx)))

    # -- photos
    photos = setup["photos"]
    paths, missing = [], []
    for ph in photos:
        path = find_photo(folder, ph)
        (paths.append(path) if path else missing.append(ph["name"]))
    if missing:
        more = "" if len(missing) <= 10 else " and %d more" % (len(missing) - 10)
        raise RuntimeError("photos not found (paths in %s, relative to this folder): %s%s"
                           % (SETUP, ", ".join(missing[:10]), more))
    doc = Metashape.Document()
    chunk = doc.addChunk()
    chunk.label = setup.get("chunk") or name
    doc.save(psx)  # products are stored beside the project: it needs its path first
    run.created = psx
    run.data["psx"] = psx
    run.data["state"] = "running"
    run.write()  # a program that stops Metashape now knows which project to remove
    chunk = doc.chunk
    chunk.addPhotos(paths, load_reference=False, load_xmp_calibration=False, load_xmp_orientation=False,
                    load_xmp_accuracy=False, load_xmp_antenna=False)
    cameras = [c for c in chunk.cameras]
    if len(cameras) != len(photos):
        raise RuntimeError("Metashape added %d photos of %d" % (len(cameras), len(photos)))
    for cam, ph in zip(cameras, photos):
        cam.label = ph["label"]
    run.data["counts"]["photos"] = len(cameras)
    run.step("%d photos added" % len(cameras))

    # -- cameras and tie points (Bundler)
    chunk.importCameras(os.path.join(folder, files["cameras"]), format=Metashape.CamerasFormatBundler,
                        image_list=os.path.join(folder, files["list"]), load_image_list=True)
    aligned = sum(1 for c in chunk.cameras if c.transform is not None)
    run.data["counts"]["aligned"] = aligned
    if not aligned:
        raise RuntimeError("Import Cameras (Bundler) aligned no photo")
    if aligned != setup.get("aligned", aligned):
        run.warn("%d photos aligned in Metashape, %d in the export" % (aligned, setup["aligned"]))
    run.step("%d cameras aligned from %s" % (aligned, files["cameras"]))

    # -- sensors and calibrations
    by_label = {c.label: c for c in chunk.cameras}
    old = set(s.key for s in chunk.sensors)
    for sensor_setup in setup["sensors"]:
        calib = Metashape.Calibration()
        calib.load(os.path.join(folder, sensor_setup["file"]), format=Metashape.CalibrationFormatXML)
        s = chunk.addSensor()
        s.label = sensor_setup["label"]
        s.type = Metashape.Sensor.Type.Fisheye if sensor_setup.get("projection") == "fisheye" \
            else Metashape.Sensor.Type.Frame
        s.width, s.height = int(sensor_setup["width"]), int(sensor_setup["height"])
        s.user_calib = calib
        try:
            s.calibration = calib  # the adjusted calibration too, so that the project starts from it
        except Exception as exc:  # read-only in some versions: user_calib is what an optimisation starts from
            run.log("calibration of %s not set directly (%s): user calibration only" % (s.label, exc))
        s.fixed_calibration = not args.free_calibration
        n = 0
        for label in sensor_setup["cameras"]:
            cam = by_label.get(label)
            if cam is not None:
                cam.sensor = s
                n += 1
        run.step("sensor %s: %s, %d photos%s" % (s.label, sensor_setup["file"], n,
                                                 "" if args.free_calibration else ", calibration fixed"))
    unused = [s for s in chunk.sensors if s.key in old and not any(c.sensor == s for c in chunk.cameras)]
    if unused:
        try:
            chunk.remove(unused)
        except Exception as exc:
            run.log("the sensor Metashape made from the photos stays (not removed: %s)" % exc)
    run.data["counts"]["sensors"] = len(setup["sensors"])

    # -- coordinate system and reference
    crs = coordinate_system(Metashape, setup["crs"])
    chunk.crs = crs
    for attr in ("camera_crs", "marker_crs"):
        if hasattr(chunk, attr):
            try:
                setattr(chunk, attr, None)
            except Exception:
                pass
    chunk.euler_angles = Metashape.EulerAnglesOPK
    n_ref = 0
    for row in read_csv(os.path.join(folder, files["reference_cameras"])):
        cam = by_label.get(row[0])
        if cam is None:
            continue
        x, y, z, o, p, k, ax, ay, az = (float(v) for v in row[1:10])
        cam.reference.location = Metashape.Vector([x, y, z])
        cam.reference.location_accuracy = Metashape.Vector([ax, ay, az])
        cam.reference.rotation = Metashape.Vector([o, p, k])
        cam.reference.enabled = True
        n_ref += 1
    run.data["counts"]["camera_references"] = n_ref
    markers = {}
    controls = checks = 0
    for row in read_csv(os.path.join(folder, files["reference_markers"])):
        m = chunk.addMarker()
        m.label = row[0]
        m.reference.location = Metashape.Vector([float(v) for v in row[1:4]])
        m.reference.accuracy = Metashape.Vector([float(v) for v in row[4:7]])
        m.reference.enabled = row[7].strip() == "1"
        controls += m.reference.enabled
        checks += not m.reference.enabled
        markers[m.label] = m
    shift = float(setup.get("pixel_shift", 0.0))
    n_proj = 0
    for row in read_csv(os.path.join(folder, files["marker_projections"])):
        label, photo, u, v = row[0], row[1], float(row[2]) + shift, float(row[3]) + shift
        m, cam = markers.get(label), by_label.get(photo)
        if cam is None:
            continue
        if m is None:  # measured but without a reference: a marker all the same
            m = chunk.addMarker()
            m.label = label
            markers[label] = m
        m.projections[cam] = Metashape.Marker.Projection(Metashape.Vector([u, v]), True)
        n_proj += 1
    run.data["counts"].update(markers=len(markers), control_points=controls, check_points=checks,
                              marker_projections=n_proj)
    run.step("reference: %d cameras, %d markers (%d control, %d check), %d marker projections"
             % (n_ref, len(markers), controls, checks, n_proj))
    chunk.updateTransform()
    run.step("Update Transform")
    if args.optimize:
        chunk.optimizeCameras()
        run.step("Optimize Cameras")

    # -- products
    if not args.no_products:
        for product in setup.get("products", []):
            path = os.path.join(folder, product["file"])
            if not os.path.isfile(path):
                run.warn("%s not found: not imported" % product["file"])
                continue
            try:
                import_product(Metashape, chunk, product["kind"], path, crs)
            except Exception as exc:
                run.warn("%s not imported: %s" % (product["file"], exc))
                continue
            run.data["products"].append(product["file"])
            run.step("%s imported" % product["file"])
    doc.save(psx)
    run.data["counts"]["tie_points"] = tie_point_count(chunk)
    run.step("saved %s" % psx)
    run.data["ok"] = True
    run.data["state"] = "done"
    return psx


def remove_project(psx):
    """Remove a project and its ``.files`` folder; the errors met (a file Metashape keeps open)."""
    errors = []
    try:
        if os.path.exists(psx):
            os.remove(psx)
    except OSError as exc:
        errors.append(str(exc))
    files = psx[:-4] + ".files"
    if os.path.isdir(files):
        shutil.rmtree(files, onerror=lambda f, p, e: errors.append("%s: %s" % (p, e[1])))
    return errors


def tie_point_count(chunk):
    points = getattr(chunk, "tie_points", None) or getattr(chunk, "point_cloud", None)
    try:
        return len(points.points) if points is not None else 0
    except Exception:
        return None


def import_product(Metashape, chunk, kind, path, crs):
    """One product into the chunk, with the method of this version of Metashape (1.8 or 2.x)."""
    if kind == "point_cloud":
        fmt = Metashape.PointCloudFormatLAZ if path.lower().endswith(".laz") else Metashape.PointCloudFormatLAS
        if hasattr(chunk, "importPointCloud"):  # 2.x
            chunk.importPointCloud(path, format=fmt, crs=crs)
        else:  # 1.8
            chunk.importPoints(path, format=fmt, crs=crs)
    elif kind == "model":
        chunk.importModel(path, format=Metashape.ModelFormatOBJ, crs=crs)
    elif kind in ("dem", "orthomosaic"):
        source = Metashape.DataSource.ElevationData if kind == "dem" else Metashape.DataSource.OrthomosaicData
        if hasattr(chunk, "importRaster"):
            chunk.importRaster(path, crs=crs, raster_type=source)
        elif kind == "dem":
            chunk.importDem(path, crs=crs)
        else:
            chunk.importOrthomosaic(path, crs=crs)
    else:
        raise ValueError("unknown product %s" % kind)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    folder = os.path.abspath(args.folder or os.path.dirname(os.path.abspath(__file__)))
    run = Run(folder)
    code = 0
    try:
        with open(os.path.join(folder, SETUP), encoding="utf-8") as fh:
            setup = json.load(fh)
        import Metashape

        build(Metashape, folder, setup, args, run)
    except Exception as exc:
        run.data["error"] = "%s: %s" % (type(exc).__name__, exc)
        run.data["state"] = "failed"
        run.log("error: " + run.data["error"])
        run.log(traceback.format_exc())
        if run.created:  # no half project: the next run takes the name again
            for e in remove_project(run.created):
                run.warn("the project begun could not be removed completely: " + e)
            run.data["psx"] = None
        code = 2
    try:
        run.write()
    except Exception:
        traceback.print_exc()
        code = code or 3
    return code


if __name__ == "__main__":
    _code = main()
    if _code and "--exit-code" in sys.argv[1:]:  # launched with -r by a program: tell it through the exit code
        sys.stdout.flush()
        os._exit(_code)  # Metashape's interpreter does not pass a SystemExit code on
