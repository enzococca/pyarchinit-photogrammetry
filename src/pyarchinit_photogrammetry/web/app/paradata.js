// The card of a reconstructive hypothesis: the small graph of its paradata drawn in SVG, in columns - the units it
// rests on (its relations), the hypothesis, its properties, the combiners, the extractors, the documents (and the
// units an extractor reads). Each node is a button that opens its record; a node with no record (a unit the site
// does not publish) is drawn as plain text. Every label is a text node, never markup; no library.

// The namespace of SVG elements, asked of the browser's own HTML parser (a constant tag, no data in it).
const SVG = new DOMParser().parseFromString('<svg></svg>', 'text/html').body.firstChild.namespaceURI;

// the edges walked from a hypothesis toward its sources: those of ``rests_on`` (io/site_paradata.py)
const WALKED = new Set(['has_documentation', 'has_property', 'has_data_provenance', 'combines', 'extracted_from']);
const COLUMNS = ['units', 'hypothesis', 'property', 'combiner', 'extractor', 'document'];
const MAX_NODES = 30; // a column with more collapses to its count
const NODE_W = 104;
const NODE_H = 26;
const GAP_X = 28;
const GAP_Y = 8;
const HEAD = 18;
const CHARS = 15; // the characters of a label shown in its box (the whole label in its tooltip and its name)

function svg(tag, attributes) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes || {})) node.setAttribute(name, String(value));
  return node;
}

function short(text) {
  return text.length > CHARS ? `${text.slice(0, CHARS - 1)}…` : text;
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

// ``graph``: paradata.json of the chunk; ``key`` the node of the hypothesis; ``label(key)`` the name of a node,
// ``word(key)`` a word of the page, ``onNode(key)`` called by a node with a record; ``units`` the keys of the units
// the hypothesis is related to (from its record).
export function paradataCard(key, graph, {label, word, onNode, units = []}) {
  const nodes = (graph && graph.nodes) || {};
  const {column, edges} = columnsOf(key, graph || {}, units);
  const heads = {property: word('kind_property'), combiner: word('kind_combiner'),
    extractor: word('kind_extractor'), document: word('kind_document')};
  const used = COLUMNS.map((c) => [c, [...column].filter(([, col]) => col === c).map(([k]) => k)])
    .filter(([, keys]) => keys.length);
  const place = new Map(); // key -> [x, y] of the middle of its box
  const tallest = Math.max(1, ...used.map(([, keys]) => (keys.length > MAX_NODES ? 1 : keys.length)));
  const width = used.length * (NODE_W + GAP_X) - GAP_X + 2;
  const height = HEAD + tallest * (NODE_H + GAP_Y);
  const box = document.createElement('div');
  box.className = 'paradata';
  const drawing = svg('svg', {width, height, viewBox: `0 0 ${width} ${height}`, role: 'group'});
  drawing.setAttribute('aria-label', word('paradata'));
  const lines = svg('g', {class: 'edges'});
  drawing.append(lines);
  used.forEach(([name, keys], i) => {
    const x = 1 + i * (NODE_W + GAP_X);
    if (heads[name]) {
      const head = svg('text', {x: x + NODE_W / 2, y: 12, class: 'head', 'text-anchor': 'middle'});
      head.textContent = heads[name];
      drawing.append(head);
    }
    if (keys.length > MAX_NODES) { // collapsed: one box with the count, no button
      const g = svg('g', {class: 'node count'});
      g.append(svg('rect', {x, y: HEAD, width: NODE_W, height: NODE_H, rx: 4}));
      const t = svg('text', {x: x + NODE_W / 2, y: HEAD + NODE_H / 2 + 4, 'text-anchor': 'middle'});
      t.textContent = String(keys.length);
      g.append(t);
      drawing.append(g);
      for (const k of keys) place.set(k, [x, HEAD + NODE_H / 2]);
      return;
    }
    keys.forEach((k, j) => {
      const y = HEAD + j * (NODE_H + GAP_Y);
      const name = String(label(k) || (nodes[k] && nodes[k].label) || k);
      const record = nodes[k] && nodes[k].record;
      const g = svg('g', {class: `node ${nodes[k] ? nodes[k].kind : ''}${k === key ? ' this' : ''}`});
      g.dataset.key = k;
      const tip = svg('title');
      tip.textContent = name;
      g.append(tip, svg('rect', {x, y, width: NODE_W, height: NODE_H, rx: 4}));
      const t = svg('text', {x: x + 6, y: y + NODE_H / 2 + 4});
      t.textContent = short(name);
      g.append(t);
      if (record) {
        g.setAttribute('role', 'button');
        g.setAttribute('tabindex', '0');
        g.setAttribute('aria-label', name);
        g.addEventListener('click', () => onNode(k));
        g.addEventListener('keydown', (event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            onNode(k);
          }
        });
      }
      drawing.append(g);
      place.set(k, [x, y + NODE_H / 2]);
    });
  });
  const drawn = new Set();
  for (const [from, to] of edges) {
    const a = place.get(from);
    const b = place.get(to);
    if (!a || !b) continue;
    const [left, right] = a[0] <= b[0] ? [a, b] : [b, a];
    const id = `${left}|${right}`;
    if (drawn.has(id) || left[0] === right[0]) continue;
    drawn.add(id);
    lines.append(svg('line', {x1: left[0] + NODE_W, y1: left[1], x2: right[0], y2: right[1]}));
  }
  box.append(drawing);
  return box;
}
