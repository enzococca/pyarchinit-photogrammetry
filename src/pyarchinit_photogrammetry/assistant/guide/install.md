# Installation

**Video** - *Install and first start* (1:00)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/gs-01-install.jpg" src="https://ppg-video.pyarchinit.com/gs-01-install.mp4" width="100%"></video>

## Desktop application

No Python needed: the button downloads the latest build for your system (macOS: the dmg; Windows: the
zip for 64 bit, or for ARM when the browser reports an ARM machine); the arrow lists every build.

<div class="ppg-download" data-ppg-download>
<a class="md-button md-button--primary ppg-download__main" href="https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest" data-ppg-main data-ppg-prefix="Download for ">Download</a><button class="md-button md-button--primary ppg-download__toggle" type="button" aria-haspopup="true" aria-expanded="false" aria-label="Other systems" data-ppg-toggle>&#9662;</button>
<ul class="ppg-download__menu" data-ppg-menu hidden>
<li><a href="https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest/download/PyArchInit-Photogrammetry-macos-arm64.dmg" download data-ppg-system="macos" data-ppg-asset="macos-arm64.dmg" data-ppg-label="macOS (Apple Silicon)">macOS 15 or newer, Apple Silicon (.dmg)</a></li>
<li><a href="https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest/download/PyArchInit-Photogrammetry-windows-x64.zip" download data-ppg-system="windows-x64" data-ppg-asset="windows-x64.zip" data-ppg-label="Windows (64 bit)">Windows 10/11, 64 bit (.zip)</a></li>
<li><a href="https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest/download/PyArchInit-Photogrammetry-windows-arm64.zip" download data-ppg-system="windows-arm64" data-ppg-fallback="windows-x64" data-ppg-asset="windows-arm64.zip" data-ppg-label="Windows on ARM">Windows 11 on ARM, Snapdragon (.zip)</a></li>
<li><a href="https://github.com/enzococca/pyarchinit-photogrammetry/releases">All the versions on GitHub</a></li>
</ul>
</div>

All the builds are on the [releases page](https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest).
If the application is useful to you, [support the project on PayPal](https://paypal.me/enzococca): it is the work of one
person.

| System | File | |
|---|---|---|
| macOS 15 or newer, Apple Silicon | `PyArchInit-Photogrammetry-<version>-macos-arm64.dmg` | open it and drag the app to *Applications* |
| Windows 10/11, 64 bit | `PyArchInit-Photogrammetry-<version>-windows-x64.zip` | unzip, run `PyArchInit Photogrammetry.exe` |
| Windows 11 on ARM (Snapdragon, ARM64 virtual machines) | `PyArchInit-Photogrammetry-<version>-windows-arm64.zip` | native build (from 1.1.0; VTK 3D view and E57 scans from 1.3.5, the software renderer where Windows has no OpenGL 3.2); the x64 zip also runs, under emulation |

The macOS dmg is signed with a Developer ID and notarized by Apple (from 1.1.0): it opens without
warnings. The Windows zips are not signed: SmartScreen may ask the first time (*More info > Run anyway*).
The application looks for new versions at start (at most once a day); on macOS it installs them and
restarts, on Windows it downloads the zip to replace the program folder with.

There is no application for Intel Macs nor for Linux: install with pip (below). What works differently
on each system is in [Limits by system](limits.md).

The window opens on a start page with *Nuovo progetto*, *Apri progetto* and *Progetto demo*
(the [tutorials](tutorials/index.md) start there). The interface is in Italian or English
(*Vista > Lingua / Language*). If PyArchInit 5 is installed (`~/pyarchinit_5`), the application
connects to its database at start.

## With pip

Python 3.10-3.12, in a virtual environment of its own (not Anaconda's `base`). With
[uv](https://docs.astral.sh/uv/):

```bash
uv venv --seed --python 3.12 ~/venvs/ppg && source ~/venvs/ppg/bin/activate
uv pip install "pyarchinit-photogrammetry[all]"
```

or with the standard tools:

```bash
python3 -m venv ~/venvs/ppg && source ~/venvs/ppg/bin/activate   # Windows: ~\venvs\ppg\Scripts\activate
pip install -U pip && pip install "pyarchinit-photogrammetry[all]"
```

`[all]` brings the mesh (Open3D), IFC, PostgreSQL, the desktop interface, E57 scans, camera raw
files (rawpy), Munsell colours and pypdf (since 2.4.0: the PDFs attached to a published web site rewritten without
their metadata; alone it is `[pdf]`); `[sam]` adds Segment Anything 2.1 (PyTorch). The native core in Rust (depth maps and
orthophotos several times faster) is `[fast]` (`pip install "pyarchinit-photogrammetry[fast]"`: wheels for macOS,
Windows x64 and Linux x86-64 and aarch64; elsewhere it is built from the source, below); the desktop applications
include it. The PPK of the GNSS positions needs the core 0.5 or later, which holds RTKLIB, and the
RINEX files compressed with Hatanaka (`.crx`, `.##d`, as the archives of the permanent stations give them)
the core 0.6 or later (`pip install "pyarchinit-photogrammetry-core>=0.6"`), or the `CRX2RNX` program of
RNXCMP in the `PATH`; without them the program says so, and `ppg doctor` says where the PPK runs.

```bash
ppg doctor                       # checks the environment and says what to fix
ppg demo ~/ppg_demo --process    # the demo projects, processed
ppg-gui ~/ppg_demo/scavo.ppg     # the window on the demo trench
```

### Linux

On a server without a display Open3D needs the EGL/GL libraries
(`sudo apt-get install libegl1 libgl1 libgomp1`); writing into a PyArchInit SQLite database needs
SpatiaLite (`sudo apt-get install libsqlite3-mod-spatialite`).

On ARM (aarch64) pycolmap and Open3D publish no wheels: install those attached to the
[release](https://github.com/enzococca/pyarchinit-photogrammetry/releases/latest) for your Python first,
then the package:

```bash
pip install pycolmap-*-cp312-*aarch64.whl open3d-*-cp312-*aarch64.whl
sudo apt-get install libxerces-c-dev       # for the E57 support of [all]
pip install "pyarchinit-photogrammetry[all]"
```

### macOS and Windows

SpatiaLite is found in QGIS, Homebrew (`brew install libspatialite`) or MacPorts; otherwise set
`SPATIALITE_LIBRARY_PATH` to `mod_spatialite`. A global `ppg`/`ppg-gui` without activating anything:
`uv tool install "pyarchinit-photogrammetry[all]"`.

## From the source

```bash
git clone https://github.com/enzococca/pyarchinit-photogrammetry
cd pyarchinit-photogrammetry
uv venv --seed --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[all,dev]"
uv pip install ./native        # optional: the native core (needs a Rust toolchain)
pytest -q
```

## GNSS data

The GNSS work downloads only what a run needs, from public archives that ask for no account, and keeps it in
the GNSS folder of the program: `~/Library/Application Support/pyarchinit-photogrammetry/gnss` on macOS,
`%LOCALAPPDATA%\pyarchinit-photogrammetry\gnss` on Windows, `~/.local/share/pyarchinit-photogrammetry/gnss`
on Linux (`PPG_GNSS_DIR` names another one). There are the lists and the files of the permanent stations, the
precise products of a PPP, the antenna calibrations igs20.atx (62 MB) and the grids of the geoid
([PPK](gui/photos-markers.md#ppk-corrections-from-a-base)).

* **The geoid EGM2008** (`us_nga_egm08_25.tif`, 81 MB, public domain), which heights above the sea level need,
  is downloaded only when asked: *Download the EGM2008 geoid (81 MB)...* in the step *System and heights* of
  the GNSS pane, or `ppg gnss geoid --download`. Without it a conversion into heights above the geoid is
  refused: heights above the ellipsoid are never passed off as heights above the sea level.
* **A grid of your own**, such as ITALGEO2005 of the IGM (`geo_igm_mar06.grd`), goes into the `proj` folder
  of the GNSS folder, which `ppg gnss geoid` prints: PROJ looks for grids there too.
* PROJ never goes to the network by itself, even when the shell sets `PROJ_NETWORK=ON`: a grid is used only
  when it is on the disk.

More in [Heights above the geoid and the system of the survey](gui/photos-markers.md#heights-above-the-geoid-and-the-system-of-the-survey).

## When something does not work

* [Limits by system](limits.md) lists what is missing or different on each system.
* `ppg doctor` (in the window: *Help > Environment diagnosis...*) lists versions and known problems.
* The log of the window: *Help > Open the log folder*.
* `ppg-gui` does nothing: an older copy installed in another Python comes first on `PATH`
  (`which ppg-gui` must point inside the environment).
* More in [Packaging](packaging.md) and in the
  [README](https://github.com/enzococca/pyarchinit-photogrammetry#troubleshooting).
