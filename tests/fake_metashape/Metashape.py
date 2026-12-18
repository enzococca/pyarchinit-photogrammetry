"""A stand-in for Agisoft's ``Metashape`` module: the names import_to_metashape.py uses, recording every call.

Put this folder on ``sys.path`` (tests/test_metashape_script.py) and the script runs as in Metashape Professional;
``CALLS`` lists ``(name, args, kwargs)`` and the document saved last is ``app.saved``. ``VERSION`` and leaving out
methods (``del Chunk.importPointCloud``) imitate other versions of Metashape."""
import os

CALLS = []
VERSION = "2.1.3"


def _call(name, *args, **kwargs):
    CALLS.append((name, args, kwargs))


class _App:
    @property
    def version(self):
        return VERSION

    saved = None


app = _App()


class Vector(list):
    def __init__(self, values):
        super().__init__(float(v) for v in values)


class CoordinateSystem:
    def __init__(self, text=None):
        self.text = text

    def init(self, wkt):
        self.text = wkt


class _Enum:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


for _n in ("CamerasFormatBundler", "CalibrationFormatXML", "PointCloudFormatLAZ", "PointCloudFormatLAS",
           "ModelFormatOBJ", "EulerAnglesOPK", "EulerAnglesYPR"):
    globals()[_n] = _Enum(_n)


class DataSource:
    ElevationData = _Enum("ElevationData")
    OrthomosaicData = _Enum("OrthomosaicData")


class Calibration:
    def __init__(self):
        self.path = None

    def load(self, path, format=None):
        _call("Calibration.load", path, format=format)
        self.path = path


class _Reference:
    def __init__(self):
        self.location = None
        self.location_accuracy = None
        self.accuracy = None
        self.rotation = None
        self.enabled = False


class Sensor:
    class Type:
        Frame = _Enum("Frame")
        Fisheye = _Enum("Fisheye")

    def __init__(self, key):
        self.key = key
        self.label = ""
        self.type = Sensor.Type.Frame
        self.width = self.height = 0
        self.user_calib = None
        self.calibration = None
        self.fixed_calibration = False


class Camera:
    def __init__(self, path, sensor):
        self.photo_path = path
        self.label = os.path.splitext(os.path.basename(path))[0]
        self.sensor = sensor
        self.transform = None
        self.reference = _Reference()


class Marker:
    class Projection:
        def __init__(self, coord, pinned=False):
            self.coord = coord
            self.pinned = pinned

    def __init__(self):
        self.label = ""
        self.reference = _Reference()
        self.projections = {}


class Chunk:
    def __init__(self):
        self.label = ""
        self.cameras, self.sensors, self.markers = [], [], []
        self.crs = None
        self.euler_angles = EulerAnglesYPR  # noqa: F821 (made above)
        self.tie_points = None

    def addPhotos(self, filenames, **kwargs):
        _call("addPhotos", list(filenames), **kwargs)
        if not self.sensors:
            self.sensors.append(Sensor(0))
        self.cameras += [Camera(p, self.sensors[0]) for p in filenames]

    def importCameras(self, path, format=None, image_list=None, load_image_list=False):
        _call("importCameras", path, format=format, image_list=image_list, load_image_list=load_image_list)
        if os.environ.get("FAKE_METASHAPE_CRASH_IMPORT"):  # Metashape ends by itself, its result left "running"
            os._exit(3)
        if os.environ.get("FAKE_METASHAPE_FAIL_IMPORT"):
            raise RuntimeError("Can't import cameras")
        if os.environ.get("FAKE_METASHAPE_PAUSE_IMPORT"):  # a long step, to stop Metashape in the middle
            import time

            time.sleep(float(os.environ["FAKE_METASHAPE_PAUSE_IMPORT"]))
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        n = int(lines[1].split()[0])
        for i, cam in enumerate(self.cameras[:n]):
            if lines[2 + 5 * i].split() != ["0", "0", "0"]:
                cam.transform = "pose %d" % i

    def addSensor(self):
        s = Sensor(len(self.sensors) + 10)
        self.sensors.append(s)
        return s

    def addMarker(self):
        m = Marker()
        self.markers.append(m)
        return m

    def remove(self, items):
        _call("remove", [getattr(i, "key", i) for i in items])
        for i in items:
            if i in self.sensors:
                self.sensors.remove(i)

    def updateTransform(self):
        _call("updateTransform")

    def optimizeCameras(self, **kwargs):
        _call("optimizeCameras", **kwargs)

    def importPointCloud(self, path, format=None, crs=None):
        _call("importPointCloud", path, format=format, crs=crs)

    def importModel(self, path, format=None, crs=None):
        _call("importModel", path, format=format, crs=crs)

    def importRaster(self, path, crs=None, raster_type=None):
        _call("importRaster", path, crs=crs, raster_type=raster_type)


class Document:
    def __init__(self):
        self.chunks = []
        self.path = None

    @property
    def chunk(self):
        return self.chunks[0] if self.chunks else None

    def addChunk(self):
        c = Chunk()
        self.chunks.append(c)
        return c

    def save(self, path=None):
        self.path = path or self.path
        _call("save", self.path)
        with open(self.path, "w") as fh:
            fh.write("fake project\n")
        os.makedirs(self.path[:-4] + ".files", exist_ok=True)  # as Metashape: the data beside the project
        app.saved = self
