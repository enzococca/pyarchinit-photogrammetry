// The paradata of a reconstructive hypothesis. In the side panel an outline that starts from the hypothesis: its
// properties and documents, under each the combiners, the extractors and the documents it comes from, so that no link is
// to be followed by eye in a narrow space. Opened wide, the small graph drawn in SVG, in columns - the units it rests on
// (its relations), the hypothesis, its properties, the combiners, the extractors, the documents (and the units an
// extractor reads); a link that skips a column has a lane of its own under the boxes of that column. Each node is a
// button that opens its record; a node with no record (a unit the site does not publish) is plain text. A node whose
// record has attachments says how many. Every label is a text node, never markup; no library.

import {dialogOver} from './dialog.js';

// The namespace of SVG elements: a name, never fetched (the one such string the test of the viewer allows).
const SVG = 'http://www.w3.org/2000/svg';

// the edges walked from a hypothesis toward its sources: those of ``rests_on`` (io/site_paradata.py)
const WALKED = new Set(['has_documentation', 'has_property', 'has_data_provenance', 'combines', 'extracted_from']);
const COLUMNS = ['units', 'hypothesis', 'property', 'combiner', 'extractor', 'document'];
const MAX_NODES = 30; // a column with more collapses to its count
const NODE_W = 150;
const NODE_H = 36;
const GAP_X = 36;
const GAP_Y = 10;
const LANE = 9; // between the links that pass under a column
const HEAD = 20;
const CHARS = 21; // the characters of a label shown in its box (the whole label in its tooltip and its name)
const CLIP = 'M8 4v6a2 2 0 0 1-4 0V3.5a1.3 1.3 0 0 1 2.6 0V9.5'; // a paper clip, 10 x 13

function svg(tag, attributes) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes || {})) node.setAttribute(name, String(value));
  return node;
}

function short(text, chars) {
  return text.length > chars ? `${text.slice(0, chars - 1)}…` : text;
}

// The keys of the hypotheses that rest on the document ``docKey`` (worked out when the site was built).
export function restingOn(docKey, graph) {
  const list = graph && graph.rests_on ? graph.rests_on[docKey] : null;
  return Array.isArray(list) ? list.filter((k) => typeof k === 'string' && graph.nodes && graph.nodes[k]) : [];
}

// The column of each node of the card of ``key``: the hypothesis, the units given (``units``, the keys of its
// relations), then every node reached by the walked edges; a unit or hypothesis reached is a source (last column)
// and is never a way through.
function columnsOf(key, graph, units) {
  const nodes = graph.nodes || {};
  const column = new Map([[key, 'hypothesis']]);
  for (const unit of units || []) {
    if (nodes[unit] && !column.has(unit)) column.set(unit, 'units');
  }
  const out = new Map();
  for (const [from, to, type] of graph.edges || []) {
    if (!WALKED.has(type) || !nodes[to]) continue;
    if (!out.has(from)) out.set(from, []);
    out.get(from).push(to);
  }
  const edges = [];
  const queue = [key];
  const seen = new Set([key]);
  while (queue.length) {
    const from = queue.shift();
    for (const to of out.get(from) || []) {
      edges.push([from, to]);
      if (seen.has(to)) continue;
      seen.add(to);
      const kind = nodes[to].kind;
      if (column.has(to)) continue;
      if (kind === 'unit' || kind === 'hypothesis') {
        column.set(to, 'document'); // a source read, not walked through
        continue;
      }
      column.set(to, COLUMNS.includes(kind) ? kind : 'document');
      queue.push(to);
    }
  }
  for (const unit of units || []) {
    if (column.get(unit) === 'units') edges.push([unit, key]);
  }
  return {column, edges};
}

// the attachments of the record of the node ``k``
function attached(graph, k) {
  const node = (graph.nodes || {})[k];
  return node && Array.isArray(node.media) ? node.media.length : 0;
}

// The outline of the node ``key``: a list of what it comes from, each with its own list. A node met again is named
// without what is under it (it is above already).
function outline(key, graph, edges, {label, detail, word, onNode}) {
  const under = new Map();
  for (const [from, to] of edges) {
    if (!under.has(from)) under.set(from, []);
    if (!under.get(from).includes(to)) under.get(from).push(to);
  }
  const rank = (k) => COLUMNS.indexOf((graph.nodes[k] || {}).kind);
  const seen = new Set([key]);
  const branch = (from) => {
    const list = document.createElement('ul');
    for (const k of [...(under.get(from) || [])].sort((a, b) => rank(a) - rank(b))) {
      const node = graph.nodes[k] || {};
      const item = document.createElement('li');
      const box = document.createElement(node.record ? 'button' : 'span');
      box.className = `source ${node.kind || ''}`;
      box.dataset.key = k;
      const name = document.createElement('span');
      name.className = 'source-name';
      name.textContent = String(label(k) || k);
      const count = attached(graph, k);
      if (count) name.append(clip(count, word));
      box.append(name);
      const more = detail ? detail(k) : '';
      if (more) {
        const text = document.createElement('span');
        text.className = 'source-detail';
        text.textContent = more;
        box.append(text);
      }
      if (node.record) {
        box.type = 'button';
        box.addEventListener('click', () => onNode(k));
      }
      item.append(box);
      if (under.has(k)) {
        if (seen.has(k)) {
          const note = document.createElement('span');
          note.className = 'source-again';
          note.textContent = word('seenAbove');
          item.append(note);
        } else {
          seen.add(k);
          item.append(branch(k));
        }
      }
      list.append(item);
    }
    return list;
  };
  const list = branch(key);
  list.classList.add('sources');
  return list;
}

// the mark of a node with attachments: a paper clip and how many
function clip(count, word) {
  const mark = document.createElement('span');
  mark.className = 'clip';
  mark.setAttribute('role', 'img');
  mark.setAttribute('aria-label', `${count} ${word(count === 1 ? 'attachmentOne' : 'attachmentMany')}`);
  const drawing = svg('svg', {width: 10, height: 13, viewBox: '0 0 10 13', 'aria-hidden': 'true'});
  drawing.append(svg('path', {d: CLIP}));
  mark.append(drawing, document.createTextNode(String(count)));
  return mark;
}

// The graph in a dialog over the page: closed by its button, by Esc, by a press outside, or by a node chosen (then
// ``onNode``).
function openWide(key, graph, options, opener) {
  const box = dialogOver({label: options.word('paradata'), opener, closeWord: options.word('close')});
  const head = document.createElement('div');
  head.className = 'dialog-head';
  const name = document.createElement('h3');
  name.textContent = String(options.label(key) || key);
  head.append(name, box.close);
  const drawn = document.createElement('div');
  drawn.className = 'paradata';
  drawn.append(drawing(key, graph, {...options, onNode: (k) => {
    box.shut(false);
    options.onNode(k);
  }}));
  box.dialog.append(head, drawn);
  box.show();
}

// ``graph``: paradata.json of the chunk; ``key`` the node of the hypothesis; ``label(key)`` the name of a node,
// ``detail(key)`` what its record says it is, ``word(key)`` a word of the page, ``onNode(key)`` called by a node with a
// record; ``units`` the keys of the units the hypothesis is related to (from its record), drawn in the wide graph.
// Null when nothing is known of where the hypothesis comes from.
export function paradataCard(key, graph, {label, detail, word, onNode, units = []}) {
  const {edges} = columnsOf(key, graph || {}, []);
  if (!edges.length) return null;
  const box = document.createElement('div');
  box.className = 'paradata';
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'wide';
  button.textContent = word('openWide');
  button.addEventListener('click', () => openWide(key, graph, {label, word, onNode, units}, button));
  box.append(button, outline(key, graph, edges, {label, detail, word, onNode}));
  return box;
}

// The keys of each column in an order that keeps the links short: each node by the mean place of those before it
// (but the hypothesis ``key``, which is before them all).
function ordered(used, edges, key) {
  const at = new Map();
  for (const [, keys] of used) {
    const weight = new Map(keys.map((k, i) => {
      const before = edges.filter(([from, to]) => to === k && from !== key && at.has(from)).map(([from]) => at.get(from));
      return [k, before.length ? before.reduce((a, b) => a + b, 0) / before.length : i];
    }));
    keys.sort((a, b) => weight.get(a) - weight.get(b));
    keys.forEach((k, i) => at.set(k, i));
  }
}

function drawing(key, graph, {label, word, onNode, units}) {
  const nodes = graph.nodes || {};
  const {column, edges} = columnsOf(key, graph, units);
  const heads = {property: word('kind_property'), combiner: word('kind_combiner'),
    extractor: word('kind_extractor'), document: word('kind_document')};
  const used = COLUMNS.map((c) => [c, [...column].filter(([, col]) => col === c).map(([k]) => k)])
    .filter(([, keys]) => keys.length);
  ordered(used, edges, key);
  const left = (i) => 1 + i * (NODE_W + GAP_X);
  const place = new Map(); // key -> [column, y] of the middle of its box
  used.forEach(([, keys], i) => keys.forEach((k, j) => {
    place.set(k, [i, HEAD + (keys.length > MAX_NODES ? 0 : j) * (NODE_H + GAP_Y) + NODE_H / 2]);
  }));
  const bottom = used.map(([, keys]) => HEAD + (keys.length > MAX_NODES ? 1 : keys.length) * (NODE_H + GAP_Y));
  const width = used.length * (NODE_W + GAP_X) - GAP_X + 2;
  const lines = svg('g', {class: 'edges'});
  const drawn = new Set();
  for (const [from, to] of edges) {
    const ends = [place.get(from), place.get(to)];
    if (!ends[0] || !ends[1] || ends[0][0] === ends[1][0]) continue;
    const [a, b] = ends[0][0] < ends[1][0] ? ends : [ends[1], ends[0]];
    const id = `${a}|${b}`;
    if (drawn.has(id)) continue;
    drawn.add(id);
    let [x, y] = [left(a[0]) + NODE_W, a[1]];
    let d = `M${x} ${y}`;
    const curve = (nx, ny) => {
      d += ` C${(x + nx) / 2} ${y} ${(x + nx) / 2} ${ny} ${nx} ${ny}`;
      [x, y] = [nx, ny];
    };
    for (let i = a[0] + 1; i < b[0]; i += 1) { // a column between: along a lane of its own, under its boxes
      const lane = bottom[i];
      bottom[i] += LANE;
      curve(left(i), lane);
      x = left(i) + NODE_W;
      d += ` H${x}`;
    }
    curve(left(b[0]), b[1]);
    const path = svg('path', {d});
    path.dataset.edge = `${from} ${to}`;
    lines.append(path);
  }
  const height = Math.max(...bottom) + 2;
  const out = svg('svg', {width, height, viewBox: `0 0 ${width} ${height}`, role: 'group'});
  out.setAttribute('aria-label', word('paradata'));
  out.append(lines);
  used.forEach(([name, keys], i) => {
    const x = left(i);
    if (heads[name]) {
      const head = svg('text', {x: x + NODE_W / 2, y: 12, class: 'head', 'text-anchor': 'middle'});
      head.textContent = heads[name];
      out.append(head);
    }
    if (keys.length > MAX_NODES) { // collapsed: one box with the count, no button
      const g = svg('g', {class: 'node count'});
      g.append(svg('rect', {x, y: HEAD, width: NODE_W, height: NODE_H, rx: 4}));
      const t = svg('text', {x: x + NODE_W / 2, y: HEAD + NODE_H / 2 + 4, 'text-anchor': 'middle'});
      t.textContent = String(keys.length);
      g.append(t);
      out.append(g);
      return;
    }
    for (const k of keys) {
      const y = place.get(k)[1] - NODE_H / 2;
      const text = String(label(k) || (nodes[k] && nodes[k].label) || k);
      const count = attached(graph, k);
      const said = count ? `${text}, ${count} ${word(count === 1 ? 'attachmentOne' : 'attachmentMany')}` : text;
      const g = svg('g', {class: `node ${nodes[k] ? nodes[k].kind : ''}${k === key ? ' this' : ''}`});
      g.dataset.key = k;
      const tip = svg('title');
      tip.textContent = said;
      g.append(tip, svg('rect', {x, y, width: NODE_W, height: NODE_H, rx: 4}));
      const t = svg('text', {x: x + 8, y: y + NODE_H / 2 + 4});
      t.textContent = short(text, count ? CHARS - 4 : CHARS);
      g.append(t);
      if (count) {
        const mark = svg('g', {class: 'clip', transform: `translate(${x + NODE_W - 30} ${y + NODE_H / 2 - 7})`});
        const number = svg('text', {x: 12, y: 11});
        number.textContent = String(count);
        mark.append(svg('path', {d: CLIP}), number);
        g.append(mark);
      }
      if (nodes[k] && nodes[k].record) {
        g.setAttribute('role', 'button');
        g.setAttribute('tabindex', '0');
        g.setAttribute('aria-label', said);
        g.addEventListener('click', () => onNode(k));
        g.addEventListener('keydown', (event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            onNode(k);
          }
        });
      }
      out.append(g);
    }
  });
  return out;
}
