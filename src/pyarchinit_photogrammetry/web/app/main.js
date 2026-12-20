// The page of a survey: the plan (orthophoto, shaded relief, stratigraphic units, drawings, the traces of the
// sections, the layers of plugins) on a plain metric frame; the models and the point clouds in a 3D tab
// (view3d.js, loaded only when it is opened); the sections and elevations with their orthophotos and drawings in
// a tab of their own, each on the (u, v) plane of its frame; the tabs that plugins add (extras.js). A click gives
// the coordinates, the height and the attributes; distances and areas are measured on the plan, on the model or
// cloud and on a section, in the same panel. A site of several dates shows one date at a time: the selector of
// the dates switches the plan, the 3D view and the sections, the view kept (one frame for all the dates). Every
// text coming from the data is written as text, never as markup.

import {open} from './cog.js';
import {WORDS, pick, isWords} from './i18n.js';
import {recordBlock, attachmentsBlock, attachmentsOf, kindOf} from './records.js';
import {closeViewer, openViewer} from './viewer.js';
import {paradataCard, restingOn} from './paradata.js';
import {countHidden, idsOf, nameOf, propertiesOf, settled, treeOf} from './parts.js';

const ol = window.ol;
const $ = (id) => document.getElementById(id);
const state = {site: null, language: 'it', map: null, entries: [], dems: [], hidden: new Set(), draw: null,
  last: null, whole: false, left: [], tab: 'plan', models: [], view3d: null, opening: null, result3d: null,
  epoch: -1, sections: [], section: null, sectionMap: null, sectionSketch: null, highlight: null, extras: [],
  sketch: null, drawMap: null, records: new Map(), paradata: new Map(), media: new Map(), selected: null, pick: 0, looks: new Map(), looksKey: null,
  lookVersion: new Map(), tuning: null, swatches: [], failed: [], recon: null, partLists: [], partPaints: [], partFolds: new Map(),
  bars: {}};
// ``state.recon``: the reconstructions and the phases of the site when a chunk has a "looks" layer or its volumes in
// groups (else null): the mode shown (remains, reconstruction, both; only with looks), the hypotheses as volumes
// only, the phase shown (null: all), and what the plan draws of them (see the section "the reconstructions").
// ``state.looks`` is another thing: the styles of the layers.

// A new pick (a click on the plan, the model or a section, a record chosen): its number. A pick that waited on a
// file (a records.json, a height) shows nothing when a later one came meanwhile: the panel shows the last one.
function newPick() {
  closeViewer(); // the pictures and the video of what was selected
  state.pick += 1;
  return state.pick;
}

// the volumes of the unit ``key`` of ``chunk`` marked in the 3D view, when there is one (null: none marked)
function mark3d(chunk, key) {
  if (state.view3d && state.view3d.highlight) state.view3d.highlight(chunk ? chunk.id : null, key || null);
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

function word(key) {
  return (WORDS[state.language] || WORDS.it)[key] || key;
}

function title(text) {
  return pick(text, state.language);
}

// a value of the data as text: one given in both languages in the language of the page
function text(value) {
  if (isWords(value)) return title(value);
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

function number(value, digits = 3) {
  return Number(value).toFixed(digits);
}

function colourOf(text, fallback) {
  return typeof text === 'string' && /^#[0-9a-fA-F]{6}$/.test(text) ? text : fallback;
}

function faded(colour, alpha) {
  const n = parseInt(colour.slice(1), 16);
  return `rgba(${n >> 16}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

// ---------------------------------------------------------------------------------------------- dates
// Whether ``chunk`` is shown at the date chosen (every chunk when the site has no dates).
function shown(chunk) {
  const timeline = state.site.timeline;
  if (!timeline || timeline.length < 2 || state.epoch < 0) return true;
  return timeline[state.epoch].chunks.includes(chunk.id);
}

function shownChunks() {
  return state.site.chunks.filter(shown);
}

function dateBar() {
  const timeline = state.site.timeline || [];
  const bar = $('dates');
  if (timeline.length < 2) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;
  bar.replaceChildren(el('span', word('dates'), 'dates-title'));
  const slider = el('input');
  slider.type = 'range';
  slider.min = '0';
  slider.max = String(timeline.length - 1);
  slider.step = '1';
  slider.value = String(state.epoch);
  slider.id = 'date-slider';
  slider.setAttribute('aria-label', word('dates'));
  slider.addEventListener('input', () => setEpoch(Number(slider.value)));
  bar.append(slider);
  timeline.forEach((day, index) => {
    const button = el('button', `${day.date}${day.label ? ` · ${day.label}` : ''}`, 'date');
    button.type = 'button';
    button.dataset.index = String(index);
    if (index === state.epoch) button.classList.add('on');
    button.setAttribute('aria-pressed', String(index === state.epoch));
    button.addEventListener('click', () => setEpoch(index));
    bar.append(button);
  });
}

// whether the layer ``entry`` of the plan is shown: its switch, its date, and the mode of the reconstructions (the
// orthophoto and the relief are remains)
function entryShown(entry) {
  const remains = entry.def.type === 'image' && ['ortho', 'hillshade', 'dem'].includes(entry.def.id);
  return entry.def.visible !== false && shown(entry.chunk)
    && !(remains && state.recon && state.recon.mode === 'reconstruction');
}

function applyVisibility() {
  for (const entry of state.entries) entry.layer.setVisible(entryShown(entry));
  if (state.recon) planLooks();
  if (state.view3d) {
    state.models.forEach((model, index) => {
      // the looks follow the mode of the reconstructions (their layer has no switch of its own)
      const on = model.def.type === 'looks' || model.def.visible !== false;
      state.view3d.setVisible(index, on && shown(model.chunk));
    });
  }
}

// The date ``index`` shown: plan, 3D and sections switch to it, the views stay where they are.
async function setEpoch(index) {
  const timeline = state.site.timeline || [];
  if (index < 0 || index >= timeline.length || index === state.epoch) return;
  state.epoch = index;
  document.documentElement.dataset.epoch = String(index);
  if (state.view3d) state.view3d.highlight(null, null); // the element marked is of the date left
  applyVisibility();
  if (state.section && !shown(state.section.chunk)) {
    // the section of the same name at the new date, else the first one there
    const same = state.sections.find((s) => shown(s.chunk) && s.section.name === state.section.section.name);
    const next = same || state.sections.find((s) => shown(s.chunk)) || null;
    if (next && state.tab === 'sections') await openSection(next, true);
    else state.section = next;
  }
  if (state.tab.startsWith('x:')) await showExtra(state.tab.slice(2));
  state.last = null;
  showWords();
}

// ---------------------------------------------------------------------------------------------- layers
// A raster of the site, or null when the host does not serve range requests and the file is too large to be
// taken whole: the layer is left out and the page says which (see showNotice).
async function raster(chunk, def) {
  const limit = Number(new URLSearchParams(window.location.search).get('whole-limit')) || undefined;
  try {
    const cog = await open(def.url, limit);
    if (cog.whole) state.whole = true;
    return cog;
  } catch (error) {
    if (error.code !== 'no-ranges') throw error;
    state.whole = true;
    state.left.push({chunk, def, size: error.size});
    return null;
  }
}

// The notice of the page: the host serves no ranges (and the rasters too large to be taken whole are left out), and
// the drawings that could not be read.
function showNotice() {
  const box = $('notice');
  box.hidden = !state.whole && !state.failed.length;
  document.documentElement.dataset.ranges = state.whole ? 'none' : 'served';
  box.replaceChildren();
  const several = state.site.chunks.length > 1;
  const named = (chunk, def) => (several ? `${chunk.label}: ` : '') + title(def.title);
  if (state.whole) {
    box.append(el('p', word('noRanges')));
    if (state.left.length) {
      box.append(el('p', word('noRangesLeft')));
      const list = el('ul');
      for (const {chunk, def, size} of state.left) {
        const name = named(chunk, def);
        list.append(el('li', size ? `${name} (${Math.ceil(size / 1048576)} MB)` : name));
      }
      box.append(list);
    }
  }
  if (state.failed.length) {
    box.append(el('p', word('layersFailed')));
    const list = el('ul');
    for (const {chunk, def} of state.failed) list.append(el('li', named(chunk, def)));
    box.append(list);
  }
}

function pictureLayer(def, projection, cog) {
  const full = cog.levels[0];
  const order = cog.levels.map((lv, i) => ({i, factor: 2 ** Math.round(Math.log2(full.width / lv.width))}))
    .sort((a, b) => b.factor - a.factor); // the coarsest first, as the map wants
  const grid = new ol.tilegrid.TileGrid({
    extent: cog.extent, origin: [cog.extent[0], cog.extent[3]],
    resolutions: order.map((o) => cog.resolution[0] * o.factor), tileSize: [full.tileWidth, full.tileHeight],
  });
  const source = new ol.source.DataTile({
    projection, tileGrid: grid, tileSize: [full.tileWidth, full.tileHeight], transition: 0,
    interpolate: !(def.legend && def.legend.kind === 'categorical'), // classes keep the colours of their legend
    loader: async (z, x, y) => {
      const picture = await cog.picture(order[z].i, x, y);
      if (picture) return picture;
      const blank = document.createElement('canvas');
      blank.width = full.tileWidth;
      blank.height = full.tileHeight;
      return blank;
    },
  });
  return new ol.layer.Tile({source, extent: cog.extent, visible: def.visible !== false});
}

// the group of a feature of ``groups`` (a Map by name) from its value ``value`` of the field that groups them; a value
// in two languages is in the group of either of its texts
function groupOf(value, groups) {
  if (value === undefined || value === null) return undefined;
  return isWords(value) ? Object.values(value).map(String).find((x) => groups.has(x)) : String(value);
}

// how the drawings of a vector layer are drawn when the viewer changed nothing
function plainLook(def) {
  return {width: def.id === 'sections' ? 4 : 2, radius: 4, fill: true, fillOpacity: def.id === 'units' ? 0.12 : 0.2};
}

// ---------------------------------------------------------------------------------------------- the reconstructions
// The looks of the hypotheses (looks.json of a chunk: key, model, plan, bounds, footprint, group, record): in the 3D
// view (view3d.js) and on the plan, each its top render (an image over ``bounds``) clipped to its footprint with a
// thin dark outline; a click in the footprint gives the hypothesis. A switch shows the remains, the reconstruction
// or both; a box the hypotheses as their translucent volumes; the phases (the groups of the volumes) all, or one at
// a time: the volumes, looks and unit polygons of the other phases hidden, those in no phase kept.
const LOOK_FILE = (ext) => new RegExp(`^data/(\\d+/)?looks/\\d+\\.${ext}$`); // where the site writes them
const MODES = ['remains', 'reconstruction', 'both'];

// a look of looks.json as the page takes it, or null: a key, its files where the site writes them, four bounds
function cleanReconLook(value) {
  if (!value || typeof value !== 'object' || typeof value.key !== 'string' || !value.key) return null;
  if (typeof value.model !== 'string' || !LOOK_FILE('glb').test(value.model)) return null;
  const bounds = Array.isArray(value.bounds) && value.bounds.length === 4 && value.bounds.every(Number.isFinite)
    && value.bounds[0] < value.bounds[2] && value.bounds[1] < value.bounds[3] ? value.bounds : null;
  const plan = typeof value.plan === 'string' && LOOK_FILE('png').test(value.plan) && bounds ? value.plan : null;
  return {key: value.key, model: value.model, plan, bounds, footprint: value.footprint || null,
    group: typeof value.group === 'string' && value.group ? value.group : null,
    record: typeof value.record === 'string' && value.record ? value.record : null};
}

async function readJson(url) {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(`${url}: HTTP ${answer.status}`);
  return answer.json();
}

// the volumes layer of ``chunk`` (its def), or null
function volumesDef(chunk) {
  return (chunk.layers || []).find((d) => d.type === 'volumes') || null;
}

// the groups of the volumes of ``chunk`` that are phases (those of no group left aside)
function phasesOf(chunk) {
  const def = volumesDef(chunk);
  return ((def && def.groups) || []).filter((g) => g && typeof g.name === 'string' && g.name !== '');
}

// The state of the reconstructions and phases of ``site`` (``looks``: its "looks" layers), or null when it has
// neither looks nor volumes in groups. The phases come from every chunk with volumes in groups, looks or not.
function reconOf(site, looks) {
  const phases = [];
  const grouped = [];
  for (const chunk of site.chunks) {
    const own = phasesOf(chunk);
    if (own.length) grouped.push(chunk);
    for (const group of own) if (!phases.some((g) => g.name === group.name)) phases.push(group);
  }
  if (!looks.length && !phases.length) return null;
  // the chunks whose volumes the plan reads: for the phases of their polygons, for the hypotheses of their looks
  const chunks = [...new Set([...grouped, ...looks.map((l) => l.chunk)])];
  return {mode: 'both', volumesOnly: false, phase: null, layers: looks, hasLooks: looks.length > 0, data: new Map(),
    volumes: new Map(), phases, chunks, plan: [], outline: null, byFeature: new Map(), phaseOf: new WeakMap()};
}

// The looks of every chunk with a "looks" layer read (and the volumes of the chunk, for the phases of the polygons),
// their images put on the plan under the drawings. A file that cannot be read is named in the notice.
async function readReconstructions(projection) {
  const recon = state.recon;
  await Promise.all(recon.layers.map(async ({chunk, def}) => {
    try {
      const block = await readJson(def.url);
      const looks = (Array.isArray(block && block.looks) ? block.looks : []).map(cleanReconLook).filter(Boolean);
      recon.data.set(chunk.id, looks);
    } catch (error) {
      console.warn(`${def.url}: ${error && error.message}`);
      recon.data.set(chunk.id, []);
      state.failed.push({chunk, def});
    }
  }).concat(recon.chunks.map(async (chunk) => {
    const volumes = volumesDef(chunk);
    if (!volumes || typeof volumes.data !== 'string') return;
    try {
      const block = await readJson(volumes.data);
      recon.volumes.set(chunk.id, Array.isArray(block && block.volumes) ? block.volumes : []);
    } catch (error) {
      console.warn(`${volumes.data}: ${error && error.message}`);
    }
  })));
  const reader = new ol.format.GeoJSON();
  const outline = new ol.style.Style({stroke: new ol.style.Stroke({color: 'rgba(20, 20, 20, 0.85)', width: 1})});
  recon.outline = new ol.layer.Vector({source: new ol.source.Vector(),
    style: (feature) => {
      const item = recon.byFeature.get(feature);
      return item && item.layer.getVisible() ? outline : null; // the outline of a look shown
    }});
  const images = [];
  for (const {chunk} of recon.layers) {
    for (const look of recon.data.get(chunk.id) || []) {
      if (!look.plan) continue;
      let shape = null;
      try {
        shape = look.footprint ? reader.readGeometry(look.footprint) : null;
      } catch (error) {
        shape = null; // no footprint that can be read: the image whole, within its bounds
      }
      if (shape && !['Polygon', 'MultiPolygon'].includes(shape.getType())) shape = null;
      const ring = shape || ol.geom.Polygon.fromExtent(look.bounds);
      // anonymous: a picture at the data store of the site (another origin) leaves the map's canvas readable
      const layer = new ol.layer.Image({source: new ol.source.ImageStatic({url: dataUrl(look.plan), projection,
        imageExtent: look.bounds, crossOrigin: 'anonymous'}), visible: false});
      const rings = ring.getType() === 'MultiPolygon' ? ring.getCoordinates().flat() : ring.getCoordinates();
      layer.on('prerender', (event) => { // only inside its footprint
        const context = event.context;
        context.save();
        context.beginPath();
        for (const part of rings) {
          part.forEach((c, i) => { // a place of the plan to a pixel of the map, then of its canvas
            const [px, py] = ol.render.getRenderPixel(event, state.map.getPixelFromCoordinate(c));
            if (i) context.lineTo(px, py);
            else context.moveTo(px, py);
          });
          context.closePath();
        }
        context.clip('evenodd');
      });
      layer.on('postrender', (event) => event.context.restore());
      const feature = new ol.Feature(ring);
      const item = {chunk, look, layer, shape: ring, feature};
      recon.byFeature.set(feature, item);
      recon.outline.getSource().addFeature(feature);
      recon.plan.push(item);
      images.push(layer);
    }
  }
  // over the pictures, under the drawings
  const all = state.map.getLayers();
  let at = all.getArray().findIndex((layer) => layer instanceof ol.layer.Vector);
  if (at < 0) at = all.getLength();
  for (const layer of [...images, recon.outline]) all.insertAt(at++, layer);
  planLooks();
}

// whether the look of the group ``group`` is in the phase shown
function inPhase(group) {
  return !state.recon.phase || !group || group === state.recon.phase;
}

// the looks of the plan shown or not by the mode, the box of the volumes, the phase and the date
function planLooks() {
  const recon = state.recon;
  for (const item of recon.plan) {
    const volumes = volumesDef(item.chunk);
    const off = volumes && hiddenOf(volumes).has(item.look.key); // hidden in the list of the elements
    item.layer.setVisible(recon.mode !== 'remains' && !recon.volumesOnly && shown(item.chunk)
      && inPhase(item.look.group) && !off);
  }
  if (recon.outline) recon.outline.changed();
}

// the phase of the unit polygon ``feature`` of the units layer ``def``: that of the volume of its type, number and
// area (as site_volumes.apply_groups gives the volumes theirs); null in none
const TEXT = (value) => (value === undefined || value === null ? '' : String(value).trim());
const KIND = (value) => (TEXT(value) || 'US').toUpperCase();
function polygonPhase(def, feature) {
  const recon = state.recon;
  if (!recon.phaseOf.has(feature)) {
    const entry = state.entries.find((e) => e.def === def);
    const volumes = entry ? recon.volumes.get(entry.chunk.id) || [] : [];
    const kind = KIND(feature.get('tipo'));
    const us = TEXT(feature.get('us'));
    const area = TEXT(feature.get('area'));
    const found = us ? volumes.find((v) => v && KIND(v.tipo) === kind && TEXT(v.us) === us
      && (!area || !TEXT(v.area) || TEXT(v.area) === area)) : null;
    recon.phaseOf.set(feature, found && typeof found.group === 'string' && found.group ? found.group : null);
  }
  return recon.phaseOf.get(feature);
}

// everything drawn again after a switch of the reconstructions: plan, 3D view, the controls in the list
function applyRecon() {
  const recon = state.recon;
  applyVisibility();
  for (const entry of state.entries) {
    if (entry.def.id === 'units') entry.layer.changed();
  }
  if (state.view3d && state.view3d.setMode) {
    state.view3d.setMode(recon.mode);
    state.view3d.setVolumesOnly(recon.volumesOnly);
    state.view3d.setPhase(recon.phase);
  }
  for (const input of document.querySelectorAll('#layers [data-mode]')) input.checked = input.dataset.mode === recon.mode;
  for (const input of document.querySelectorAll('#layers [data-volumes-only]')) input.checked = recon.volumesOnly;
  for (const input of document.querySelectorAll('#layers [data-phases]')) {
    input.checked = input.dataset.phases === (recon.phase ? 'one' : 'all');
  }
  for (const select of document.querySelectorAll('#layers select[data-phase]')) {
    if (recon.phase) select.value = recon.phase;
  }
  for (const fill of state.partLists) fill(); // the elements of the mode and of the phase
  paintParts();
}

function setMode(mode) {
  if (!state.recon || !MODES.includes(mode)) return;
  state.recon.mode = mode;
  applyRecon();
}

// the phase ``name`` shown alone (null: every phase)
function setPhase(name) {
  if (!state.recon) return;
  state.recon.phase = name && state.recon.phases.some((g) => g.name === name) ? name : null;
  applyRecon();
}

function setVolumesOnly(on) {
  if (!state.recon) return;
  state.recon.volumesOnly = Boolean(on);
  applyRecon();
}

let reconControls = 0; // the names of the radio groups (one set of controls a list)

function radio(name, checked, value, attribute, label, onChoose) {
  const row = el('label', null, 'tune-check');
  const input = el('input');
  input.type = 'radio';
  input.name = name;
  input.checked = checked;
  input.dataset[attribute] = value;
  input.addEventListener('change', () => {
    if (input.checked) onChoose();
  });
  row.append(input, el('span', label));
  return row;
}

// The switches of the reconstructions at the head of the list of the layers (plan and 3D): remains, reconstruction
// or both; the hypotheses as volumes; the phases, all or one at a time (none without groups).
function reconSwitches(box) {
  const recon = state.recon;
  if (!recon) return;
  reconControls += 1;
  const part = el('div', null, 'recon');
  if (recon.hasLooks) { // remains, reconstruction, both: only with looks
    const modes = el('div', null, 'recon-modes');
    modes.setAttribute('role', 'radiogroup');
    modes.setAttribute('aria-label', title(recon.layers[0].def.title) || word('reconstruction'));
    for (const mode of MODES) {
      modes.append(radio(`recon-mode-${reconControls}`, recon.mode === mode, mode, 'mode', word(mode),
        () => setMode(mode)));
    }
    part.append(modes);
    const only = el('label', null, 'tune-check');
    only.append(check(recon.volumesOnly, setVolumesOnly), el('span', word('volumesOnly')));
    only.querySelector('input').dataset.volumesOnly = '';
    part.append(only);
  }
  if (recon.phases.length) {
    const phases = el('div', null, 'recon-phases');
    phases.setAttribute('role', 'radiogroup');
    phases.setAttribute('aria-label', word('phases'));
    const select = el('select');
    select.dataset.phase = '';
    select.setAttribute('aria-label', word('phases'));
    for (const group of recon.phases) {
      const option = el('option', title(group.title) || group.name);
      option.value = group.name;
      select.append(option);
    }
    if (recon.phase) select.value = recon.phase;
    select.addEventListener('change', () => setPhase(select.value));
    phases.append(radio(`recon-phase-${reconControls}`, !recon.phase, 'all', 'phases', word('phaseAll'),
      () => setPhase(null)));
    const one = el('div', null, 'recon-one'); // the list of the phases beside its choice, out of its label
    one.append(radio(`recon-phase-${reconControls}`, Boolean(recon.phase), 'one', 'phases', word('phaseOne'),
      () => setPhase(select.value)), select);
    phases.append(one);
    part.append(phases);
  }
  box.append(part);
}

// whether the feature ``feature`` of the vector layer ``def`` is in a group the viewer made invisible (opacity 0)
function inClearGroup(def, feature) {
  if (!def || !def.groups || !def.groups.length) return false;
  const groups = new Map(def.groups.map((g) => [g.name, g]));
  const group = groupOf(feature.get(def.group_by || 'layer'), groups);
  return group !== undefined && (state.looks.get(`${def.url}|${group}`) || {}).opacity === 0;
}

function vectorStyle(def) {
  const groups = new Map((def.groups || []).map((g) => [g.name, g]));
  const by = def.group_by || 'layer';
  // the drawing of a feature is two styles: its look (colour, width, size, fill: one style for each look, shared by
  // all the features that have it) and its label (one for each label, kind and opacity of its group: kept when the
  // colour, the width, the size or the fill change, made again only when the opacity of a group does). Thousands of
  // stones or height points each with its label make no style for each feature when a look changes.
  const cache = new Map();
  const texts = new Map();
  let alphas = '';
  const looks = new Map(); // what the viewer chose for each group (see lookOf), with the layer's own under it
  let version = -1;
  const wide = def.id === 'sections';
  const lookOf = (group) => {
    if (!looks.has(group)) {
      const layer = state.looks.get(def.url) || {};
      const own = group === undefined ? {} : state.looks.get(`${def.url}|${group}`) || {};
      const all = {...plainLook(def), ...layer, ...own};
      // the opacity of the whole layer is the layer's (setOpacity); that of a group goes into its colours
      looks.set(group, {colour: own.colour || layer.colour || null, alpha: own.opacity ?? 1, width: all.width,
        radius: all.radius, fill: all.fill === false ? 0 : all.fillOpacity});
    }
    return looks.get(group);
  };
  const textOf = (label, kind, alpha) => {
    const key = `${alpha}|${kind}|${label}`;
    if (!texts.has(key)) {
      texts.set(key, new ol.style.Style({text: new ol.style.Text({
        text: label, font: '12px system-ui, sans-serif', overflow: kind !== 'Point',
        placement: wide && kind === 'LineString' ? 'line' : 'point',
        offsetY: kind === 'Point' ? -11 : 0,
        fill: new ol.style.Fill({color: alpha < 1 ? faded('#111111', alpha) : '#111'}),
        stroke: new ol.style.Stroke({color: `rgba(255, 255, 255, ${0.85 * alpha})`, width: 3}),
      })}));
    }
    return texts.get(key);
  };
  return (feature) => {
    const now = state.lookVersion.get(def.url) || 0;
    if (now !== version) { // the looks changed: their styles made again, once for each look
      cache.clear();
      looks.clear();
      version = now;
      const opacities = [...groups.keys()].map((g) => (state.looks.get(`${def.url}|${g}`) || {}).opacity ?? 1).join();
      if (opacities !== alphas) texts.clear();
      alphas = opacities;
    }
    if (def.id === 'units' && state.recon && state.recon.phase) { // one phase at a time: another phase hidden
      const phase = polygonPhase(def, feature);
      if (phase && phase !== state.recon.phase) return null;
    }
    // the remains alone: the plan of a hypothesis hidden, as its volume in the 3D view
    if (def.id === 'units' && state.recon && state.recon.mode === 'remains' && feature.get('virtual') === true) {
      return null;
    }
    const p = feature.getProperties();
    const group = groupOf(p[by], groups);
    if (group !== undefined && state.hidden.has(`${def.url}|${group}`)) return null;
    const look = lookOf(group);
    const {alpha, width, radius} = look;
    // a reconstructive hypothesis (``virtual``) is filled as it says, unless the viewer chose a fill for the layer
    const chosenFill = (state.looks.get(def.url) || {}).fillOpacity !== undefined
      || (group !== undefined && (state.looks.get(`${def.url}|${group}`) || {}).fillOpacity !== undefined);
    const fill = p.virtual === true && typeof p.fill_opacity === 'number' && look.fill > 0 && !chosenFill
      ? p.fill_opacity : look.fill;
    if (alpha === 0) return null; // a group made invisible: as one switched off (no label, no click)
    const known = groups.get(group);
    const colour = colourOf(look.colour,
      colourOf(p.colour, colourOf(known && known.colour, colourOf(def.colour, '#ffb000'))));
    const label = p.label === undefined || p.label === null ? '' : text(p.label);
    const kind = feature.getGeometry().getType();
    const key = `${colour}|${alpha}|${width}|${radius}|${fill}`;
    if (!cache.has(key)) {
      const line = alpha < 1 ? faded(colour, alpha) : colour;
      cache.set(key, new ol.style.Style({
        stroke: new ol.style.Stroke({color: line, width}),
        fill: new ol.style.Fill({color: faded(colour, fill * alpha)}),
        image: new ol.style.Circle({radius, fill: new ol.style.Fill({color: line}),
          stroke: new ol.style.Stroke({color: `rgba(255, 255, 255, ${alpha})`, width: 1})}),
      }));
    }
    return label ? [cache.get(key), textOf(label, kind, alpha)] : cache.get(key);
  };
}

// a vector layer of ``def``, empty: its drawings come with readVector
function vectorOf(def) {
  return new ol.layer.Vector({source: new ol.source.Vector(), style: vectorStyle(def), visible: def.visible !== false,
    declutter: true});
}

// the drawings of ``def`` (its GeoJSON, read whole) put in ``layer``
async function readVector(layer, def, projection) {
  const answer = await fetch(def.url);
  if (!answer.ok) throw new Error(`${def.url}: HTTP ${answer.status}`);
  const features = new ol.format.GeoJSON().readFeatures(await answer.json(),
    {dataProjection: projection, featureProjection: projection});
  layer.getSource().addFeatures(features);
  return layer;
}

async function vectorLayer(def, projection) {
  return readVector(vectorOf(def), def, projection);
}

// The drawings of the layers of the plan, read after the plan and its list are shown (a host slow to give a large
// GeoJSON leaves the page usable meanwhile): each layer drawn when its file comes, its row no longer marked as
// loading; one that cannot be read is named in the notice and the others go on.
function readVectors(projection) {
  return Promise.all(state.entries.filter((e) => e.loading).map((entry) => (
    readVector(entry.layer, entry.def, projection).catch((error) => {
      console.warn(`${entry.def.url}: ${error && error.message}`);
      state.failed.push(entry);
    }).finally(() => {
      entry.loading = false;
      if (entry.mark) entry.mark.remove();
      entry.mark = null;
      if (state.failed.includes(entry)) {
        showNotice();
        return;
      }
      // what was done before its drawings came: the unit selected marked, the open panel of its looks made again
      // (the controls of the kinds of its drawings)
      const chosen = state.last && state.last.selected;
      if (entry.def.id === 'units' && chosen && chosen.chunk === entry.chunk && state.tab === 'plan') {
        markUnits(chosen.chunk, chosen.key);
      }
      if (state.lookOpen && state.lookOpen.layer === entry.layer && state.tuning === state.lookOpen.key) {
        state.lookOpen.show();
      }
    }))));
}

function sketchLayer() {
  return new ol.layer.Vector({source: new ol.source.Vector(), style: new ol.style.Style({
    stroke: new ol.style.Stroke({color: '#0b6bcb', width: 2}),
    fill: new ol.style.Fill({color: 'rgba(11, 107, 203, 0.15)'}),
  })});
}

// ---------------------------------------------------------------------------------------------- the looks
// What a viewer changed in the looks of the layers: the opacity of every layer of the plan and of the model and the
// cloud of the 3D tab; for the drawings (a vector layer, a group of its drawings) also the colour, the width of the
// lines, the size of the points and the fill of the polygons. ``state.looks``: {key: look} with key the url of the
// layer, or ``url|group`` for a group; a look holds only what was changed. Kept in this browser for this site; a
// page without storage (a private window, storage blocked) keeps them until it is closed.
const RANGES = {opacity: [0, 1], width: [1, 8], radius: [2, 12], fillOpacity: [0, 1]};

// the key of the looks of this site in the storage: its folder on the host, its title and its chunks (a site built
// again keeps them; two sites of one title on one host keep their own)
function looksKey(site) {
  const folder = window.location.pathname.replace(/[^/]*$/, '');
  const words = JSON.stringify([folder, site.title || '', (site.chunks || []).map((c) => [c.id, c.label])]);
  let hash = 0x811c9dc5; // FNV-1a
  for (let i = 0; i < words.length; i++) hash = Math.imul(hash ^ words.charCodeAt(i), 0x01000193) >>> 0;
  return `ppg-site-looks:${hash.toString(16)}`;
}

// a look read from the storage: only the known values, each within its range
function cleanLook(value) {
  const look = {};
  if (!value || typeof value !== 'object') return look;
  for (const [name, [lo, hi]] of Object.entries(RANGES)) {
    const v = value[name];
    if (typeof v === 'number' && Number.isFinite(v)) look[name] = Math.min(hi, Math.max(lo, v));
  }
  if (colourOf(value.colour, null)) look.colour = value.colour;
  if (typeof value.fill === 'boolean') look.fill = value.fill;
  if (Array.isArray(value.hidden)) { // the elements of the 3D view hidden (the key: their layer); none is a choice too
    look.hidden = value.hidden.filter((id) => typeof id === 'string' && id.length < 300).slice(0, 5000);
  }
  return look;
}

function loadLooks(site) {
  state.looksKey = looksKey(site);
  try {
    const kept = JSON.parse(window.localStorage.getItem(state.looksKey) || '{}');
    for (const [key, value] of Object.entries(kept && typeof kept === 'object' ? kept : {})) {
      const look = cleanLook(value);
      if (Object.keys(look).length) state.looks.set(key, look);
    }
  } catch (error) { /* no storage, or nothing readable in it: the looks of the site */ }
  for (const def of site.chunks.flatMap((c) => c.layers || [])) { // a layer of elements that the site leaves off
    if (def.type !== 'volumes' || def.visible !== false) continue;
    def.off = true;
    if ((state.looks.get(def.url) || {}).hidden) def.visible = true; // as this viewer left its elements
  }
}

let unsaved = false; // a value chosen and not yet kept (a slider not let go)

function saveLooks() {
  unsaved = false;
  try {
    if (state.looks.size) window.localStorage.setItem(state.looksKey, JSON.stringify(Object.fromEntries(state.looks)));
    else window.localStorage.removeItem(state.looksKey);
  } catch (error) { /* not kept: the looks last until the page is closed */ }
}

// The looks of ``item`` on the plan or in the 3D view: the opacity of a whole layer, the drawings styled again.
// item: {key, layer?, def?, group?, vector?, model?}
function applyLook(item) {
  const look = state.looks.get(item.key) || {};
  if (item.model !== undefined) {
    if (state.view3d && state.view3d.setOpacity) state.view3d.setOpacity(item.model, look.opacity ?? 1);
    return;
  }
  if (item.group === undefined) item.layer.setOpacity(look.opacity ?? 1);
  if (item.vector) {
    state.lookVersion.set(item.def.url, (state.lookVersion.get(item.def.url) || 0) + 1);
    item.layer.changed();
  }
  paintSwatches();
}

// The looks of ``item`` applied at the next frame of the page: a slider dragged over thousands of drawings styles
// them again once a frame, not once for each of its moves.
const pendingLooks = new Map();
function scheduleLook(item) {
  if (!pendingLooks.size) {
    window.requestAnimationFrame(() => {
      const items = [...pendingLooks.values()];
      pendingLooks.clear();
      items.forEach(applyLook);
    });
  }
  pendingLooks.set(item.key, item);
}

// the swatches of the layer list in the colour chosen, else in that of the site
function paintSwatches() {
  for (const {node, key, layer, base} of state.swatches) {
    const own = state.looks.get(key) || {};
    const whole = layer ? state.looks.get(layer) || {} : {};
    node.style.background = colourOf(own.colour, colourOf(whole.colour, base));
  }
}

// the swatch of a row: ``key`` its look, ``layer`` the look of its layer (for a group), ``base`` its colour
function swatchOf(key, layer, base) {
  const node = el('span', null, 'swatch');
  state.swatches.push({node, key, layer, base: colourOf(base, '#888')});
  return node;
}

// the kinds of geometry of the drawings of ``item`` (of its group when it is one): Point, LineString, Polygon
function kindsOf(item) {
  const kinds = new Set();
  const groups = new Map((item.def.groups || []).map((g) => [g.name, g]));
  const by = item.def.group_by || 'layer';
  for (const feature of item.layer.getSource().getFeatures()) {
    if (item.group !== undefined && groupOf(feature.get(by), groups) !== item.group) continue;
    const kind = feature.getGeometry().getType().replace('Multi', '');
    if (kind === 'GeometryCollection') ['Point', 'LineString', 'Polygon'].forEach((k) => kinds.add(k));
    else kinds.add(kind);
    if (kinds.size >= 3) break;
  }
  return kinds.size ? kinds : new Set(['Point', 'LineString', 'Polygon']); // none read: every control
}

let controls = 0; // the ids of the controls and the panels

// a row of a panel: the name of the control (its label), its value shown beside it, the control under them
function tuneRow(panel, name, input, output) {
  const row = el('div', null, 'tune-row');
  controls += 1;
  input.id = `look-control-${controls}`;
  const label = el('label', name);
  label.htmlFor = input.id;
  row.append(label);
  if (output) {
    output.htmlFor = input.id;
    row.append(output);
  }
  row.append(input);
  panel.append(row);
}

function slider(min, max, value) {
  const input = el('input');
  input.type = 'range';
  input.min = String(min);
  input.max = String(max);
  input.step = '1';
  input.value = String(value);
  return input;
}

// The panel of the looks of ``item`` under its row: a slider of opacity; for drawings colour, width of the lines,
// size of the points, fill of the polygons; a button back to the looks of the site (``reopen``: the panel made again).
function lookPanel(item, button, reopen) {
  const panel = el('div', null, item.group === undefined ? 'tune-panel' : 'tune-panel group');
  panel.dataset.look = item.key;
  const base = item.vector ? plainLook(item.def) : {};
  const look = () => state.looks.get(item.key) || {};
  const parent = () => (item.group === undefined ? {} : state.looks.get(item.def.url) || {});
  const shownValue = (name) => look()[name] ?? parent()[name] ?? base[name];
  // a value chosen: drawn at the next frame; kept in the storage when the control is let go (``change``)
  const set = (name, value) => {
    state.looks.set(item.key, {...look(), [name]: value});
    unsaved = true;
    scheduleLook(item);
    button.classList.add('changed');
  };
  panel.addEventListener('change', saveLooks);
  const percent = (v) => `${Math.round(v)} %`;
  const opacity = slider(0, 100, Math.round((look().opacity ?? 1) * 100));
  const opacityOut = el('output', percent(opacity.value));
  opacity.dataset.look = 'opacity';
  opacity.addEventListener('input', () => {
    opacityOut.textContent = percent(opacity.value);
    set('opacity', Number(opacity.value) / 100);
  });
  tuneRow(panel, word('opacity'), opacity, opacityOut);
  if (item.vector) {
    const kinds = kindsOf(item);
    const colour = el('input');
    colour.type = 'color';
    colour.dataset.look = 'colour';
    colour.value = colourOf(shownValue('colour'), item.colour);
    colour.addEventListener('input', () => set('colour', colour.value));
    tuneRow(panel, word('colour'), colour);
    if (kinds.has('LineString') || kinds.has('Polygon')) {
      const width = slider(RANGES.width[0], RANGES.width[1], shownValue('width'));
      const out = el('output', `${width.value} px`);
      width.dataset.look = 'width';
      width.addEventListener('input', () => {
        out.textContent = `${width.value} px`;
        set('width', Number(width.value));
      });
      tuneRow(panel, word('lineWidth'), width, out);
    }
    if (kinds.has('Point')) {
      const radius = slider(RANGES.radius[0], RANGES.radius[1], shownValue('radius'));
      const out = el('output', `${radius.value} px`);
      radius.dataset.look = 'radius';
      radius.addEventListener('input', () => {
        out.textContent = `${radius.value} px`;
        set('radius', Number(radius.value));
      });
      tuneRow(panel, word('pointSize'), radius, out);
    }
    if (kinds.has('Polygon')) {
      const amount = slider(0, 100, Math.round(shownValue('fillOpacity') * 100));
      const out = el('output', percent(amount.value));
      amount.dataset.look = 'fillOpacity';
      const fill = check(shownValue('fill') !== false, (on) => {
        amount.disabled = !on;
        set('fill', on); // kept by the change of the panel
      });
      fill.dataset.look = 'fill';
      amount.disabled = !fill.checked;
      amount.addEventListener('input', () => {
        out.textContent = percent(amount.value);
        set('fillOpacity', Number(amount.value) / 100);
      });
      const line = el('label', null, 'tune-check');
      line.append(fill, el('span', word('fill')));
      panel.append(line);
      tuneRow(panel, word('fillOpacity'), amount, out);
    }
  }
  const reset = el('button', word('reset'));
  reset.type = 'button';
  reset.dataset.look = 'reset';
  reset.addEventListener('click', () => {
    state.looks.delete(item.key);
    pendingLooks.delete(item.key);
    saveLooks();
    applyLook(item);
    button.classList.remove('changed');
    reopen(); // the controls back to the looks of the site, the focus on this button again
  });
  panel.append(reset);
  return panel;
}

// The row ``row`` of a layer (the label of its switch) in a line with the button of the looks of ``item`` after it,
// out of the label; a click opens its panel under the line (one panel at a time).
function lookLine(box, row, item, name) {
  const line = el('div', null, row.classList.contains('group') ? 'layer-line group' : 'layer-line');
  line.append(row);
  box.append(line);
  return lookButton(line, item, name);
}

function lookButton(row, item, name) {
  const button = el('button', null, 'tune'); // its mark drawn by the style: no text in the row of the layer
  button.type = 'button';
  button.title = word('layerStyle');
  button.setAttribute('aria-label', `${word('layerStyle')}: ${name}`);
  button.setAttribute('aria-expanded', 'false');
  button.dataset.look = item.key;
  if (state.looks.has(item.key)) button.classList.add('changed');
  let panel = null;
  const show = (open) => {
    if (panel) panel.remove();
    panel = open ? lookPanel(item, button, () => {
      show(true);
      panel.querySelector('[data-look="reset"]').focus();
    }) : null;
    if (panel) {
      controls += 1;
      panel.id = `look-panel-${controls}`;
      row.after(panel);
      button.setAttribute('aria-controls', panel.id);
      state.lookOpen = {key: item.key, layer: item.layer, show: () => show(true)}; // made again when its drawings come
    } else button.removeAttribute('aria-controls');
    button.setAttribute('aria-expanded', String(open));
  };
  button.addEventListener('click', () => {
    const open = state.tuning !== item.key;
    for (const other of document.querySelectorAll('#layers button.tune[aria-expanded="true"]')) {
      if (other !== button) other.click();
    }
    state.tuning = open ? item.key : null;
    show(open);
  });
  row.append(button);
  if (state.tuning === item.key && row.parentNode) show(true); // the list made again (another language, date...)
  return button;
}

// ---------------------------------------------------------------------------------------------- the side
function check(checked, onChange) {
  const box = el('input');
  box.type = 'checkbox';
  box.checked = checked;
  box.addEventListener('change', () => onChange(box.checked));
  return box;
}

// the rows of the groups of drawings of ``def``; ``tools``: each with the button of its looks (on the plan)
function groupRows(box, def, layer, tools = false) {
  for (const group of def.groups || []) {
    const key = `${def.url}|${group.name}`;
    const sub = el('label', null, 'layer group');
    const mark = check(!state.hidden.has(key), (on) => {
      if (on) state.hidden.delete(key);
      else state.hidden.add(key);
      layer.changed();
    });
    const swatch = tools ? swatchOf(key, def.url, group.colour) : el('span', null, 'swatch');
    if (!tools) swatch.style.background = colourOf(group.colour, '#888');
    sub.append(mark, swatch, el('span', title(group.title)), el('span', group.count, 'count'));
    if (tools) {
      lookLine(box, sub, {key, layer, def, group: group.name, vector: true,
        colour: colourOf(group.colour, colourOf(def.colour, '#ffb000'))}, title(group.title));
    } else box.append(sub);
  }
}

// the legend of a raster layer of the plan (site.json ``legend``): a ramp with its ends and unit, or its classes
function legendRows(box, def) {
  const legend = def.legend;
  if (!legend || legend.kind === 'rgb') return;
  if (legend.kind === 'categorical') {
    for (const item of legend.items || []) {
      const row = el('div', null, 'layer group legend');
      const swatch = el('span', null, 'swatch');
      swatch.style.background = colourOf(item.colour, '#888');
      row.append(swatch); // classes without a title: their colours alone (values the site does not tell)
      if (item.title !== undefined && item.title !== null) row.append(el('span', title(item.title)));
      box.append(row);
    }
    return;
  }
  const colours = (legend.colours || []).map((c) => colourOf(c, '#888'));
  if (colours.length < 2) return;
  const row = el('div', null, 'layer group legend');
  const bar = el('span', null, 'ramp');
  bar.style.background = `linear-gradient(to right, ${colours.join(', ')})`;
  const unit = legend.unit ? ` ${legend.unit}` : '';
  const end = (v) => `${Number(v).toLocaleString(state.language, {maximumFractionDigits: 3})}${unit}`;
  if (typeof legend.min === 'number' && typeof legend.max === 'number') { // no ends: values the site does not tell
    row.append(el('span', end(legend.min), 'count'), bar, el('span', end(legend.max), 'count'));
  } else {
    row.append(bar);
  }
  box.append(row);
}

function modelList(box) {
  reconSwitches(box);
  const several = shownChunks().length > 1;
  let last = null;
  state.models.forEach((model, index) => {
    if (!shown(model.chunk) || model.def.type === 'looks') return; // the looks: by the switches above
    if (several && last !== model.chunk) box.append(el('h3', model.chunk.label));
    last = model.chunk;
    if (model.def.type === 'volumes') {
      elementList(box, model, index);
      return;
    }
    const row = el('label', null, 'layer');
    row.dataset.layer = model.def.id;
    row.append(check(model.def.visible !== false, (on) => {
      model.def.visible = on;
      if (state.view3d) state.view3d.setVisible(index, on && shown(model.chunk));
    }), el('span', title(model.def.title)));
    if (model.def.faces) row.append(el('span', `${Math.round(model.def.faces / 1000)}k △`, 'count'));
    if (model.def.points) row.append(el('span', `${(model.def.points / 1e6).toFixed(2)} M`, 'count'));
    // the opacity of a model or a cloud (the volumes have their own, lighter when not chosen)
    lookLine(box, row, {key: model.def.url, model: index}, title(model.def.title));
    if (model.def.download) {
      const link = el('a', word('downloadCloud'), 'download');
      link.href = model.def.download;
      link.setAttribute('download', '');
      box.append(link);
    }
  });
}

// ---------------------------------------------------------------------------------------------- the elements
// The unit volumes of the 3D view with their looks, one by one (parts.js): a list in the panel, by groups that fold,
// with a box each (a group half hidden has the third state); the one marked has its buttons on the model and over
// its record; what is hidden is said on the model, with the way back. Hidden: the ids in the look of the layer
// (``state.looks``), kept in this browser with the other looks; all of them in a layer that the site leaves off, until
// something of it is shown.
function hiddenOf(def) {
  const kept = new Set((state.looks.get(def.url) || {}).hidden || []);
  const model = state.models.find((m) => m.def === def);
  const volumes = model ? volumesOfChunk(model.chunk) : [];
  if (!volumes.length) return kept; // not read yet
  return def.visible === false ? new Set(volumes.flatMap(idsOf)) : settled(kept, volumes);
}

// the volumes of proxies.json of ``chunk``, as the view or the plan read them ([] before)
function volumesOfChunk(chunk) {
  const index = state.models.findIndex((m) => m.chunk === chunk && m.def.type === 'volumes');
  const loaded = state.view3d && state.view3d.models[index];
  const read = loaded && loaded.data ? loaded.data.volumes : state.recon && state.recon.volumes.get(chunk.id);
  return (Array.isArray(read) ? read : []).filter((v) => v && typeof v.key === 'string');
}

// the elements of ``chunk`` that the mode and the phase show, hidden by hand or not
function elementsOf(chunk) {
  const {mode, phase} = state.recon || {mode: 'both', phase: null};
  return volumesOfChunk(chunk).filter((v) => mode !== (v.virtual === true ? 'remains' : 'reconstruction')
    && (!phase || !v.group || v.group === phase));
}

// the layers of volumes shown now: [{chunk, def, index}]
function elementLayers() {
  return state.models.map(({chunk, def}, index) => ({chunk, def, index}))
    .filter(({chunk, def}) => def.type === 'volumes' && shown(chunk));
}

// the ids of the measured units of ``chunk`` that the survey itself shows in the 3D view: a wall cannot be taken out of the
// survey model, so they are not hidden one by one (view3d.js: inSurvey)
function surveyedIds(chunk) {
  const model = state.models.find((m) => m.chunk === chunk && m.def.type === 'volumes');
  if (state.tab !== '3d' || !state.view3d || !model || model.def.visible === false || !state.view3d.inSurvey(chunk)) {
    return new Set();
  }
  return new Set(volumesOfChunk(chunk).filter((v) => v.virtual !== true).flatMap(idsOf));
}

// the ids ``ids`` of the layer ``def`` hidden or shown, kept, and everything drawn again
function hideParts(changes) {
  for (const {def, ids, on} of changes) {
    const hidden = hiddenOf(def);
    for (const id of ids) {
      if (on) hidden.delete(id);
      else hidden.add(id);
    }
    def.visible = true; // what is hidden of it is said one by one from here on
    const {hidden: before, ...look} = state.looks.get(def.url) || {};
    if (hidden.size || def.off) state.looks.set(def.url, {...look, hidden: [...hidden]});
    else if (Object.keys(look).length) state.looks.set(def.url, look);
    else state.looks.delete(def.url);
    const index = state.models.findIndex((m) => m.def === def);
    if (state.view3d) state.view3d.setHidden(index, hidden);
  }
  saveLooks();
  applyVisibility();
  paintParts();
}

function showAllParts() {
  hideParts(elementLayers().map(({chunk, def}) => ({def, ids: elementsOf(chunk).flatMap(idsOf), on: true})));
}

// the volumes marked as one thing: their layer, their ids, what they are called; null when none is, or when the date,
// the mode or the phase does not show them
function markedPart() {
  const all = state.view3d ? state.view3d.marked : [];
  if (!all.length) return null;
  const index = state.view3d.models.findIndex((m) => m.volumes && m.volumes.get(all[0].id) === all[0]);
  const {def, chunk} = state.models[index];
  if (!shown(chunk)) return null;
  const there = new Set(elementsOf(chunk));
  const items = all.filter((v) => there.has(v.data));
  if (!items.length) return null;
  const ids = items.map((v) => v.id);
  const v = items[0].data;
  const piece = ids.length === 1 && idsOf(v).length > 1 ? `, ${word('part')} ${idsOf(v).indexOf(ids[0]) + 1}` : '';
  return {def, chunk, ids, name: nameOf(v, state.language) + piece};
}

// the ids of the elements of ``chunk`` in view that can be hidden, but for those of ``part``
function othersOf(part, chunk, def) {
  const surveyed = surveyedIds(chunk);
  return elementsOf(chunk).flatMap(idsOf)
    .filter((id) => !surveyed.has(id) && (def !== part.def || !part.ids.includes(id)));
}

// only the elements marked, of those the mode and the phase show
function onlyPart(part) {
  hideParts(elementLayers().flatMap(({chunk, def}) => {
    const others = othersOf(part, chunk, def);
    return [{def, ids: others, on: false}, ...(def === part.def ? [{def, ids: part.ids, on: true}] : [])];
  }));
}

// Hide (Show) and Only this for the elements marked; for a unit that the survey shows Hide is off (``why``: and the
// reason is written), and without anything else to hide there is neither
function partButtons(part, why = false) {
  const box = el('div', null, 'buttons part-buttons');
  const surveyed = surveyedIds(part.chunk);
  const inSurvey = part.ids.every((id) => surveyed.has(id));
  const note = inSurvey && why ? [el('p', word('inSurvey'), 'note')] : [];
  if (inSurvey && !elementLayers().some(({chunk, def}) => othersOf(part, chunk, def).length)) {
    box.append(...note);
    return box;
  }
  const off = !inSurvey && part.ids.every((id) => hiddenOf(part.def).has(id));
  const hide = el('button', word(off ? 'show' : 'hide'));
  hide.type = 'button';
  hide.dataset.part = 'hide';
  hide.disabled = inSurvey;
  if (inSurvey) hide.title = word('inSurvey');
  hide.addEventListener('click', () => hideParts([{def: part.def, ids: part.ids, on: off}]));
  const only = el('button', word('onlyThis'));
  only.type = 'button';
  only.dataset.part = 'only';
  only.addEventListener('click', () => onlyPart(part));
  box.append(hide, only, ...note);
  return box;
}

// how many elements are hidden, and the way back; null when none is
function hiddenLine() {
  let count = 0;
  for (const {chunk, def} of elementLayers()) {
    const surveyed = surveyedIds(chunk);
    count += countHidden(elementsOf(chunk).filter((v) => !surveyed.has(idsOf(v)[0])), hiddenOf(def));
  }
  if (!count) return null;
  const line = el('div', null, 'part-hidden');
  const all = el('button', word('showAll'));
  all.type = 'button';
  all.dataset.part = 'all';
  all.addEventListener('click', showAllParts);
  line.append(el('span', `${count} ${word(count === 1 ? 'hiddenOne' : 'hiddenMany')}`), all);
  return line;
}

// what is hidden, for who does not see it: one node that stays in the page, its text changed only when it changes
function sayHidden() {
  if (!state.said) {
    state.said = el('div', null, 'only-said');
    state.said.id = 'parts-said';
    state.said.setAttribute('role', 'status');
    document.body.append(state.said);
  }
  const line = hiddenLine();
  const text = line ? line.firstElementChild.textContent : '';
  if (state.said.textContent !== text) state.said.textContent = text;
}

// the boxes of the list, the buttons of the element marked and what is hidden, as they are now
function paintParts() {
  for (const paint of state.partPaints) paint();
  const part = markedPart();
  const focus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.part : null;
  const within = (box) => box && box.contains(document.activeElement);
  const places = [];
  const info = $('info').querySelector('.part-buttons');
  if (info) places.push([info, part ? partButtons(part, true) : el('div', null, 'buttons part-buttons')]);
  sayHidden();
  for (const [old, made] of places) {
    const had = within(old);
    old.replaceWith(made);
    const next = had && focus && made.querySelector(`[data-part="${focus}"]`);
    if (next) next.focus();
  }
  for (const [tab, bar] of Object.entries(state.bars)) paintBar(tab, bar, tab === '3d' ? part : null);
}

// The bar over the plan, the model or a section (``tab``): what is selected, with the button that brings to its
// attachments (and, of an element of the model, those that hide it), then what is hidden in 3D.
function paintBar(tab, bar, part) {
  const had = bar.contains(document.activeElement);
  const focus = had ? document.activeElement.dataset.part : null;
  const about = state.last && state.last.tab === tab ? selectedRecord() : null;
  const count = about ? attachmentsOf(about.media, readOf(state.media, about.chunk)).length : 0;
  const row = el('div', null, 'part-marked');
  if (part || count) {
    const text = part ? part.name : about.record.title;
    const name = el('strong', text);
    name.title = text; // cut on a narrow screen
    const buttons = part ? partButtons(part) : el('div', null, 'buttons part-buttons');
    if (count) {
      const open = el('button', `${word('attachments')} (${count})`);
      open.type = 'button';
      open.dataset.part = 'attachments';
      open.addEventListener('click', toAttachments);
      buttons.prepend(open);
    }
    row.append(name, buttons);
  }
  bar.replaceChildren(...[(part || count) && row, tab === '3d' && hiddenLine()].filter(Boolean));
  bar.hidden = !bar.childElementCount;
  if (had) { // the button pressed, or what is left
    const next = bar.querySelector(`[data-part="${focus}"]`) || bar.querySelector('button') || bar.parentElement;
    next.focus();
  }
}

// a bar (see paintBar) over the view ``box`` of the tab ``tab``
function addBar(tab, box) {
  const bar = el('div', null, 'part-bar');
  bar.hidden = true;
  box.append(bar);
  state.bars[tab] = bar;
}

// the panel moved so that ``node`` is at its top
function bring(node) {
  const side = $('side');
  if (node) side.scrollTop += node.getBoundingClientRect().top - side.getBoundingClientRect().top - 6;
}

// the attachments of the record shown brought into view, the focus on their heading
function toAttachments() {
  const heading = document.querySelector('#info .attachments h4');
  if (!heading) return;
  heading.tabIndex = -1;
  heading.focus({preventScroll: true});
  bring(heading);
}

// what was picked shown in the panel, its record brought to the top of it
function showPicked() {
  showInfo();
  bring(document.querySelector('#info .also-here') || document.querySelector('#info .record')
    || document.querySelector('#info h3'));
}

// the element ``v`` (its ids ``ids``: all, or one piece) chosen in the list: marked, its record in the panel
async function choosePart(model, index, v, ids) {
  const n = newPick();
  state.view3d.mark(index, ids);
  await showPart(n, model, v, {});
}

// what the panel says of the element ``v`` of ``model`` clicked (``at``: where) or chosen
async function showPart(n, model, v, at) {
  const properties = propertiesOf(v);
  if (!properties.record) properties.label = nameOf(v, state.language); // else its record says it
  const features = [{properties, fields: null, def: model.def, chunk: model.chunk}];
  await loadRecordsOf(features);
  if (n !== state.pick) return; // a later pick: its volume is the one marked
  if (v.record) document.documentElement.dataset.highlight = v.record;
  else delete document.documentElement.dataset.highlight;
  state.last = {...at, features, tab: '3d', model: model.chunk.label};
  if (at.x === undefined) showInfo(); // chosen in the list: it stays where it is
  else showPicked();
}

const FEW = 8; // elements: more are folded at first

// The list of the elements of the volumes layer ``model``, made again by itself when the mode or the phase changes
function elementList(box, model, index) {
  const def = model.def;
  const loaded = state.view3d ? state.view3d.models[index] : null;
  if (loaded && loaded.failed) { // its files could not be read: the view goes on without them
    box.append(el('p', word('volumesFailed'), 'note'));
    return;
  }
  const head = el('label', null, 'layer');
  head.dataset.layer = def.id;
  // what the survey shows is never hidden here, but shown with the others
  const change = (ids, on) => {
    const surveyed = surveyedIds(model.chunk);
    hideParts([{def, on, ids: on ? ids : ids.filter((id) => !surveyed.has(id))}]);
  };
  const whole = check(true, (on) => change(elementsOf(model.chunk).flatMap(idsOf), on));
  const name = el('span');
  const total = el('span', null, 'count');
  head.append(whole, name, total);
  const list = el('div', null, 'parts');
  const hint = el('p', word('inSurveyMany'), 'note in-survey');
  hint.id = `in-survey-${index}`;
  box.append(head, hint, list);
  const fill = () => {
    const elements = loaded ? elementsOf(model.chunk) : [];
    const tree = treeOf(elements, def.groups, {language: state.language, word});
    let mine = [];
    const level = (parent) => {
      const ul = el('ul');
      parent.append(ul);
      return ul;
    };
    // a row: its box, its name (a button: folds a group, chooses an element), what it has under it
    const row = (ul, ids, text, {key, attribute, colour, count, under, choose}) => {
      const li = el('li');
      li.dataset[attribute] = key;
      const line = el('div', null, 'part');
      const label = el('label', null, 'part-check');
      const box_ = check(true, (on) => change(ids, on));
      box_.setAttribute('aria-label', text);
      label.append(box_);
      line.append(label);
      li.append(line);
      ul.append(li);
      const fold = `${def.url}|${attribute}|${key}`;
      const button = el('button', null, 'part-name');
      button.type = 'button';
      if (colour) {
        const swatch = el('span', null, 'swatch');
        swatch.style.background = colourOf(colour, '#888');
        button.append(swatch);
      }
      button.append(el('span', text));
      line.append(button);
      let folder = null;
      if (under) {
        folder = choose ? el('button', null, 'part-fold') : button;
        folder.type = 'button';
        folder.classList.add('folds');
        if (choose) folder.setAttribute('aria-label', `${text}: ${count}`);
        folder.append(el('span', count, 'count'));
        if (choose) line.append(folder);
        let inner = null;
        const open = (on) => {
          folder.setAttribute('aria-expanded', String(on));
          if (inner) inner.remove();
          inner = null;
          if (on) {
            inner = level(li);
            under(inner);
          }
        };
        folder.addEventListener('click', () => {
          const on = folder.getAttribute('aria-expanded') !== 'true';
          state.partFolds.set(fold, on);
          open(on);
          paintParts();
        });
        open(state.partFolds.get(fold) ?? (!choose && elements.length <= FEW));
      }
      if (choose) button.addEventListener('click', choose);
      mine.push({li, line, box: box_, ids, button: choose ? button : null});
    };
    const element = (ul, v, colour) => {
      const ids = idsOf(v);
      row(ul, ids, nameOf(v, state.language), {key: v.key, attribute: 'volume', colour,
        choose: () => choosePart(model, index, v, ids),
        count: `${ids.length} ${word('parts')}`,
        under: ids.length < 2 ? null : (inner) => ids.forEach((id, k) => {
          const size = Number.isFinite(v.parts[k].area_m2) ? ` · ${number(v.parts[k].area_m2, 0)} m²` : '';
          row(inner, [id], `${word('part')} ${k + 1}${size}`, {key: id, attribute: 'piece',
            choose: () => choosePart(model, index, v, [id])});
        })});
    };
    const group = (ul, g, above = null) => { // ``above``: the colour said at the head of the group it is in
      const one = new Set(g.elements.map((v) => v.colour));
      const same = one.size === 1 && (g.elements.length > 1 || (def.groups && def.groups.length));
      const colour = same && g.elements[0].colour !== above ? g.elements[0].colour : null;
      const covered = same ? g.elements[0].colour : above;
      const own = (v) => (v.colour === covered ? null : v.colour); // one colour of all: once, at the head
      const inside = (inner) => {
        for (const family of g.groups) group(inner, family, covered);
        for (const v of g.groups.length ? g.rest : g.elements) element(inner, v, own(v));
      };
      if (!g.title) {
        inside(ul);
        return;
      }
      row(ul, g.elements.flatMap(idsOf), g.title, {key: g.id, attribute: 'group', under: inside,
        colour, count: g.elements.length});
    };
    const paint = () => {
      const hidden = hiddenOf(def);
      const marked = new Set(state.view3d ? state.view3d.marked.filter((v) => loaded && loaded.volumes.get(v.id) === v)
        .map((v) => v.id) : []);
      const surveyed = surveyedIds(model.chunk);
      hint.hidden = !elements.some((v) => surveyed.has(idsOf(v)[0]));
      const state3 = (input, ids) => { // ticked, not ticked, or some of each; gives whether all are hidden
        const off = ids.filter((id) => hidden.has(id) && !surveyed.has(id)).length;
        input.checked = off === 0;
        input.indeterminate = off > 0 && off < ids.length;
        input.disabled = ids.length > 0 && ids.every((id) => surveyed.has(id)); // the survey shows them, whatever is asked
        if (input.disabled) input.setAttribute('aria-describedby', hint.id);
        else input.removeAttribute('aria-describedby');
        return off > 0 && off === ids.length;
      };
      state3(whole, elements.flatMap(idsOf));
      mine = mine.filter(({li}) => li.isConnected); // those of a group folded again are gone
      for (const {line, box: input, ids, button} of mine) {
        line.classList.toggle('off', state3(input, ids));
        if (!button) continue;
        const on = marked.size > 0 && marked.size === ids.length && ids.every((id) => marked.has(id));
        line.classList.toggle('on', on);
        button.setAttribute('aria-pressed', String(on));
      }
    };
    const was = fill.paint;
    state.partPaints = state.partPaints.filter((p) => p !== was);
    fill.paint = paint;
    state.partPaints.push(paint);
    // a site of measured units has their volumes; with hypotheses, each is its volume and its look
    const guessed = volumesOfChunk(model.chunk).some((v) => v.virtual === true);
    name.textContent = guessed ? word('elements') : title(def.title);
    total.textContent = elements.length || '';
    list.replaceChildren();
    if (elements.length) {
      const top = level(list);
      for (const g of tree) group(top, g);
    }
    paint();
  };
  state.partLists.push(fill);
  fill();
}

function sectionList(box) {
  const items = state.sections.filter((s) => shown(s.chunk));
  if (!items.length) {
    box.append(el('p', word('noSections'), 'note'));
    return;
  }
  const several = shownChunks().length > 1;
  let last = null;
  for (const item of items) {
    if (several && last !== item.chunk) box.append(el('h3', item.chunk.label));
    last = item.chunk;
    const button = el('button', item.section.name, 'section-item');
    button.type = 'button';
    button.title = item.section.kind === 'section' ? word('section') : word('elevation');
    button.dataset.section = item.section.id;
    if (state.section === item) button.classList.add('on');
    button.addEventListener('click', () => openSection(item));
    box.append(button);
  }
  const current = state.section;
  if (!current || !shown(current.chunk)) return;
  if (current.drawing) groupRows(box, current.section.drawing, current.drawing);
  for (const extra of current.extra || []) { // the layers plugins put on this elevation
    const row = el('label', null, 'layer');
    row.dataset.layer = extra.def.id;
    row.append(check(extra.def.visible !== false, (on) => {
      extra.def.visible = on;
      extra.layer.setVisible(on);
    }));
    const swatch = el('span', null, 'swatch');
    swatch.style.background = colourOf(extra.def.colour, '#888');
    row.append(swatch, el('span', title(extra.def.title)));
    if (extra.def.count && !extra.def.groups) row.append(el('span', extra.def.count, 'count'));
    box.append(row);
    groupRows(box, extra.def, extra.layer);
  }
  const tools = el('div', null, 'buttons');
  if (current.section.trace) {
    const toPlan = el('button', word('showOnPlan'));
    toPlan.type = 'button';
    toPlan.id = 'show-on-plan';
    toPlan.addEventListener('click', () => showOnPlan(current));
    tools.append(toPlan);
  }
  if (current.section.svg) {
    const link = el('a', word('drawingSvg'), 'download');
    link.href = current.section.svg;
    link.target = '_blank';
    link.rel = 'noopener';
    tools.append(link);
  }
  box.append(tools);
}

// the looks of a layer of the plan (see applyLook)
function entryLook(entry) {
  return {key: entry.def.url, layer: entry.layer, def: entry.def, vector: entry.layer instanceof ol.layer.Vector,
    colour: colourOf(entry.def.colour, '#ffb000')};
}

function layerList() {
  if (unsaved) saveLooks(); // a slider dragged when the list is made again (language, date, 3D view read)
  const box = $('layers');
  box.replaceChildren();
  state.swatches = [];
  state.partLists = [];
  state.partPaints = [];
  if (state.tab === '3d') {
    modelList(box);
    return;
  }
  if (state.tab === 'sections') {
    sectionList(box);
    return;
  }
  if (state.tab.startsWith('x:')) return;
  reconSwitches(box);
  if (state.recon && state.recon.plan.length) { // an element hidden in 3D has no picture here either
    const place = el('div');
    box.append(place);
    state.partPaints.push(() => {
      const had = place.contains(document.activeElement);
      place.replaceChildren(...[hiddenLine()].filter(Boolean));
      const next = had && (place.querySelector('button') || box.querySelector('input:checked, input, button'));
      if (next) next.focus(); // the button pressed, or the first thing of the list
    });
  }
  const several = shownChunks().length > 1;
  for (const chunk of state.site.chunks) {
    if (!shown(chunk)) continue;
    if (several) box.append(el('h3', chunk.label));
    for (const entry of state.entries.filter((e) => e.chunk === chunk)) {
      const row = el('label', null, 'layer');
      row.dataset.layer = entry.def.id;
      row.append(check(entry.def.visible !== false, (on) => {
        entry.def.visible = on;
        entry.layer.setVisible(entryShown(entry));
      }));
      if (entry.def.colour) row.append(swatchOf(entry.def.url, null, entry.def.colour));
      row.append(el('span', title(entry.def.title)));
      if (entry.loading) { // its drawings on their way
        entry.mark = el('span', word('loading'), 'loading');
        row.append(entry.mark);
      }
      if (entry.def.count && !entry.def.groups) row.append(el('span', entry.def.count, 'count'));
      lookLine(box, row, entryLook(entry), title(entry.def.title));
      groupRows(box, entry.def, entry.layer, true);
      legendRows(box, entry.def);
    }
    paintSwatches();
  }
}

function fieldName(key, fields) {
  const known = (fields || {})[key] || (state.site.fields || {})[key];
  return known ? title(known) : key;
}

function rows(table, pairs) {
  for (const [name, value] of pairs) {
    const tr = el('tr');
    tr.append(el('td', name), el('td', value));
    table.append(tr);
  }
}

// ---------------------------------------------------------------------------------------------- records
// The records of the units of ``chunk`` (its records.json, read once), or null when it has none.
async function loadRecords(chunk) {
  if (!chunk || !chunk.records || !chunk.records.url) return null;
  if (!state.records.has(chunk.id)) {
    state.records.set(chunk.id, fetch(chunk.records.url).then((answer) => {
      if (!answer.ok) throw new Error(`${chunk.records.url}: HTTP ${answer.status}`);
      return answer.json();
    }).catch((error) => {
      console.error(error);
      return {};
    }).then((records) => {
      for (const record of Object.values(records)) {
        if (record && typeof record.title === 'string') record.title = spelt(record.title);
      }
      state.records.set(chunk.id, records);
      return records;
    }));
  }
  return state.records.get(chunk.id);
}

// The type of a virtual unit at the start of ``text`` as PyArchInit writes it: the sites built before wrote the titles
// of the records in capitals, and the drawings not.
function spelt(text) {
  return text.replace(/^(ser)?usv([sn])(?= )/i, (_, ser, kind) => `${ser ? 'ser' : ''}USV${kind.toLowerCase()}`);
}

// the records already read of ``chunk`` (null while they are being read, or when it has none)
function recordsOf(chunk) {
  const records = chunk ? state.records.get(chunk.id) : null;
  return records && !(records instanceof Promise) ? records : null;
}

// A JSON file of ``chunk`` read once into ``cache`` (by the id of the chunk): its value, ``fallback`` when it cannot
// be read (said in the console), null when the chunk has none (``entry`` without an address).
function readOnce(cache, chunk, entry, pick, fallback) {
  if (!chunk || !entry || typeof entry.url !== 'string') return Promise.resolve(null);
  if (!cache.has(chunk.id)) {
    cache.set(chunk.id, fetch(entry.url).then((answer) => {
      if (!answer.ok) throw new Error(`${entry.url}: HTTP ${answer.status}`);
      return answer.json();
    }).then(pick).catch((error) => {
      console.error(error);
      return fallback;
    }).then((value) => {
      cache.set(chunk.id, value);
      return value;
    }));
  }
  return cache.get(chunk.id);
}

// the paradata graph of ``chunk`` (its paradata.json: nodes, edges, rests_on), or null when it has none
function loadParadata(chunk) {
  // what cannot be read as a node (no object) or as an edge (no two keys) is left aside: the rest is drawn
  const object = (value) => value && typeof value === 'object' && !Array.isArray(value);
  return readOnce(state.paradata, chunk, chunk && chunk.paradata, (graph) => ({
    nodes: Object.fromEntries(Object.entries(object(graph) && object(graph.nodes) ? graph.nodes : {})
      .filter(([key, node]) => key && object(node))
      .map(([key, node]) => [key, typeof node.label === 'string' ? {...node, label: spelt(node.label)} : node])),
    edges: (Array.isArray(graph && graph.edges) ? graph.edges : [])
      .filter((e) => Array.isArray(e) && typeof e[0] === 'string' && typeof e[1] === 'string'),
    rests_on: object(graph) && object(graph.rests_on) ? graph.rests_on : {},
  }), {nodes: {}, edges: [], rests_on: {}});
}

// the attachments of ``chunk`` (the ``media`` of its media.json, by number), or null when it has none
function loadMedia(chunk) {
  return readOnce(state.media, chunk, chunk && chunk.media,
    (block) => (block && block.media && typeof block.media === 'object' ? block.media : {}), {});
}

// what ``cache`` holds of ``chunk`` once read (null while it is being read, or when there is nothing)
function readOf(cache, chunk) {
  const value = chunk ? cache.get(chunk.id) : null;
  return value && !(value instanceof Promise) ? value : null;
}

async function loadRecordsOf(features) {
  const chunks = [...new Set(features.map((f) => f.chunk).filter(Boolean))];
  await Promise.all(chunks.flatMap((c) => [loadRecords(c), loadParadata(c), loadMedia(c)]));
}

// The address of a published attachment: at the data store of the site like the other data (an attachment is never
// kept on the page's own host, site_publish.stays_on_pages).
function mediaUrl(path) {
  return dataUrl(path);
}

// the tiles of the attachments ``keys`` of a record; its pictures and videos open large over the page
function attachmentTiles(chunk, keys) {
  const items = attachmentsOf(keys, readOf(state.media, chunk));
  const options = {word, url: mediaUrl, number};
  return attachmentsBlock(items, {...options, onOpen: (k, opener) => {
    const seen = items.filter(([, item]) => ['image', 'video'].includes(kindOf(item)));
    openViewer(seen, seen.findIndex(([key]) => key === k), {...options, opener});
  }});
}

// the node of the paradata of ``chunk`` that is the record ``key``, or null
function vertexOf(chunk, key) {
  const graph = readOf(state.paradata, chunk);
  return (graph && graph.nodes[key]) || null;
}

// the keys of the attachments of the record ``key`` of ``chunk``
function mediaOf(chunk, key) {
  const record = (recordsOf(chunk) || {})[key];
  const vertex = vertexOf(chunk, key);
  return record && Array.isArray(record.media) ? record.media : (vertex && vertex.media) || [];
}

// the record the panel shows: {chunk, key, record, media}, or null
function selectedRecord() {
  const last = state.last;
  if (!last) return null;
  const top = last.selected ? null : topThing(last);
  const [chunk, key] = last.selected ? [last.selected.chunk, last.selected.key]
    : [top && top.chunk, top && top.properties.record];
  const record = key ? (recordsOf(chunk) || {})[key] : null;
  return record ? {chunk, key, record, media: mediaOf(chunk, key)} : null;
}

// The relations of the record ``key``, those toward its sources (a property, a document) with the key of their record:
// PyArchInit keeps the code alone, the paradata say which record it is (only a node linked to this one, one for a code).
function relationsOf(chunk, key, record) {
  const graph = readOf(state.paradata, chunk);
  const same = (text) => String(text).trim().toLowerCase();
  return (record.relations || []).map((relation) => {
    const [kind, us, area, to] = relation;
    // only these are links of the paradata: another relation names a unit, whatever document has its number
    if (to || !us || !graph || !['>>', '<<'].includes(kind)) return relation;
    const [here, there] = kind === '>>' ? [0, 1] : [1, 0];
    const linked = graph.edges.filter((e) => e[here] === key).map((e) => e[there]);
    const found = [...new Set(linked)].filter((k) => graph.nodes[k] && graph.nodes[k].record
      && same(String(graph.nodes[k].label || '').replace(/^\S*\s/, '')) === same(us)); // the label without its type
    return found.length === 1 ? [kind, us, area, graph.nodes[found[0]].record] : relation;
  });
}

function recordOf(chunk, key) {
  const block = recordsOf(chunk);
  const record = block && key ? block[key] : null;
  if (!record) return el('p', word('noRecord'), 'note');
  const node = recordBlock({...record, relations: relationsOf(chunk, key, record)}, {
    title: (name) => title((state.site.record_groups || {})[name]) || name,
    fieldName: (column) => fieldName(column, null),
    word,
    onRelation: (other) => selectRecord(chunk, other),
    attachments: attachmentTiles(chunk, mediaOf(chunk, key)),
  });
  node.setAttribute('aria-label', word('record'));
  const graph = readOf(state.paradata, chunk);
  const vertex = vertexOf(chunk, key);
  if (vertex && vertex.kind === 'hypothesis') {
    // the units it rests on: its relations toward a published unit (the first column of the wide graph)
    const units = (record.relations || []).map((r) => r[3]).filter((k) => typeof k === 'string');
    const label = (k) => (graph.nodes[k] ? graph.nodes[k].label : k);
    const card = paradataCard(key, graph, {
      label,
      detail: (k) => { // what its title says after its name
        const name = ((block[(graph.nodes[k] || {}).record] || {}).title || '');
        return name.startsWith(`${label(k)} - `) ? name.slice(label(k).length + 3) : '';
      },
      word,
      units,
      onNode: (k) => {
        const other = graph.nodes[k] && graph.nodes[k].record;
        if (other) {
          selectRecord(chunk, other).then((done) => {
            if (done) focusRecord();
          });
        }
      },
    });
    if (card) node.append(el('h4', word('paradata')), card);
  }
  if (vertex && vertex.kind === 'document') {
    const resting = restingOn(key, graph).filter((k) => graph.nodes[k].record);
    if (resting.length) {
      node.append(el('h4', word('restingOn')));
      const list = el('ul', null, 'relations resting');
      for (const k of resting) {
        const button = el('button', graph.nodes[k].label || k);
        button.type = 'button';
        button.dataset.record = graph.nodes[k].record;
        button.addEventListener('click', () => selectRecord(chunk, graph.nodes[k].record));
        const item = el('li');
        item.append(button);
        list.append(item);
      }
      node.append(list);
    }
  }
  return node;
}

// The unit ``key`` of ``chunk`` selected: on the plan its polygons drawn over it and in view, in the 3D view its
// volume marked; the panel shows its record.
// the polygons of the unit ``key`` of ``chunk`` drawn over the plan and in view (none when its units are not read yet:
// readVectors marks them when they come)
function markUnits(chunk, key) {
  state.highlight.getSource().clear();
  const units = state.entries.filter((e) => e.chunk === chunk && e.def.id === 'units');
  const found = units.flatMap((e) => e.layer.getSource().getFeatures()).filter((f) => f.get('record') === key);
  for (const feature of found) state.highlight.getSource().addFeature(feature.clone());
  if (found.length) {
    state.map.getView().fit(state.highlight.getSource().getExtent(), {padding: [80, 80, 80, 80], maxZoom: 22});
  }
}

async function selectRecord(chunk, key) {
  const n = newPick();
  await Promise.all([loadRecords(chunk), loadParadata(chunk), loadMedia(chunk)]);
  if (n !== state.pick) return false;
  mark3d(chunk, key); // the 3D view follows the plan and the relations, opened or not
  if (state.tab === 'plan') markUnits(chunk, key);
  document.documentElement.dataset.highlight = key;
  state.last = {tab: state.tab, features: [], selected: {chunk, key}};
  showPicked();
  return true;
}

// the focus on the heading of the record shown (a node of the paradata chosen: the panel was made again under it)
function focusRecord() {
  const heading = document.querySelector('#info .record h3');
  if (!heading) return;
  heading.tabIndex = -1;
  heading.focus({preventScroll: true});
}

// What was found at a point that has something to say (a unit, a hypothesis, anything with a record), the topmost
// first, each once; the panel shows one of them (``last.top``), the others by a button.
function thingsOf(last) {
  const things = (last.features || []).filter((f) => f.properties.record || f.properties.virtual === true
    || (f.def && (f.def.id === 'units' || f.def.id === 'volumes')));
  return things.filter((f, i) => !f.properties.record
    || things.findIndex((o) => o.chunk === f.chunk && o.properties.record === f.properties.record) === i);
}

function topThing(last) {
  const things = thingsOf(last);
  return things[last.top || 0] || things[0] || null;
}

// a thing (see thingsOf) marked: on the plan its outline, in 3D its element
function markThing(thing) {
  const key = thing && thing.properties.record;
  mark3d(key ? thing.chunk : null, key || null);
  state.highlight.getSource().clear();
  delete document.documentElement.dataset.highlight;
  if (!key) return;
  document.documentElement.dataset.highlight = key;
  if (state.tab === 'plan' && thing.shape) state.highlight.getSource().addFeature(new ol.Feature(thing.shape));
}

// the others at the same point, a button each
function alsoHere(last) {
  const top = topThing(last);
  const others = thingsOf(last).filter((f) => f !== top);
  if (!others.length) return null;
  const line = el('div', null, 'also-here');
  line.append(el('span', word('alsoHere')));
  for (const thing of others) {
    const record = (recordsOf(thing.chunk) || {})[thing.properties.record];
    const name = text(thing.properties.label || '') || (record && record.title) || word('record');
    const button = el('button', name);
    button.type = 'button';
    button.addEventListener('click', () => {
      newPick();
      last.top = thingsOf(last).indexOf(thing);
      if (last.tab === 'plan') markThing(thing);
      showPicked();
      const again = document.querySelector('#info .also-here button');
      if (again) again.focus({preventScroll: true});
    });
    line.append(button);
  }
  return line;
}

function showInfo() {
  fillInfo();
  for (const [tab, bar] of Object.entries(state.bars)) paintBar(tab, bar, tab === '3d' ? markedPart() : null);
}

function fillInfo() {
  const box = $('info');
  box.replaceChildren();
  const last = state.last;
  if (!last || last.tab !== state.tab) {
    const hints = {'3d': 'hint3d', sections: 'hintSection'};
    box.append(el('p', word(hints[state.tab] || 'hint'), 'note'));
    return;
  }
  const part = last.tab === '3d' ? markedPart() : null; // the element it is about: hidden or shown alone from here too
  if (last.selected) {
    if (part) box.append(partButtons(part, true));
    box.append(recordOf(last.selected.chunk, last.selected.key));
    return;
  }
  const table = el('table');
  if (last.tab === 'sections') {
    rows(table, [[word('u'), number(last.x)], [last.heights ? word('height') : word('v'), number(last.y)]]);
  } else if (last.x !== undefined) { // an element chosen in the list has no point
    rows(table, [[word('x'), number(last.x)], [word('y'), number(last.y)],
      [word('height'), last.height === null ? word('noHeight') : number(last.height)]]);
  }
  box.append(table);
  if (last.model && state.site.chunks.length > 1) box.append(el('p', `${word('model')}: ${last.model}`, 'note'));
  if (part && last.features.length) box.append(partButtons(part, true));
  const things = thingsOf(last);
  const top = topThing(last);
  const also = alsoHere(last);
  if (also) box.append(also);
  for (const feature of [top, ...last.features.filter((f) => !things.includes(f))]) {
    if (!feature || (feature !== top && feature.properties.record)) continue; // the same record, drawn twice
    const {properties, fields, chunk, def} = feature;
    // of the drawing, not for reading (``virtual``: a reconstructive hypothesis, said in a note; ``approximate``: the
    // volume of a unit is an estimate, said beside the number and in a note - an attribute so named of anything else
    // is shown as it is)
    const {label, colour, kind, section, record, virtual, fill_opacity: fillOpacity, ...others} = properties;
    const about = others.approximate === true && def && def.id === 'volumes';
    if (about) delete others.approximate;
    const known = record && (recordsOf(chunk) || {})[record];
    const notes = [virtual === true && el('p', word('hypothesis'), 'note'), about && el('p', word('approximate'), 'note')]
      .filter(Boolean);
    // with a record, only what it does not say and the site has a name for: not the columns of the drawing
    const names = {...(fields || {}), ...(state.site.fields || {})};
    const list = el('table');
    rows(list, Object.entries(others).filter(([, v]) => v !== null && v !== '')
      .filter(([k]) => !known || (names[k] && !['us', 'area', 'sito', 'tipo'].includes(k)))
      .map(([k, v]) => [fieldName(k, fields), about && k === 'volume_m3' ? `${word('about')} ${text(v)}` : text(v)]));
    if (known) { // under the title of the record
      const block = recordOf(chunk, record);
      block.querySelector('h3').after(...notes, list);
      box.append(block);
      continue;
    }
    box.append(el('h3', (label ? text(label) : '') || others.layer || ''), ...notes, list);
    if (record) box.append(recordOf(chunk, record));
    else if (virtual === true && chunk && chunk.records) { // a hypothesis drawn here, no row of it in PyArchInit
      box.append(el('p', word('notInPyArchInit'), 'note'));
    } else if (chunk && chunk.records && def && (def.id === 'units' || def.id === 'volumes')) {
      box.append(el('p', word('noRecord'), 'note'));
    }
  }
}

// The licence of the site (from PyArchInit's site-level paradata) and its authors: the name of the licence a link only
// to an address of the rule below (secure, a host, a plain path), else text.
const LICENCE_URL = /^https:\/\/[A-Za-z0-9.-]+(\/[^\s"'<>]*)?$/;
function licenceLine(site) {
  const licence = site.licence && typeof site.licence === 'object' ? site.licence : null;
  if (!licence) return null;
  const url = typeof licence.url === 'string' ? licence.url : '';
  const name = (typeof licence.spdx === 'string' && licence.spdx) || url;
  if (!name) return null;
  const line = el('p', `${word('licence')}: `, 'licence');
  if (LICENCE_URL.test(url)) {
    const link = el('a', name);
    link.href = url;
    link.rel = 'noopener';
    link.target = '_blank';
    line.append(link);
  } else {
    line.append(document.createTextNode(name));
  }
  const authors = Array.isArray(site.authors) ? site.authors.filter((a) => typeof a === 'string' && a) : [];
  if (authors.length) line.append(document.createTextNode(` · ${authors.join(', ')}`));
  return line;
}

function showWords() {
  const site = state.site;
  const extra = state.tab.startsWith('x:');
  document.documentElement.lang = state.language;
  $('description').textContent = site.description || '';
  $('layers-title').textContent = word(state.tab === 'sections' ? 'sections' : 'layers');
  $('measure-title').textContent = word('measure');
  $('info-title').textContent = word('info');
  $('distance').textContent = word('distance');
  $('area').textContent = word('area');
  $('stop').textContent = word('stop');
  $('clear').textContent = word('clear');
  $('fit').textContent = word(state.tab === '3d' ? 'home' : 'fit');
  $('fit').hidden = extra;
  $('measure-box').hidden = extra;
  $('info-box').hidden = extra;
  $('tab-plan').textContent = word('plan');
  $('tab-3d').textContent = word('model3d');
  $('tab-sections').textContent = word('sections');
  for (const x of state.extras) {
    if (x.button) x.button.textContent = title(x.title);
  }
  for (const entry of state.entries) { // labels given in both languages: drawn again in this one
    if (entry.layer instanceof ol.layer.Vector) entry.layer.changed();
  }
  $('language').textContent = word('language');
  if ($('home')) {
    $('home').textContent = word('firstPage');
    $('home').href = state.language === (site.languages || [])[0] ? 'index.html' : `${state.language}.html`;
  }
  const foot = $('foot');
  foot.replaceChildren(el('p', site.frame === 'local' ? word('local') : `${word('crs')}: ${site.crs || ''}`));
  const generator = site.generator || {};
  const libraries = state.models.length ? 'OpenLayers · three.js · 3DTilesRendererJS' : 'OpenLayers';
  const licence = licenceLine(site);
  if (licence) foot.append(licence);
  foot.append(el('p', `${word('made')} ${generator.name || ''} ${generator.version || ''} · ${libraries}`));
  dateBar();
  layerList();
  showNotice();
  showInfo();
  if (state.tab === '3d') showMeasure3d(state.result3d);
  else if (!state.draw) $('measure-out').textContent = '';
  paintParts();
}

// ---------------------------------------------------------------------------------------------- reading
async function heightAt(x, y) {
  for (const {chunk, cog} of state.dems) {
    if (!shown(chunk)) continue;
    const value = await cog.valueAt(x, y);
    if (value !== null) return value;
  }
  return null;
}

function featuresAt(map, pixel, skip) {
  const found = [];
  map.forEachFeatureAtPixel(pixel, (feature, layer) => {
    if (!layer || skip.includes(layer) || layer.getOpacity() === 0) return; // a layer made invisible
    const {geometry, ...properties} = feature.getProperties();
    const extras = state.section && state.tab === 'sections' ? state.section.extra || [] : [];
    const entry = state.entries.find((e) => e.layer === layer) || extras.find((e) => e.layer === layer);
    if (entry && inClearGroup(entry.def, feature)) return; // a group made invisible
    const onSection = state.tab === 'sections' && state.section; // the map of the sections shows one chunk
    const chunk = entry && entry.chunk ? entry.chunk : onSection ? state.section.chunk : null;
    found.push({properties, fields: entry ? entry.def.fields : null, layer, def: entry ? entry.def : null, chunk,
      shape: geometry || null});
  }, {hitTolerance: 5});
  return found;
}

async function clicked(event) {
  if (state.draw) return;
  const n = newPick();
  state.highlight.getSource().clear(); // a unit selected before is no longer
  delete document.documentElement.dataset.highlight;
  const [x, y] = event.coordinate;
  const features = featuresAt(state.map, event.pixel, [state.sketch, state.highlight,
    ...(state.recon && state.recon.outline ? [state.recon.outline] : [])]);
  const trace = features.find((f) => f.def && f.def.id === 'sections' && f.properties.section !== undefined);
  if (trace) { // the trace of a section: the section opens
    const item = state.sections.find((s) => s.section.id === String(trace.properties.section));
    if (item) {
      state.section = item;
      await setTab('sections');
      return;
    }
  }
  let height = null;
  try {
    height = await heightAt(x, y);
  } catch (error) {
    console.error(error);
  }
  // in the footprint of the looks shown: the hypotheses painted there, the last drawn (the topmost) first, then the
  // drawings, whose outlines lie over them and let them be seen
  const hits = state.recon ? state.recon.plan.filter((item) => item.layer.getVisible()
    && item.shape.intersectsCoordinate([x, y])).reverse() : [];
  const painted = hits.map(({chunk, look, shape}) => {
    const volume = (state.recon.volumes.get(chunk.id) || []).find((v) => v && v.key === look.key) || {};
    const properties = {label: volume.label || look.key, us: volume.us, area: volume.area, tipo: volume.tipo,
      volume_m3: volume.volume_m3, virtual: true};
    if (look.record) properties.record = look.record;
    return {properties, fields: null, def: volumesDef(chunk), chunk, shape};
  });
  features.unshift(...painted);
  await loadRecordsOf(features);
  if (n !== state.pick) return;
  state.last = {x, y, height, features, tab: 'plan'};
  const top = topThing(state.last);
  markThing(top);
  if (top) showPicked();
  else showInfo();
}

// ---------------------------------------------------------------------------------------------- measuring
function measured(geometry) {
  if (geometry.getType() === 'Polygon') {
    const ring = new ol.geom.LineString(geometry.getLinearRing(0).getCoordinates());
    return `${word('surface')}: ${number(geometry.getArea(), 2)} m² · ${word('perimeter')}: ` +
      `${number(ring.getLength(), 2)} m`;
  }
  return `${word('length')}: ${number(geometry.getLength(), 3)} m`;
}

function measure(type) {
  endMeasure();
  if (state.tab === '3d') {
    if (!state.view3d) return;
    state.view3d.measure(type === 'Polygon' ? 'area' : 'distance');
    state.result3d = null;
    $(type === 'Polygon' ? 'area' : 'distance').classList.add('on');
    $('stop').hidden = false;
    $('measure-out').textContent = word('measureHint3d');
    return;
  }
  const onSection = state.tab === 'sections';
  const map = onSection ? state.sectionMap : state.map;
  const sketch = onSection ? state.sectionSketch : state.sketch;
  if (!map || !sketch) return;
  sketch.getSource().clear();
  const draw = new ol.interaction.Draw({source: sketch.getSource(), type});
  draw.on('drawstart', (event) => {
    sketch.getSource().clear();
    event.feature.getGeometry().on('change', (change) => {
      $('measure-out').textContent = measured(change.target);
    });
  });
  draw.on('drawend', (event) => {
    $('measure-out').textContent = measured(event.feature.getGeometry());
  });
  map.addInteraction(draw);
  state.draw = draw;
  state.drawMap = map;
  $(type === 'Polygon' ? 'area' : 'distance').classList.add('on');
  $('stop').hidden = false;
  $('measure-out').textContent = word(onSection ? 'measureHintSection' : 'measureHint');
}

function endMeasure() {
  if (state.draw && state.drawMap) state.drawMap.removeInteraction(state.draw);
  state.draw = null;
  state.drawMap = null;
  if (state.view3d && state.view3d.mode) state.result3d = state.view3d.finish();
  $('distance').classList.remove('on');
  $('area').classList.remove('on');
  $('stop').hidden = true;
}

// Esc: the measure in progress is dropped, on the plan and on a section as on the model
function cancelMeasure() {
  if (state.draw) state.draw.abortDrawing();
  if (state.view3d && state.view3d.mode) {
    state.view3d.clear();
    state.result3d = null;
  }
  endMeasure();
  $('measure-out').textContent = '';
}

function clearMeasure() {
  cancelMeasure();
  if (state.sketch) state.sketch.getSource().clear();
  if (state.sectionSketch) state.sectionSketch.getSource().clear();
  if (state.view3d) state.view3d.clear();
  state.result3d = null;
}

// ---------------------------------------------------------------------------------------------- the model
function showMeasure3d(result) {
  const out = $('measure-out');
  if (!result || result.points < 2) {
    out.textContent = state.view3d && state.view3d.mode ? word('measureHint3d') : '';
    return;
  }
  const sign = (v) => (v > 0 ? '+' : '') + number(v, 3);
  const lines = result.kind === 'area' && result.area !== undefined
    ? [`${word('area3d')}: ${number(result.area, 2)} m²`, `${word('planArea')}: ${number(result.planArea, 2)} m²`,
      `${word('perimeter')}: ${number(result.length, 2)} m`]
    : [`${word('length3d')}: ${number(result.length, 3)} m`, `${word('planLength')}: ${number(result.plan, 3)} m`,
      `${word('rise')}: ${sign(result.rise)} m`];
  out.textContent = lines.join('\n');
}

async function openModel() {
  if (state.view3d) return state.view3d;
  if (!state.opening) {
    for (const model of state.models) { // the looks of a chunk, their files at the data store of the site
      if (model.def.type === 'volumes') model.hidden = hiddenOf(model.def); // as this viewer left them
      if (model.def.type !== 'looks') continue;
      model.looks = ((state.recon && state.recon.data.get(model.chunk.id)) || [])
        .map((look) => ({key: look.key, url: dataUrl(look.model), group: look.group, record: look.record}));
    }
    state.opening = import('./view3d.js').then(({createView}) => createView($('view3d'), state.models));
  }
  const view = await state.opening;
  view.onPick = async (point) => {
    const n = newPick();
    const at = {x: point.x, y: point.y, height: point.z};
    if (point.feature) { // an element: its fields, its record
      await showPart(n, state.models.find((m) => m.chunk === point.chunk && m.def.type === 'volumes'), point.volume.data, at);
      return;
    }
    delete document.documentElement.dataset.highlight;
    state.last = {...at, features: [], tab: '3d', model: point.chunk.label};
    showInfo();
  };
  view.onMeasure = (result, ended) => {
    state.result3d = result;
    if (ended) endMeasure();
    showMeasure3d(result);
  };
  state.view3d = view;
  addBar('3d', $('view3d'));
  view.onMark = paintParts;
  view.onSurvey = paintParts;
  if (state.recon) {
    view.setMode(state.recon.mode);
    view.setVolumesOnly(state.recon.volumesOnly);
    view.setPhase(state.recon.phase);
  }
  state.models.forEach((model, index) => { // the opacity this viewer left
    const look = state.looks.get(model.def.url);
    if (look && look.opacity !== undefined && view.setOpacity) view.setOpacity(index, look.opacity);
  });
  state.models.forEach(({def}, index) => { // the elements read: what this viewer left hidden of them
    if (def.type === 'volumes') view.setHidden(index, hiddenOf(def));
  });
  applyVisibility();
  if (state.tab === '3d') layerList(); // the elements, read with the view
  paintParts();
  return view;
}

// ---------------------------------------------------------------------------------------------- the sections
async function sectionPick(event) {
  if (state.draw || !state.section) return;
  const [u, v] = event.coordinate;
  const features = featuresAt(state.sectionMap, event.pixel, [state.sectionSketch]);
  const n = newPick();
  await loadRecordsOf(features);
  if (n !== state.pick) return;
  state.last = {x: u, y: v, heights: state.section.section.heights, features, tab: 'sections'};
  if (topThing(state.last)) showPicked();
  else showInfo();
}

// ``item`` ({chunk, section}) on the map of the sections; ``keep``: the same place of the frame stays in view
async function openSection(item, keep = false) {
  endMeasure();
  const previous = state.sectionMap ? state.sectionMap.getView() : null;
  state.section = item;
  document.documentElement.dataset.section = '';
  const sec = item.section;
  const ext = sec.extent;
  const projection = new ol.proj.Projection({code: `PPG:SEZ:${sec.id}`, units: 'm', extent: ext});
  const layers = [];
  item.drawing = null;
  if (sec.ortho) {
    const cog = await raster(item.chunk, {url: sec.ortho.url, title: sec.name});
    if (cog) layers.push(pictureLayer({visible: true}, projection, cog));
  }
  if (sec.drawing) {
    item.drawing = await vectorLayer({url: sec.drawing.url, groups: sec.drawing.groups, id: 'section'}, projection);
    layers.push(item.drawing);
  }
  item.extra = item.extra || [];
  const kept = new Map(item.extra.map((x) => [x.def.id, x.def.visible]));
  item.extra = [];
  for (const def of sec.layers || []) { // what plugins put on it, in the same (u, v)
    try {
      if (kept.has(def.id)) def.visible = kept.get(def.id);
      const layer = await vectorLayer(def, projection);
      item.extra.push({def, layer});
      layers.push(layer);
    } catch (error) {
      console.error(error);
    }
  }
  state.sectionSketch = sketchLayer();
  layers.push(state.sectionSketch);
  const pad = Math.max(ext[2] - ext[0], ext[3] - ext[1], 0.1);
  const view = new ol.View({
    projection, center: [(ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2],
    extent: [ext[0] - pad, ext[1] - pad, ext[2] + pad, ext[3] + pad],
    resolution: pad / 256, minResolution: 0.0002, maxResolution: Math.max(pad / 128, 0.001),
  });
  if (!state.sectionMap) {
    state.sectionMap = new ol.Map({
      target: 'section-map', layers,
      controls: ol.control.defaults.defaults({attribution: false, rotate: false})
        .extend([new ol.control.ScaleLine({units: 'metric'})]),
      view,
    });
    state.sectionMap.on('singleclick', sectionPick);
    addBar('sections', $('section-map'));
  } else {
    state.sectionMap.setLayers(layers);
    state.sectionMap.setView(view);
  }
  state.sectionMap.updateSize();
  if (keep && previous && previous.getCenter()) {
    view.setCenter(previous.getCenter());
    view.setResolution(previous.getResolution());
  } else {
    view.fit(ext, {padding: [24, 24, 24, 24]});
  }
  $('section-title').textContent = `${sec.name} · ${sec.kind === 'section' ? word('section') : word('elevation')}`
    + (sec.heights ? ` · ${word('vHeight')}` : '');
  state.sectionMap.once('rendercomplete', () => {
    document.documentElement.dataset.section = sec.id;
  });
  state.sectionMap.render();
  if (state.tab === 'sections') {
    state.last = null;
    showWords();
  }
}

// the trace of ``item`` on the plan, drawn over it and in view
async function showOnPlan(item) {
  await setTab('plan');
  const feature = new ol.format.GeoJSON().readFeature({type: 'Feature', geometry: item.section.trace, properties: {}});
  state.highlight.getSource().clear();
  state.highlight.getSource().addFeature(feature);
  state.map.getView().fit(feature.getGeometry().getExtent(), {padding: [80, 80, 80, 80]});
  document.documentElement.dataset.highlight = item.section.id;
}

// ---------------------------------------------------------------------------------------------- the plugins
// The address of a picture of the data written relative to the page (``data/...``, as the tables of the plugins write
// them): under ``data_base`` when the published copy of the site keeps its binary data on another host (an R2
// bucket: its pictures are there with the rasters), else as written. ``data_base`` is taken by the rule the
// publisher writes it with (site_publish.DATA_URL: https, a host, a port, a plain path), or the loopback address of
// a publication staged on this computer to check it.
const DATA_BASE = /^(https:\/\/[A-Za-z0-9.-]+|http:\/\/(127\.0\.0\.1|localhost))(:\d+)?(\/[A-Za-z0-9._~%\/-]*)?$/;
function dataUrl(path) {
  const base = state.site.data_base;
  const host = typeof base === 'string' && DATA_BASE.test(base);
  return host && path.startsWith('data/') ? `${base.replace(/\/+$/, '')}/${path}` : path;
}

async function showExtra(key) {
  const extra = state.extras.find((x) => x.key === key);
  const box = $('extra');
  box.replaceChildren();
  document.documentElement.dataset.extra = '';
  if (!extra) return;
  const {showPage, showTable} = await import('./extras.js');
  const several = shownChunks().length > 1;
  for (const {chunk, entry} of extra.entries) {
    if (!shown(chunk)) continue;
    const part = el('section', null, 'extra-part');
    part.append(el('h2', several ? `${title(entry.title)} · ${chunk.label}` : title(entry.title)));
    try {
      if (entry.kind === 'table') await showTable(part, entry, title, text, dataUrl);
      else await showPage(part, {...entry, url: isWords(entry.url) ? title(entry.url) : entry.url});
    } catch (error) {
      console.error(error);
      part.append(el('p', `${word('failed')} (${error.message})`, 'failed'));
    }
    box.append(part);
  }
  if (!box.children.length) box.append(el('p', word('nothingThisDate'), 'note'));
  document.documentElement.dataset.extra = key;
}

// ---------------------------------------------------------------------------------------------- the tabs
async function setTab(name) {
  if (name === state.tab) return;
  endMeasure();
  state.tab = name;
  const tabs = [['plan', $('tab-plan')], ['3d', $('tab-3d')], ['sections', $('tab-sections')],
    ...state.extras.map((x) => [`x:${x.key}`, x.button])];
  for (const [key, button] of tabs) {
    if (!button) continue;
    button.classList.toggle('on', key === name);
    button.setAttribute('aria-selected', String(key === name));
  }
  $('map').hidden = name !== 'plan';
  $('view3d').hidden = name !== '3d';
  $('sections').hidden = name !== 'sections';
  $('extra').hidden = !name.startsWith('x:');
  if (state.view3d) state.view3d.active = name === '3d';
  if (name === 'plan') {
    showWords();
    state.map.updateSize();
    return;
  }
  if (name === 'sections') {
    showWords();
    const wanted = state.section && shown(state.section.chunk) ? state.section
      : state.sections.find((s) => shown(s.chunk));
    if (wanted) await openSection(wanted);
    return;
  }
  if (name.startsWith('x:')) {
    showWords();
    await showExtra(name.slice(2));
    return;
  }
  showWords();
  try {
    const view = await openModel();
    view.active = state.tab === '3d';
    document.documentElement.dataset.model = 'ready';
  } catch (error) {
    console.error(error);
    document.documentElement.dataset.model = 'error';
    $('view3d').replaceChildren(el('p', `${word('failed3d')} (${error.message})`, 'failed'));
  }
}

// ---------------------------------------------------------------------------------------------- start
function union(boxes) {
  return [Math.min(...boxes.map((b) => b[0])), Math.min(...boxes.map((b) => b[1])),
    Math.max(...boxes.map((b) => b[2])), Math.max(...boxes.map((b) => b[3]))];
}

// What the address asks (``?view=3d&lang=en``: the links of the page that presents the site); anything else is ignored.
const asked = new URLSearchParams(window.location.search);

// the view to open on: the one asked when the site has it, else the plan, else what there is
function firstView() {
  const onPlan = state.entries.length || state.dems.length;
  const has = {plan: onPlan, '3d': state.models.length, sections: state.sections.length};
  const view = asked.get('view') === 'looks' ? '3d' : asked.get('view');
  return [view, 'plan', '3d', 'sections'].find((x) => Object.hasOwn(has, x) && has[x]) || 'plan';
}

// The date to start on (an index of the timeline): the latest one, or the latest whose chunks have the view asked.
function firstEpoch(site) {
  const solid = ['tiles', 'points', 'volumes', 'looks'];
  const some = (chunk, test) => (chunk.layers || []).some((x) => test(x.type));
  const tests = {
    plan: (chunk) => some(chunk, (type) => !solid.includes(type)),
    '3d': (chunk) => some(chunk, (type) => solid.includes(type)),
    looks: (chunk) => some(chunk, (type) => type === 'looks'),
    sections: (chunk) => (chunk.sections || []).length > 0,
  };
  const latest = site.timeline.length - 1;
  const view = asked.get('view');
  for (const name of view === 'looks' ? ['looks', '3d'] : [view]) {
    if (!Object.hasOwn(tests, name)) break;
    for (let index = latest; index >= 0; index -= 1) {
      const ids = site.timeline[index].chunks;
      if (site.chunks.some((chunk) => ids.includes(chunk.id) && tests[name](chunk))) return index;
    }
  }
  return latest;
}

// the way back to the page that presents the site (``page`` of site.json), in the language shown
function homeLink(site) {
  if (!site.page || site.page.enabled !== true) return;
  const link = el('a');
  link.id = 'home';
  document.querySelector('header').prepend(link);
}

function firstLanguage(site) {
  const offered = (site.languages || ['it']).filter((x) => WORDS[x]);
  let kept = null;
  try {
    kept = window.localStorage.getItem('ppg-site-language');
  } catch (error) { /* no storage: the language of the browser */ }
  const wanted = [asked.get('lang'), kept, (navigator.language || '').slice(0, 2)];
  return wanted.find((x) => offered.includes(x)) || offered[0] || 'it';
}

// the sections of the chunks and the tabs of the plugins (one tab for an id of a plugin, over the chunks)
function collect(site) {
  for (const chunk of site.chunks) {
    for (const section of chunk.sections || []) state.sections.push({chunk, section});
    for (const entry of chunk.plugins || []) {
      if (entry.kind !== 'table' && entry.kind !== 'html') continue;
      const key = `${entry.plugin}:${entry.id}`;
      let extra = state.extras.find((x) => x.key === key);
      if (!extra) {
        extra = {key, title: entry.title, entries: [], button: null};
        state.extras.push(extra);
      }
      extra.entries.push({chunk, entry});
    }
  }
}

async function start() {
  const answer = await fetch('site.json');
  if (!answer.ok) throw new Error(`site.json: HTTP ${answer.status}`);
  const site = await answer.json();
  if (site.format !== 'ppg-site') throw new Error('site.json: not a site of this program');
  state.site = site;
  state.language = firstLanguage(site);
  if (site.timeline && site.timeline.length > 1) {
    state.epoch = firstEpoch(site);
    document.documentElement.dataset.epoch = String(state.epoch);
  }
  document.title = site.title || document.title;
  $('title').textContent = site.title || '';
  homeLink(site);
  collect(site);
  loadLooks(site);
  window.addEventListener('pagehide', () => {
    if (unsaved) saveLooks();
  });

  const extent = union(site.chunks.map((c) => c.extent));
  const projection = new ol.proj.Projection({code: 'PPG:PLAN', units: 'm', extent});
  const order = {ortho: 0, hillshade: 1, units: 2, drawings: 3, sections: 4};
  const layers = [];
  // the heads of the rasters read all at once (each a request or two); the drawings after the plan is shown
  const wanted = [];
  const looksLayers = [];
  for (const chunk of site.chunks) {
    for (const def of [...chunk.layers].sort((a, b) => (order[a.id] ?? 9) - (order[b.id] ?? 9))) {
      if (def.type === 'tiles' || def.type === 'points' || def.type === 'volumes') { // in the 3D tab
        state.models.push({chunk, def});
        continue;
      }
      if (def.type === 'looks') { // the reconstructions: in the 3D tab and on the plan
        looksLayers.push({chunk, def});
        state.models.push({chunk, def});
        continue;
      }
      const cog = def.type === 'vector' ? null : raster(chunk, def);
      if (cog) cog.catch(() => {}); // its failure is met where it is awaited, below (not as unhandled)
      wanted.push({chunk, def, cog});
    }
  }
  for (const {chunk, def, cog: opening} of wanted) {
    const cog = await opening;
    if (def.type !== 'vector' && !cog) continue; // left out: the notice names it
    if (def.type === 'heights') {
      state.dems.push({chunk, cog});
      continue;
    }
    const layer = def.type === 'image' ? pictureLayer(def, projection, cog) : vectorOf(def);
    layer.setVisible(def.visible !== false && shown(chunk));
    layer.setOpacity((state.looks.get(def.url) || {}).opacity ?? 1); // as this viewer left it
    state.entries.push({chunk, def, layer, loading: def.type === 'vector'});
    layers.push(layer);
  }
  state.recon = reconOf(site, looksLayers);
  // the rasters left out in the order of the layers (their heads were read together, each answered when it came)
  const rank = new Map(wanted.map((w, i) => [w.def, i]));
  state.left.sort((a, b) => rank.get(a.def) - rank.get(b.def));
  // pictures under the drawings, whatever the chunk
  layers.sort((a, b) => (a instanceof ol.layer.Vector) - (b instanceof ol.layer.Vector));
  state.sketch = sketchLayer();
  state.highlight = new ol.layer.Vector({source: new ol.source.Vector(), style: new ol.style.Style({
    stroke: new ol.style.Stroke({color: '#ffde00', width: 5}),
  })});
  const pad = Math.max(extent[2] - extent[0], extent[3] - extent[1]);
  state.map = new ol.Map({
    target: 'map',
    layers: [...layers, state.highlight, state.sketch],
    controls: ol.control.defaults.defaults({attribution: false}).extend([new ol.control.ScaleLine({units: 'metric'})]),
    view: new ol.View({
      projection, center: [(extent[0] + extent[2]) / 2, (extent[1] + extent[3]) / 2],
      extent: [extent[0] - pad, extent[1] - pad, extent[2] + pad, extent[3] + pad],
      resolution: pad / 256, minResolution: 0.0002, maxResolution: Math.max(pad / 128, 0.001),
    }),
  });
  // on the survey of the chunks shown: what their rasters cover, without the stray patches when the plan opens
  // (``survey``), all of it with the button (``surveyed``); not a drawing far larger, in ``extent``, which can still be
  // reached. Chunks of drawings alone, or a site built before: their extent
  const fit = (all) => {
    const chunks = shownChunks().length ? shownChunks() : site.chunks;
    const surveys = chunks.map((c) => (all && c.surveyed) || c.survey).filter(Boolean);
    state.map.getView().fit(union(surveys.length ? surveys : chunks.map((c) => c.extent)), {padding: [24, 24, 24, 24]});
  };
  fit(false);
  state.map.on('singleclick', clicked);
  addBar('plan', $('map'));
  if (state.recon) await readReconstructions(projection);
  $('fit').addEventListener('click', () => {
    if (state.tab === '3d' && state.view3d) state.view3d.home();
    else if (state.tab === 'sections' && state.section && state.sectionMap) {
      state.sectionMap.getView().fit(state.section.section.extent, {padding: [24, 24, 24, 24]});
    } else fit(true);
  });
  $('distance').addEventListener('click', () => measure('LineString'));
  $('area').addEventListener('click', () => measure('Polygon'));
  $('stop').addEventListener('click', () => {
    endMeasure();
    if (state.tab === '3d') showMeasure3d(state.result3d);
  });
  $('clear').addEventListener('click', clearMeasure);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') cancelMeasure();
  });
  $('tab-3d').hidden = !state.models.length;
  $('tab-sections').hidden = !state.sections.length;
  for (const extra of state.extras) {
    const button = el('button', null, 'tab');
    button.type = 'button';
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-selected', 'false');
    button.dataset.tab = `x:${extra.key}`;
    button.addEventListener('click', () => setTab(`x:${extra.key}`));
    $('tabs').append(button);
    extra.button = button;
  }
  if (state.models.length || state.sections.length || state.extras.length) {
    $('tabs').hidden = false;
    $('tab-plan').addEventListener('click', () => setTab('plan'));
    $('tab-3d').addEventListener('click', () => setTab('3d'));
    $('tab-sections').addEventListener('click', () => setTab('sections'));
  }
  const languages = (site.languages || []).filter((x) => WORDS[x]);
  if (languages.length > 1) {
    $('language').hidden = false;
    $('language').addEventListener('click', () => {
      state.language = languages[(languages.indexOf(state.language) + 1) % languages.length];
      try {
        window.localStorage.setItem('ppg-site-language', state.language);
      } catch (error) { /* not kept: asked again the next time */ }
      showWords();
      if (state.tab === 'sections' && state.section) openSection(state.section, true);
      if (state.tab.startsWith('x:')) showExtra(state.tab.slice(2));
    });
  }
  showWords();
  window.ppgSite = {map: state.map, site, state, heightAt, measured, setTab, openModel, openSection, setEpoch,
    showOnPlan, selectRecord, dataUrl, showInfo, loadParadata, loadMedia, setMode, setPhase};
  const nothingOnPlan = !state.entries.length && !state.dems.length;
  const view = firstView();
  const opened = setTab(view).catch((error) => console.error(error)); // the plan, open already: nothing to do
  if (nothingOnPlan && view !== 'plan') { // a survey without a plan opens on what it has
    await opened;
    document.documentElement.dataset.state = 'ready';
    return;
  }
  // the plan is usable now; the page is ready (``data-state``) when its drawings are read too and drawn
  document.documentElement.dataset.state = 'shown';
  await Promise.all([readVectors(projection), opened]);
  if (state.tab !== 'plan') { // the plan hidden (another tab chosen meanwhile) renders nothing to wait for
    document.documentElement.dataset.state = 'ready';
    return;
  }
  state.map.once('rendercomplete', () => {
    document.documentElement.dataset.state = 'ready';
  });
  state.map.render();
}

start().catch((error) => {
  console.error(error);
  document.documentElement.dataset.state = 'error';
  const box = $('map');
  box.replaceChildren(el('p', `${word('failed')} (${error.message})`, 'failed'));
});
