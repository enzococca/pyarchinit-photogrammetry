// The 3D view of a survey: the models and the point clouds of the chunks as 3D Tiles, without a globe, Z up, in the
// frame of the site. A cloud is a tileset of points refined by adding its finer tiles as the camera comes near.
// A click gives the coordinates of the point of the model under the pointer; distances (polyline: 3D length,
// plan length, height difference) and areas (polygon: 3D area, plan area, perimeter) are measured on the
// model. Points are picked by ray casting on the tiles shown (the finest loaded at that moment).
//
// Coordinates: the tiles of a site in the local frame are in the metres of the plan; those of a site in its
// reference system are around the centre of each model (layer.origin), placed on the globe by the transform of
// their root, which is undone here. The scene is drawn around the centre of all the models (`centre`), so that
// single precision on the graphics card keeps the millimetres; every coordinate shown adds it back.
//
// Every tile of a textured model has its own texture in its file, loaded and freed with it. What the tiles may take
// of the memory of the graphics card is bounded (TILE_BYTES, less what the looks shown take): when what a view asks for
// does not fit, the whole view is refined less, until it does (adapt).
//
// The unit volumes of a chunk (layer "volumes") are one glTF file (proxies.glb: a mesh and a node a volume, the
// node named by the key of the volume, Y up as the tiles) and what the page shows of each (proxies.json). They are
// drawn translucent, each in its colour (a reconstructive hypothesis, ``virtual``, in the opacity it gives); a click on
// a volume gives that unit, even behind the surface of the model (the volumes usually lie under it).
//
// The looks of the reconstructive hypotheses of a chunk (layer "looks"): one glTF file a hypothesis (Y up, its root
// moved into the frame of the volumes, named by the key of its volume), read when it is first shown and drawn as it
// was baked (no light). What is shown follows the mode (``setMode``): "remains" the models, the clouds and the
// measured volumes; "reconstruction" the looks, and the translucent volume of a hypothesis without one; "both" all;
// ``setVolumesOnly``: every hypothesis as its translucent volume instead of its look; ``setPhase``: the volumes and
// looks of one group (phase) of the volumes, with those in no group.

import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {TilesRenderer} from './vendor/3d-tiles-renderer/index.three.js';
import {idsOf, propertiesOf} from './parts.js';

const MARK = 0x0b6bcb;
const POINT_SIZE = 2; // pixels of a point of a cloud
const PICK_PIXELS = 6; // how near to the pointer a point of a cloud is picked
const VOLUME_OPACITY = 0.45;
const SELECTED_OPACITY = 0.8;
// on the survey a volume is drawn a little nearer than it is, an even tint and not stripes of both: by this part of its
// thickness (a thin layer under the ground stays under it), at most so many metres
const NEARER_SHARE = 0.25;
const NEARER_MOST = 0.12;
// where a look is seen, or lies so little behind what is seen, the look wins: a volume is drawn there behind where it
// is, by this part of its thickness, at most so many metres
const LOOK_REACH = 0.15;
const BEHIND_SHARE = 0.5;
const BEHIND_MOST = 0.5;
const LOOK_MARK = 1; // in the stencil
// bytes of the tiles on the graphics card: a tablet or a phone closes a page that takes much more
const TOUCH = typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches;
const TILE_BYTES = (TOUCH ? 300 : 600) * 1e6;
const LEAST_TILE_BYTES = 120e6; // whatever the looks take
const DOWNLOADS = 12; // tiles on their way at a time
const FINEST_ERROR = 16; // pixels: the error the tiles of a model are refined at, when they fit
const COARSEST_ERROR = 512;
const ADAPT_EVERY = 120; // milliseconds

// the opacity of a volume not marked: its own (a reconstructive hypothesis has one), else that of every volume
function restingOpacity(volume) {
  return typeof volume.opacity === 'number' ? volume.opacity : VOLUME_OPACITY;
}

// The area vector of a closed polygon (Newell): its length is the area on the mean plane, its z the plan area.
export function areaVector(points) {
  const n = new THREE.Vector3();
  for (let i = 0; i < points.length; i++) {
    const a = points[i];
    const b = points[(i + 1) % points.length];
    n.x += (a.y - b.y) * (a.z + b.z);
    n.y += (a.z - b.z) * (a.x + b.x);
    n.z += (a.x - b.x) * (a.y + b.y);
  }
  return n.multiplyScalar(0.5);
}

// What a polyline or a polygon of points ({x, y, z}) measures, in metres.
export function measures(points, closed) {
  let length = 0;
  let plan = 0;
  const count = closed ? points.length : points.length - 1;
  for (let i = 0; i < count; i++) {
    const a = points[i];
    const b = points[(i + 1) % points.length];
    length += Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
    plan += Math.hypot(b.x - a.x, b.y - a.y);
  }
  const out = {points: points.length, length, plan};
  if (points.length) out.rise = points[points.length - 1].z - points[0].z;
  if (closed) {
    const n = areaVector(points);
    out.area = n.length();
    out.planArea = Math.abs(n.z);
  }
  return out;
}

function boxOf(models) {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const m of models) {
    if (!Array.isArray(m.def.box)) continue; // the looks: within the box of their volumes
    for (let i = 0; i < 3; i++) {
      lo[i] = Math.min(lo[i], m.def.box[i]);
      hi[i] = Math.max(hi[i], m.def.box[i + 3]);
    }
  }
  return {lo, hi};
}

// ``opacity`` given to the materials of ``object`` (a mesh or the points of a tile): below 1 translucent and without
// writing depth, so that what lies behind it (the unit volumes, its own far side) shows through
function fade(object, opacity) {
  const materials = Array.isArray(object.material) ? object.material : object.material ? [object.material] : [];
  const see = opacity < 1;
  for (const material of materials) {
    material.opacity = opacity;
    material.depthWrite = !see;
    if (material.transparent !== see) {
      material.transparent = see;
      material.needsUpdate = true;
    }
  }
}

// The mean thickness of a closed mesh: twice its volume over its surface (that of a slab or a wall).
function thickness(geometry) {
  const at = geometry.attributes.position;
  const index = geometry.index;
  const [a, b, c] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  const first = new THREE.Vector3().fromBufferAttribute(at, 0);
  let area = 0;
  let volume = 0;
  const count = index ? index.count : at.count;
  for (let i = 0; i + 2 < count; i += 3) {
    [a, b, c].forEach((p, k) => p.fromBufferAttribute(at, index ? index.getX(i + k) : i + k).sub(first));
    volume += a.dot(b.clone().cross(c)) / 6;
    area += b.sub(a).cross(c.sub(a)).length() / 2;
  }
  return area > 0 ? (2 * Math.abs(volume)) / area : 0;
}

// The material writes its depth as if it were ``metres`` farther from the camera (nearer, below 0), its place on the
// screen the same.
function behind(material, metres) {
  material.onBeforeCompile = (shader) => { // a uniform: the materials share one program
    shader.uniforms.ppgBehind = {value: metres};
    shader.vertexShader = `uniform float ppgBehind;\n${shader.vertexShader.replace('#include <project_vertex>',
      `#include <project_vertex>
      vec4 fartherPosition = projectionMatrix * vec4(mvPosition.xy, mvPosition.z - ppgBehind, 1.0);
      gl_Position.z = fartherPosition.z / fartherPosition.w * gl_Position.w;`)}`;
  };
  return material;
}

const stencil = (stencilFunc, stencilZPass = THREE.KeepStencilOp) => ({stencilWrite: true, stencilRef: LOOK_MARK,
  stencilFunc, stencilZPass});
// the pixels where a look is, marked once everything solid is drawn (transparent: after it) and before the volumes
const lookMaterial = behind(new THREE.MeshBasicMaterial({colorWrite: false, depthWrite: false, transparent: true,
  side: THREE.DoubleSide, ...stencil(THREE.AlwaysStencilFunc, THREE.ReplaceStencilOp)}), -LOOK_REACH);

// ``mesh`` drawn a second time with ``material``; a click, an outline and a measure know the first alone.
function again(mesh, material, renderOrder) {
  const twin = new THREE.Mesh(mesh.geometry, material);
  twin.raycast = () => {};
  twin.userData.twin = true;
  twin.renderOrder = renderOrder;
  mesh.add(twin);
  return twin;
}

// glTF files with their textures read by an <img> (the page allows images from blob: addresses), not fetched as an
// ImageBitmap (fetch is a connection, which the page allows only to its own server and its data store)
function gltfLoader(manager) {
  const loader = new GLTFLoader(manager);
  loader.register((parser) => {
    const options = parser.options;
    const images = new THREE.TextureLoader(options.manager); // set as the parser sets its own
    images.setPriority(options.priority);
    images.setCache(options.cache);
    images.setCrossOrigin(options.crossOrigin);
    images.setWithCredentials(options.withCredentials);
    images.setRequestHeader(options.requestHeader);
    parser.textureLoader = images;
    return {name: 'ppg_texture_as_image'};
  });
  return loader;
}

// ``visit`` called once for each texture of ``object``
function eachTexture(object, visit) {
  const seen = new Set();
  object.traverse((child) => {
    const map = child.material && child.material.map;
    if (!map || seen.has(map)) return;
    seen.add(map);
    visit(map);
  });
}

// The bytes on the graphics card of the textures of ``object``, mipmaps included
function textureBytes(object) {
  let total = 0;
  eachTexture(object, (map) => {
    if (map.image) total += map.image.width * map.image.height * 4 * (map.generateMipmaps ? 4 / 3 : 1);
  });
  return total;
}

// The volumes of a "volumes" layer: {id: {id, mesh, data}} with the mesh of each node of the glTF ``gltf`` named by a
// volume of ``data`` (proxies.json) or by a piece of one (parts.js), each with its own translucent material. Without a stencil (``stencilled``) the
// looks are not marked: a volume is drawn once, on a look as on the survey.
function volumesOf(gltf, data, stencilled) {
  const byKey = new Map((data.volumes || []).flatMap((v) => idsOf(v).map((id) => [id, v])));
  const nodes = (gltf.parser.json.nodes || []);
  const found = new Map();
  const volumes = [];
  gltf.scene.traverse((object) => {
    if (!object.isMesh) return;
    // the name of the node as written (the loader makes the names of the objects safe for animations)
    const link = gltf.parser.associations.get(object);
    const name = link && link.nodes !== undefined && nodes[link.nodes] ? nodes[link.nodes].name : object.name;
    const volume = byKey.get(name);
    if (!volume) {
      object.visible = false;
      return;
    }
    const tint = {color: new THREE.Color(volume.colour || '#888888'), transparent: true,
      opacity: restingOpacity(volume), depthWrite: false, side: THREE.DoubleSide};
    const thick = thickness(object.geometry);
    object.material = behind(new THREE.MeshBasicMaterial({...tint, ...stencil(THREE.NotEqualStencilFunc)}),
      -Math.min(NEARER_MOST, NEARER_SHARE * thick));
    object.renderOrder = 1;
    volumes.push([object, volume, name, behind(new THREE.MeshBasicMaterial({...tint,
      ...stencil(THREE.EqualStencilFunc)}), Math.min(BEHIND_MOST, BEHIND_SHARE * thick))]);
  });
  for (const [object, volume, name, onLook] of volumes) { // once the scene is walked: it gets a mesh more each
    const twin = stencilled ? again(object, onLook, 1) : null;
    found.set(name, {id: name, mesh: object, twin, data: volume, outline: null, shown: true});
  }
  return found;
}

// The materials of a look drawn as baked: its colours and texture without light (the scene has none), both sides.
function unlit(object) {
  object.traverse((child) => {
    if (!child.isMesh) return;
    const old = child.material;
    // its texture, its colour (the factor of the texture, as glTF gives it) and the colours of its vertices
    child.material = new THREE.MeshBasicMaterial({map: old && old.map ? old.map : null,
      color: old && old.color ? old.color : 0xffffff, vertexColors: Boolean(old && old.vertexColors),
      side: THREE.DoubleSide, transparent: Boolean(old && old.transparent), opacity: old ? old.opacity : 1});
    if (old) old.dispose();
  });
}

// models: [{chunk, def, looks?}] with def a "tiles", "points", "volumes" or "looks" layer of site.json (``looks``:
// for a "looks" layer, [{key, url, group, record}] with ``url`` the address of its GLB). Returns the view, or throws
// when the browser has no WebGL.
export async function createView(container, models) {
  const renderer = new THREE.WebGLRenderer({antialias: true, stencil: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0xdfe3e6);
  // after a lost graphics context the renderer starts again with a black background
  renderer.domElement.addEventListener('webglcontextrestored', () => renderer.setClearColor(0xdfe3e6));
  const stencilled = renderer.getContext().getContextAttributes().stencil; // a browser may not give one
  container.append(renderer.domElement);

  const {lo, hi} = boxOf(models);
  const centre = new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
  const span = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], 0.1);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, span / 2000, span * 200);
  camera.up.set(0, 0, 1);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = false;
  controls.zoomToCursor = true;
  controls.screenSpacePanning = true;
  controls.minDistance = span / 1000;
  controls.maxDistance = span * 20;

  const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  // the pixels a model is refined for are those of the screen (a tablet has two or more for one of the page); a cloud,
  // whose points have a size in pixels of the page, for those of the page
  const size = new THREE.Vector2();
  function resolution(type, tiles) {
    if (type === 'points') renderer.getSize(size);
    else renderer.getDrawingBufferSize(size);
    tiles.setResolution(camera, size.x, size.y);
  }

  // the error a model is refined at, raised while its tiles do not fit in the memory, lowered again when they take
  // less. The tiles of a level are shown only all together: with some refused for want of room, the
  // renderer would stay at a much coarser one, its memory full of tiles it cannot show
  function adapt(m, now) {
    if (m.points || (m.adapted && now - m.adapted < ADAPT_EVERY)) return;
    m.adapted = now;
    const {lruCache: cache, stats} = m.tiles;
    let used = 0;
    for (const tile of cache.usedSet) used += cache.getMemoryUsage(tile);
    const before = m.tiles.errorTarget;
    // the controls change the last digits of a camera that stands still: another view is one moved by more than a
    // millionth (of the scene, for its place), since the last one taken as such
    const elements = camera.matrixWorld.elements;
    if (!m.seen || m.seen.some((x, k) => Math.abs(x - elements[k]) > (k > 11 ? span : 1) * 1e-6)) {
      m.least = FINEST_ERROR; // what did not fit may fit now
      m.seen = [...elements];
    }
    if (stats.refused > 0 || used >= cache.maxBytesSize) {
      m.tiles.errorTarget = Math.min(COARSEST_ERROR, before * 1.12);
      m.least = m.tiles.errorTarget; // not below it again for this view: no tiles loaded and dropped for ever
    } else if (stats.downloading + stats.parsing + stats.queued === 0 && used < 0.85 * cache.maxBytesSize) {
      m.tiles.errorTarget = Math.max(m.least, before / 1.12);
    }
    m.settled = m.tiles.errorTarget === before;
  }

  const loaded = [];
  const caches = new Set();
  for (const model of models) {
    if (model.def.type === 'looks') {
      const holder = new THREE.Group();
      const origin = model.def.origin || [0, 0, 0];
      holder.position.set(origin[0] - centre.x, origin[1] - centre.y, origin[2] - centre.z);
      scene.add(holder);
      const looks = new Map((model.looks || []).map((look) => [look.key, {data: look, object: null, loading: false,
        failed: false}]));
      loaded.push({...model, holder, looks, wanted: true});
      continue;
    }
    if (model.def.type === 'volumes') {
      const holder = new THREE.Group();
      const origin = model.def.origin || [0, 0, 0];
      holder.position.set(origin[0] - centre.x, origin[1] - centre.y, origin[2] - centre.z);
      holder.visible = model.def.visible !== false;
      scene.add(holder);
      // a volumes file that cannot be read leaves the volumes out, never the models and clouds of the view
      let data = null;
      let volumes = new Map();
      let failed = false;
      try {
        const answer = await fetch(model.def.data);
        if (!answer.ok) throw new Error(`${model.def.data}: HTTP ${answer.status}`);
        data = await answer.json();
        const gltf = await new GLTFLoader().loadAsync(model.def.url);
        gltf.scene.rotation.x = Math.PI / 2; // Y up of glTF to the Z up of the site
        holder.add(gltf.scene);
        volumes = volumesOf(gltf, data, stencilled);
      } catch (error) {
        console.warn(`${model.def.url}: ${error && error.message}`);
        data = null;
        failed = true;
      }
      loaded.push({...model, holder, data, volumes, failed, hidden: model.hidden || new Set(),
        shown: model.def.visible !== false, wanted: model.def.visible !== false});
      continue;
    }
    const answer = await fetch(model.def.url);
    if (!answer.ok) throw new Error(`${model.def.url}: HTTP ${answer.status}`);
    const tileset = await answer.json();
    const holder = new THREE.Group(); // the model in the scene: its coordinates less the centre of the view
    const origin = model.def.origin || [0, 0, 0];
    holder.position.set(origin[0] - centre.x, origin[1] - centre.y, origin[2] - centre.z);
    const tiles = new TilesRenderer(model.def.url);
    // the points of a node of a cloud leave gaps of their spacing between them, seen at once at two pixels a point:
    // its finer nodes are loaded sooner than the finer tiles of a model
    if (model.def.type === 'points') tiles.errorTarget = 4;
    if (tileset.root && Array.isArray(tileset.root.transform)) { // a tileset on the globe: back to its own frame
      const placed = new THREE.Matrix4().fromArray(tileset.root.transform);
      tiles.group.matrixAutoUpdate = false;
      tiles.group.matrix.copy(placed.invert());
    }
    holder.add(tiles.group);
    holder.visible = model.def.visible !== false;
    scene.add(holder);
    tiles.setCamera(camera);
    resolution(model.def.type, tiles);
    tiles.manager.addHandler(/\.(gltf|glb)$/i, gltfLoader(tiles.manager));
    tiles.lruCache.maxBytesSize = TILE_BYTES; // one cache for all the models and clouds of the page
    tiles.lruCache.minBytesSize = TILE_BYTES * 0.75;
    tiles.downloadQueue.maxJobsPerOrigin = DOWNLOADS;
    caches.add(tiles.lruCache);
    // a site of before: the pages of the texture, loaded once, shared by the tiles (which carry the page in their
    // material)
    const base = new URL(model.def.url, window.location.href);
    const pages = ((tileset.extras || {}).textures || []).map((name) => {
      const texture = new THREE.TextureLoader().load(new URL(name, base).href);
      texture.flipY = false;
      texture.colorSpace = THREE.SRGBColorSpace;
      // no mipmaps: the faces of a model have their own small cells in the texture, and the coarser images of a
      // mipmap would blend each cell with its neighbours (light seams along the edges)
      texture.generateMipmaps = false;
      texture.minFilter = THREE.LinearFilter;
      return texture;
    });
    const points = model.def.type === 'points';
    const entry = {...model, tiles, holder, tileset, points, shown: model.def.visible !== false, opacity: 1,
      wanted: model.def.visible !== false};
    tiles.addEventListener('load-model', ({scene: content}) => {
      content.traverse((object) => {
        if (entry.opacity < 1) fade(object, entry.opacity); // a tile loaded after the opacity was chosen
        if (points && object.isPoints && object.material) {
          object.material.size = POINT_SIZE;
          object.material.sizeAttenuation = false;
          return;
        }
        const material = object.material;
        if (material && material.map) material.map.anisotropy = anisotropy; // walls seen aslant
        if (!material || material.userData.page === undefined) return;
        const page = pages[material.userData.page];
        if (page) {
          material.map = page; // after the tile listed its own textures: the page is never disposed with it
          material.needsUpdate = true;
        }
      });
    });
    // a tile the renderer kept hidden and shows again: in the opacity chosen (at 1, setOpacity put every loaded tile
    // back already, and a tile of a model never made translucent keeps its own materials)
    tiles.addEventListener('tile-visibility-change', ({scene: content, visible}) => {
      if (visible && content && entry.opacity < 1) content.traverse((object) => fade(object, entry.opacity));
    });
    tiles.addEventListener('load-error', ({error, url}) => console.error(`${url}: ${error && error.message}`));
    loaded.push(entry);
  }

  // the marks of a measure: points over the model, the line between them
  const marks = new THREE.Group();
  marks.renderOrder = 10;
  scene.add(marks);
  const pointMaterial = new THREE.PointsMaterial({color: MARK, size: 9, sizeAttenuation: false, depthTest: false,
    transparent: true});
  const lineMaterial = new THREE.LineBasicMaterial({color: MARK, depthTest: false, transparent: true});

  const view = {
    renderer, camera, controls, scene, centre, models: loaded, active: false, mode: null, points: [],
    closed: false, onPick: null, onMeasure: null, onMark: null, onSurvey: null, marked: [],
  };

  // ------------------------------------------------------------------ remains, reconstruction, phases
  const recon = {mode: 'both', phase: null, volumesOnly: false};
  const inPhase = (group) => !recon.phase || !group || group === recon.phase;
  const volumesOf3d = (chunk) => loaded.find((m) => m.volumes && m.chunk === chunk);
  // whether the hypothesis ``key`` of ``chunk`` has a look that can be shown (one that failed: its volume instead)
  const hasLook = (chunk, key) => loaded.some((m) => m.looks && m.chunk === chunk && m.looks.has(key)
    && !m.looks.get(key).failed);
  // whether the survey model itself shows the measured units of ``chunk``, so that their volumes are not painted over
  // it: in a site with the looks of hypotheses (and then the box Volumes, off), the model shown
  view.inSurvey = (chunk) => !recon.volumesOnly && recon.mode !== 'reconstruction' && loaded.some((m) => m.looks)
    && loaded.some((m) => m.tiles && !m.points && m.chunk === chunk && m.wanted && m.opacity !== 0);
  const ofSurvey = (m, v) => v.data.virtual !== true && view.inSurvey(m.chunk);
  function volumeShown(m, v) {
    if (!inPhase(v.data.group)) return false;
    if (ofSurvey(m, v)) return true; // seen in the survey, hidden by hand or not
    if (m.hidden.has(v.id)) return false;
    if (v.data.virtual === true) {
      return recon.mode !== 'remains' && (recon.volumesOnly || !hasLook(m.chunk, v.data.key));
    }
    return recon.mode !== 'reconstruction';
  }
  // ``shown``: there, for a click; its mesh visible: painted too (of what the survey shows, the one marked alone)
  function paintVolumes() {
    for (const m of loaded) {
      if (!m.volumes) continue;
      for (const v of m.volumes.values()) {
        v.shown = volumeShown(m, v);
        v.mesh.visible = v.shown && (!ofSurvey(m, v) || view.marked.includes(v));
      }
    }
  }
  function lookShown(m, look) {
    if (recon.mode === 'remains' || recon.volumesOnly || look.failed || !inPhase(look.data.group)) return false;
    const volumes = volumesOf3d(m.chunk);
    return !(volumes && volumes.hidden.has(look.data.key)); // an element: its volume and its look
  }
  function loadLook(m, look) {
    look.loading = true;
    gltfLoader().loadAsync(look.data.url).then((gltf) => {
      gltf.scene.rotation.x = Math.PI / 2; // Y up of glTF to the Z up of the site
      unlit(gltf.scene);
      const meshes = [];
      gltf.scene.traverse((object) => {
        if (object.isMesh) meshes.push(object);
      });
      for (const mesh of meshes) {
        mesh.userData.look = look.data.key;
        if (stencilled) again(mesh, lookMaterial, 0.5);
      }
      look.object = gltf.scene;
      look.bytes = textureBytes(gltf.scene);
      look.outlines = [];
      m.holder.add(gltf.scene);
      if (marked.has(`${m.chunk.id}|${look.data.key}`)) outlineLook(look, true); // marked before it came
    }).catch((error) => {
      console.warn(`${look.data.url}: ${error && error.message}`);
      look.failed = true; // its translucent volume stands for it
    }).finally(() => {
      look.loading = false;
      refresh();
    });
  }
  // what is shown of every layer: the switches of the page (setVisible, setHidden) and the mode, the phase
  let inSurvey = '';
  function refresh() {
    paintVolumes();
    for (const m of loaded) {
      if (m.tiles) {
        m.holder.visible = m.wanted && recon.mode !== 'reconstruction';
      } else if (m.volumes) {
        m.holder.visible = m.wanted;
      } else if (m.looks) {
        m.holder.visible = m.wanted;
        for (const look of m.looks.values()) {
          const on = m.wanted && lookShown(m, look);
          if (on && !look.object && !look.loading && !look.failed) loadLook(m, look); // read when first shown
          if (!look.object) continue;
          look.object.visible = on;
          // off the graphics card while it is not seen (put there again when it is)
          if (!on) eachTexture(look.object, (map) => map.dispose());
        }
      }
    }
    let looks = 0;
    for (const m of loaded) {
      if (m.looks) for (const look of m.looks.values()) if (look.object && look.object.visible) looks += look.bytes;
    }
    for (const cache of caches) {
      cache.maxBytesSize = Math.max(LEAST_TILE_BYTES, TILE_BYTES - looks);
      cache.minBytesSize = cache.maxBytesSize * 0.75;
    }
    // the models and clouds share one cache: the tiles of a hidden one, no longer updated, would stay in use in it and
    // leave no room for those of the one shown; what did not fit beside them may fit now
    for (const m of loaded) {
      if (!m.tiles) continue;
      m.seen = null;
      if (!m.holder.visible) for (const tile of m.tiles.usedSet) m.tiles.lruCache.markUnused(tile);
    }
    for (const cache of caches) cache.scheduleUnload();
    const now = loaded.filter((m) => m.volumes && view.inSurvey(m.chunk)).map((m) => m.chunk.id).join('|');
    if (now === inSurvey) return;
    inSurvey = now;
    if (view.onSurvey) view.onSurvey(); // which units the survey shows has changed
  }
  view.setMode = (mode) => {
    if (!['remains', 'reconstruction', 'both'].includes(mode)) return;
    recon.mode = mode;
    refresh();
  };
  view.setPhase = (name) => {
    recon.phase = name || null;
    refresh();
  };
  view.setVolumesOnly = (on) => {
    recon.volumesOnly = Boolean(on);
    refresh();
  };
  // the keys of the looks and of the volumes shown now
  view.visibleKeys = () => {
    const out = {looks: [], volumes: []};
    for (const m of loaded) {
      if (!m.holder.visible) continue;
      if (m.volumes) for (const v of m.volumes.values()) if (v.mesh.visible && !out.volumes.includes(v.data.key)) out.volumes.push(v.data.key);
      if (m.looks) {
        for (const look of m.looks.values()) if (look.object && look.object.visible) out.looks.push(look.data.key);
      }
    }
    return out;
  };

  function draw() {
    marks.clear();
    if (!view.points.length) return;
    const local = view.points.map((p) => new THREE.Vector3(p.x - centre.x, p.y - centre.y, p.z - centre.z));
    const dots = new THREE.Points(new THREE.BufferGeometry().setFromPoints(local), pointMaterial);
    dots.renderOrder = 11;
    marks.add(dots);
    if (local.length > 1) {
      const kind = view.closed || (view.mode === 'area' && local.length > 2) ? THREE.LineLoop : THREE.Line;
      const line = new kind(new THREE.BufferGeometry().setFromPoints(local), lineMaterial);
      line.renderOrder = 10;
      marks.add(line);
    }
  }

  // the matrices of the scene and the camera as they are now: a pick or a projection right after the view was made
  // or moved, before a frame of the view ran, would use the old ones
  function fresh() {
    scene.updateMatrixWorld();
    camera.updateMatrixWorld();
  }

  // the point of the model under a pixel of the page (clientX, clientY), in the frame of the site; null if none.
  // ``preferVolumes``: a unit volume hit by the ray is taken whatever lies in front of it (to name a unit: the
  // volumes are usually under the surface of the model); else the nearest hit (to measure).
  function pick(clientX, clientY, {preferVolumes = true} = {}) {
    fresh();
    const rect = renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, camera);
    // a point of a cloud: within a few pixels of the ray at the distance of the centre of the view
    const pixel = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))
      * camera.position.distanceTo(controls.target) / Math.max(1, rect.height);
    ray.params.Points.threshold = PICK_PIXELS * pixel;
    let volume = null;
    for (const m of loaded) {
      if (!m.volumes || !m.holder.visible) continue;
      const meshes = [...m.volumes.values()] // painted, or seen in the survey: a measure is then of the survey
        .filter((v) => (ofSurvey(m, v) ? preferVolumes && v.shown : v.mesh.visible)).map((v) => v.mesh);
      const hits = ray.intersectObjects(meshes, false);
      if (hits.length && (!volume || hits[0].distance < volume.hit.distance)) {
        const item = [...m.volumes.values()].find((v) => v.mesh === hits[0].object);
        volume = {hit: hits[0], model: m, item};
      }
    }
    // a look shown: the hypothesis of its volume (the volume itself hidden)
    for (const m of loaded) {
      if (!m.looks || !m.holder.visible) continue;
      const volumes = volumesOf3d(m.chunk);
      if (!volumes) continue;
      const shownLooks = [...m.looks.values()].filter((look) => look.object && look.object.visible);
      const hits = ray.intersectObjects(shownLooks.map((look) => look.object), true);
      if (!hits.length || (volume && hits[0].distance >= volume.hit.distance)) continue;
      const item = volumes.volumes.get(hits[0].object.userData.look);
      if (item) volume = {hit: hits[0], model: volumes, item};
    }
    let best = null;
    for (const m of loaded) {
      if (!m.tiles || !m.holder.visible || m.opacity === 0) continue; // a model made invisible takes no click
      const hits = ray.intersectObject(m.tiles.group, true);
      if (hits.length && (!best || hits[0].distance < best.hit.distance)) best = {hit: hits[0], model: m};
    }
    if (volume && (preferVolumes || !best || volume.hit.distance < best.hit.distance)) {
      const p = volume.hit.point;
      return {x: p.x + centre.x, y: p.y + centre.y, z: p.z + centre.z, chunk: volume.model.chunk,
        feature: {properties: propertiesOf(volume.item.data), chunk: volume.model.chunk}, volume: volume.item};
    }
    if (!best) return null;
    const p = best.hit.point;
    return {x: p.x + centre.x, y: p.y + centre.y, z: p.z + centre.z, chunk: best.model.chunk};
  }

  // a point of the frame of the site on the page: [clientX, clientY]
  view.project = (x, y, z) => {
    fresh();
    const v = new THREE.Vector3(x - centre.x, y - centre.y, z - centre.z).project(camera);
    const rect = renderer.domElement.getBoundingClientRect();
    return [rect.left + ((v.x + 1) / 2) * rect.width, rect.top + ((1 - v.y) / 2) * rect.height];
  };
  view.pick = pick;

  view.home = () => {
    const radius = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 || 1;
    const distance = radius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 1.05;
    const direction = new THREE.Vector3(0, -1, 1.1).normalize(); // from the south, looking down at 48 degrees
    camera.position.copy(direction.multiplyScalar(distance));
    controls.target.set(0, 0, 0);
    camera.lookAt(controls.target);
    controls.update();
  };

  view.measure = (mode) => {
    view.mode = mode;
    view.points = [];
    view.closed = false;
    draw();
  };
  view.finish = () => { // the measure ends: the drawing and its value stay
    if (view.mode === 'area' && view.points.length > 2) view.closed = true;
    view.mode = null;
    draw();
    return view.result();
  };
  view.clear = () => {
    view.mode = null;
    view.points = [];
    view.closed = false;
    draw();
  };
  view.result = () => {
    if (!view.points.length) return null;
    const area = view.closed || view.mode === 'area';
    return {kind: area ? 'area' : 'distance', ...measures(view.points, area && view.points.length > 2)};
  };
  view.setVisible = (index, visible) => {
    loaded[index].wanted = visible;
    refresh();
  };
  // the opacity (0-1) of the model or cloud ``index``, its tiles loaded and those to come
  view.setOpacity = (index, opacity) => {
    const m = loaded[index];
    if (!m || !m.tiles) return;
    const gone = m.opacity === 0;
    m.opacity = opacity;
    if (gone !== (opacity === 0)) refresh();
    // every tile loaded, those in the scene and those the renderer keeps aside for now
    m.tiles.forEachLoadedModel((content) => content.traverse((object) => fade(object, opacity)));
  };
  // the volumes of the layer ``index`` hidden one by one: the ids (parts.js) of ``hidden``, their looks with them
  view.setHidden = (index, hidden) => {
    const m = loaded[index];
    if (!m || !m.volumes) return;
    m.hidden = new Set(hidden);
    refresh();
  };

  // the volumes marked: more opaque, with their edges drawn; the look of a hypothesis marked: its edges drawn
  const edgeMaterial = new THREE.LineBasicMaterial({color: 0x000000});
  const marked = new Set(); // `${chunk id}|${key}` of the volumes marked
  function outlineLook(look, on) {
    if (!look.object) return;
    for (const line of look.outlines) {
      line.parent.remove(line);
      line.geometry.dispose();
    }
    look.outlines = [];
    if (!on) return;
    look.object.traverse((object) => {
      if (!object.isMesh || object.userData.twin) return;
      const line = new THREE.LineSegments(new THREE.EdgesGeometry(object.geometry, 30), edgeMaterial);
      line.renderOrder = 2;
      object.add(line);
      look.outlines.push(line);
    });
  }
  function mark(items) {
    marked.clear();
    for (const m of loaded) {
      if (!m.volumes) continue;
      for (const v of m.volumes.values()) if (items.includes(v)) marked.add(`${m.chunk.id}|${v.data.key}`);
    }
    for (const m of loaded) {
      if (!m.looks) continue;
      for (const look of m.looks.values()) {
        const on = marked.has(`${m.chunk.id}|${look.data.key}`);
        if (on !== Boolean(look.outlines && look.outlines.length)) outlineLook(look, on);
      }
    }
    for (const m of loaded) {
      if (!m.volumes) continue;
      for (const v of m.volumes.values()) {
        const on = items.includes(v);
        const opacity = on ? SELECTED_OPACITY : restingOpacity(v.data);
        v.mesh.material.opacity = opacity;
        if (v.twin) v.twin.material.opacity = opacity;
        if (on && !v.outline) {
          v.outline = new THREE.LineSegments(new THREE.EdgesGeometry(v.mesh.geometry, 30), edgeMaterial);
          v.outline.renderOrder = 2;
          v.mesh.add(v.outline);
        } else if (!on && v.outline) {
          v.mesh.remove(v.outline);
          v.outline.geometry.dispose();
          v.outline = null;
        }
      }
    }
    view.marked = items;
    paintVolumes();
    if (view.onMark) view.onMark();
  }
  // the volumes ``ids`` of the layer ``index`` marked
  view.mark = (index, ids) => mark([...loaded[index].volumes.values()].filter((v) => ids.includes(v.id)));
  // the volumes of the record ``key`` of the chunk ``chunkId`` marked (null: none)
  view.highlight = (chunkId, key) => {
    const items = [];
    for (const m of loaded) {
      if (!m.volumes || !key || m.chunk.id !== chunkId) continue;
      for (const v of m.volumes.values()) if (v.data.record === key) items.push(v);
    }
    mark(items);
  };
  view.selected = () => [...new Set(view.marked.map((v) => v.data.key))];

  // the visible models and clouds, every tile they need loaded (the volumes are loaded with the view, their files
  // read before the view was made): a volumes layer shown never stands for the tiles of a model or a cloud still on
  // their way, the tiles shown must have some tile in view; volumes alone are ready at once
  view.ready = () => {
    if (loaded.some((m) => m.looks && [...m.looks.values()].some((look) => look.loading))) return false;
    const shown = loaded.filter((m) => m.holder.visible);
    const tiled = shown.filter((m) => m.tiles);
    if (!tiled.length) return shown.length > 0;
    return tiled.every((m) => m.tiles.root && m.tiles.loadProgress === 1 && (m.points || m.settled)
      && m.tiles.stats.downloading + m.tiles.stats.parsing + m.tiles.stats.queued === 0)
      && tiled.some((m) => m.tiles.visibleTiles.size > 0);
  };

  // a click (not a drag) picks a point; the second click of a double click ends the measure
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (event) => {
    down = [event.clientX, event.clientY];
  });
  renderer.domElement.addEventListener('click', (event) => {
    if (!down || Math.hypot(event.clientX - down[0], event.clientY - down[1]) > 4) return;
    if (event.detail === 2 && view.mode) {
      if (view.onMeasure) view.onMeasure(view.finish(), true);
      return;
    }
    const point = pick(event.clientX, event.clientY, {preferVolumes: !view.mode});
    if (!point) return;
    if (view.mode) {
      view.points.push(point);
      draw();
      if (view.onMeasure) view.onMeasure(view.result(), false);
    } else {
      view.points = [point];
      view.closed = false;
      draw();
      mark(point.volume ? [point.volume] : []);
      if (view.onPick) view.onPick(point);
    }
  });

  function resize() {
    const w = Math.max(1, container.clientWidth);
    const h = Math.max(1, container.clientHeight);
    renderer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    for (const m of loaded) if (m.tiles) resolution(m.def.type, m.tiles);
  }
  new ResizeObserver(resize).observe(container);
  resize();
  refresh();
  view.home();

  function frame() {
    if (view.active) {
      controls.update();
      scene.updateMatrixWorld();
      camera.updateMatrixWorld();
      for (const m of loaded) {
        if (!m.tiles || !m.holder.visible) continue; // a hidden model or cloud loads nothing
        m.tiles.update();
        adapt(m, performance.now());
      }
      renderer.render(scene, camera);
    }
    window.requestAnimationFrame(frame);
  }
  window.requestAnimationFrame(frame);
  return view;
}
