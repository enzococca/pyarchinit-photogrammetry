# A clean splat, then a mesh for presentation

A find, a fragment or a small structure photographed all around: the photos masked with SAM 2.1 so that
only the object counts, a Gaussian splat trained by the *Spirula* plugin on the masked photos, the splat
placed in the coordinates of the survey, a mesh drawn from it, lightened by the *Mesh (MeshLab)* plugin
and opened in Blender by the *Blender and EMtools* plugin for renders and presentation.

## What you get

* masks on the photos, so that the background, the turntable or the people walking by are left out;
* a splat (`splat.ply`) that looks like the photos from any point of view near them, in the coordinates of
  the survey;
* a mesh from the splat (PLY, OBJ, glTF, GLB or STL), decimated to a weight a viewer or a web page can carry;
* a Blender scene with the mesh, and, if you want, the aligned cameras with their photos behind them.

## What you need

* The plugins **Spirula**, **Mesh (MeshLab)** and **Blender and EMtools**
  ([Installing a plugin](../plugins/guides.md#install)).
* SAM 2.1 for the masks: *Tools > Drawing > Segment Anything (SAM) > Install / update SAM 2.1...* (it is installed in
  its own environment).
* For Spirula: Spirula Studio (the plugin offers to install it) and a graphics card with Vulkan - Apple chips,
  NVIDIA, AMD, Intel; Intel Macs and ARM computers with Windows or Linux have no build of Spirula Studio
  ([What you need first](../plugins/spirula.md#before)).
* For Mesh (MeshLab): pymeshlab, which the plugin installs (about 300 MB); there is none for Windows on ARM.
* Blender 4.2 or later.

## Steps

### 1. Photos and masks

*Workflow > Photos and chunks > Add photos...* with the photos taken all around the object. Then *Tools > Photos and
masks > Masks of the photos > Masks with SAM 2.1*: only the object at the centre of each photo stays, the rest is
masked in red
([Masks](../gui/photos-markers.md#masks), [Tools > Photos and masks > Masks of the
photos](../gui/menus.md#tools-photos-and-masks-masks-of-the-photos)).
Look through the photos: *Draw the mask on the photo* adds a masked area, *Remove the mask* gives one back.
Other ways to make them are in the same menu: *Masks from the background...*, *Masks from a colour
(backdrop)...*, *Masks from the model*, or *Import masks (images)...* made with another program.

On a site rather than an object, mask by hand the people, vehicles and tarpaulins that move between the
photos: they leave ghosts in a splat ([The photos](../plugins/spirula.md#photos)).

### 2. Align and densify

*Workflow > Align photos...*, then *Build dense cloud...*: the splats start from its points
([Processing](../gui/processing.md)). The masked parts are not used to align or in the depth maps. Scale bars
or markers give the metres when the object has no coordinates
([Scale bars](../gui/photos-markers.md#scale-bars)).

### 3. Train the splat with the masks

*Plugins > Spirula > Train Gaussian splatting...* ([Train](../plugins/spirula.md#train)):

* *Preset*: *centered-object* for an object photographed all around whose background is not wanted;
  *3dgs* for a scene; *in-the-wild* when the light changes between the photos;
* *Use the photo masks* ticked (the default): the masked parts are left out of the training
  ([Starting points and masks](../plugins/spirula.md#seed));
* *Seed points*: *dense cloud of the chunk*;
* *Quality (iterations)*: *low* for a first look, then *medium* or *high*.

The splat becomes the product *splat* of the chunk.

### 4. Look at it and export it

*Plugins > Spirula > Open the splat in Spirula Studio*. *File > Export > From the plugins > Splat (PLY 3D Gaussian
Splatting)...* writes it in the coordinates of the survey, for other splat viewers
([Look at the splat](../plugins/spirula.md#view)).

### 5. A mesh from the splat

For a mesh, train once more with the preset *meshing*, then *Plugins > Spirula > Mesh from the splat...*:
the formats, the *Colour* (*per vertex*, *texture (OBJ, glTF, GLB)* or *none*)
([Mesh from the splat](../plugins/spirula.md#mesh)). The PLY is kept among the versions of the model as
*Mesh dallo splat (Spirula, ...)*: in the *Workspace*, under the 3D model, right click, *Make active (the
other tools use it)*. From now on the other tools work on it.

### 6. Lighten it with MeshLab

*Plugins > Mesh (MeshLab) > Mesh (MeshLab) pane* ([The pane](../plugins/mesh-tools.md#program)):

1. *Measure*: closed or open, separate parts, defects ([Measure](../plugins/mesh-tools.md#measure));
2. *Repair the topology...* when the measure shows defects ([Repair the topology](../plugins/mesh-tools.md#repair));
3. *Decimate...* to a number of faces: the borders stay where they are, and a texture is kept
   ([Decimate](../plugins/mesh-tools.md#decimate)).

Every result is a new version of the model; the one before stays among the versions
([Versions](../plugins/mesh-tools.md#versions)). Keep the decimated one active.

### 7. Into Blender

*Plugins > Blender and EMtools > Blender and EMtools pane*. Tick *Cameras and photos* if you want the aligned
cameras with their undistorted photos, then *Open in Blender (kept up to date)*
([Open in Blender](../plugins/blender-em.md#blender)). Without an em.json the plugin asks once for the folder
of the project ([The EM project](../plugins/blender-em.md#project)). The survey written is the active model of
the chunk, with its texture when it has one: in Blender it is in the collection **PPG Rilievo**, the cameras in
**PPG Camere** ([Cameras and photos](../plugins/blender-em.md#cameras)). With *Live update* on, a new version
made active in the program reaches Blender by itself ([Live update](../plugins/blender-em.md#live)).

## At the end

* the masks of the photos, in the project;
* `splat.ply` in the folder of the run, and its export in the coordinates of the survey;
* the mesh from the splat and its decimated version, among the versions of the model;
* the EM project folder (`RB/<chunk>/<chunk>.glb`, the photos undistorted, `ppg_scene.json`) and a Blender
  scene on it.

## Pitfalls and time

* **A splat is not a survey**: measures, sections and volumes come from the dense cloud and the model of
  the program, not from the splat ([Limits](../plugins/spirula.md#limits)).
* **Time**: on an Apple M4 Pro, 57 drone photos of 9 megapixels, halved, at quality *low* took 13 minutes;
  *high* and *ultra* take hours ([Reading the results](../plugins/spirula.md#reading)).
* **SAM 2.1 keeps the object at the centre** of each photo: check the photos where the object is near the
  edge, and correct them by hand.
* **Remeshing or closing holes** makes faces without texture coordinates: the result keeps the colours of its
  vertices. Decimation, smoothing and the repair keep the texture ([The model](../plugins/mesh-tools.md#model)).
* **The mesh from the splat** breaks into large flat triangles where few photos see the surface.
