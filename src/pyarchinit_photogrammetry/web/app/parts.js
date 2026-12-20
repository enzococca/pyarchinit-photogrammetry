// The elements of the 3D view - the volume of a unit and its look, one thing - as the list of the panel shows them:
// what each is called, how they are grouped, which are hidden. Plain data here; the page (main.js) draws the list.
//
// An element is a volume of proxies.json. It is hidden by its ids: its key, or, when its unit is of separate pieces
// (``parts``), the node of each piece, so that a piece can be hidden alone.

import {pick} from './i18n.js';

// the ids of the element ``v``: one, or one a piece
export function idsOf(v) {
  return Array.isArray(v.parts) && v.parts.length > 1 ? v.parts.map((p) => p.node) : [v.key];
}

// what the element ``v`` is called in ``language``: its number and what it is ("USVs 5 - Tetto")
export function nameOf(v, language) {
  const name = pick(v.name, language);
  return name ? `${v.label} - ${name}` : v.label;
}

// what the panel says of the volume ``v`` clicked or chosen
export function propertiesOf(v) {
  const properties = {label: v.label, us: v.us, area: v.area, tipo: v.tipo, volume_m3: v.volume_m3};
  if (v.record) properties.record = v.record;
  if (v.virtual === true) properties.virtual = true;
  if (v.approximate === true) properties.approximate = true;
  return properties;
}

// numbers in their order: 2 before 10
function inOrder(list, language) {
  return [...list].sort((a, b) => String(a.label).localeCompare(String(b.label), language, {numeric: true}));
}

// The elements ``volumes`` as a tree: [{id, title, colour, elements, groups}] - the groups a plugin gave (``groups``, the
// phases), else the remains and the hypotheses when there are both, else one group without a title; in each, the
// families (the unit completed, the kind) that the volumes name, then the elements of none. A group of nothing is
// left out.
export function treeOf(volumes, groups, {language, word}) {
  const named = (id, title, elements) => ({id, title, elements: inOrder(elements, language), groups: []});
  let out = [];
  if (groups && groups.length) {
    const known = new Set(groups.map((g) => g.name));
    out = groups.map((g) => ({colour: g.colour, ...named(g.name, g.name ? pick(g.title, language) : word('noGroup'),
      volumes.filter((v) => (v.group || '') === g.name || (!g.name && !known.has(v.group || ''))))}));
  } else {
    const guessed = volumes.filter((v) => v.virtual === true);
    const measured = volumes.filter((v) => v.virtual !== true);
    out = guessed.length && measured.length
      ? [named('#remains', word('remains'), measured), named('#hypotheses', word('hypotheses'), guessed)]
      : [named('#all', '', volumes)];
  }
  out = out.filter((g) => g.elements.length);
  for (const group of out) {
    const families = new Map();
    for (const v of group.elements) {
      const family = pick(v.family, language);
      if (!family) continue;
      if (!families.has(family)) families.set(family, []);
      families.get(family).push(v);
    }
    const alone = group.elements.filter((v) => !pick(v.family, language));
    if (!families.size || (families.size === 1 && !alone.length)) continue; // one family is the group itself
    group.groups = [...families].sort(([a], [b]) => a.localeCompare(b, language, {numeric: true}))
      .map(([title, elements]) => named(`${group.id}/${title}`, title, elements));
    group.rest = alone;
  }
  return out;
}

// The ids ``hidden`` as a browser kept them, for the elements ``volumes`` the site has now: those of nothing left out; the
// key of a unit that is in pieces now stands for all of them, and a piece of one that is whole now for the unit.
export function settled(hidden, volumes) {
  const out = new Set();
  for (const v of volumes) {
    const ids = idsOf(v);
    const whole = hidden.has(v.key);
    for (const id of ids) if (whole || hidden.has(id)) out.add(id);
  }
  const whole = new Map(volumes.filter((v) => idsOf(v).length === 1).map((v) => [v.key, v]));
  for (const id of hidden) {
    const piece = /^(.+)#\d+$/.exec(id);
    if (piece && whole.has(piece[1])) out.add(piece[1]);
  }
  return out;
}

// how many of the elements ``volumes`` are hidden: an element once, a piece of one still seen once each
export function countHidden(volumes, hidden) {
  let n = 0;
  for (const v of volumes) {
    const ids = idsOf(v);
    const off = ids.filter((id) => hidden.has(id)).length;
    n += off === ids.length ? 1 : off;
  }
  return n;
}
