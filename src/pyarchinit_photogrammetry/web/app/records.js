// The record of a stratigraphic unit in the side panel: its title, its fields by group, its relations. A relation
// toward a unit of the site is a button (it selects that unit), one toward a unit the site does not have is text.
// Every value is written as text, never as markup.

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

// ``record``: {title, groups: [{name, fields: [[column, value]]}], relations: [[kind, us, area, key|null]]};
// ``title(name)`` the title of a group, ``fieldName(column)`` the title of a column, ``word(key)`` a word of the
// page, ``onRelation(key)`` called by the button of a relation, ``attachments`` the block of the attachments (put after
// the fields, before the relations). What the title says already is not repeated: the identification is folded in one
// line (opened by a press) and the definition of the title is left out.
export function recordBlock(record, {title, fieldName, word, onRelation, attachments = null}) {
  const block = el('div', null, 'record');
  const name = String(record.title || '');
  block.append(el('h3', name));
  for (const group of record.groups || []) {
    const fields = (group.fields || []).filter(([column, v]) => v !== null && v !== undefined && v !== ''
      && !(column === 'd_stratigrafica' && name.endsWith(` - ${v}`)));
    if (!fields.length) continue;
    const table = el('table');
    for (const [column, value] of fields) {
      const tr = el('tr');
      tr.append(el('td', fieldName(column)), el('td', value));
      table.append(tr);
    }
    if (group.name === 'identification') {
      const folded = el('details', null, 'folded');
      const line = el('summary', title(group.name));
      line.append(el('span', fields.map(([, v]) => v).join(' · ')));
      folded.append(line, table);
      block.append(folded);
      continue;
    }
    block.append(el('h4', title(group.name)), table);
  }
  if (attachments) block.append(attachments);
  const relations = record.relations || [];
  if (relations.length) {
    block.append(el('h4', word('relations')));
    const list = el('ul', null, 'relations');
    for (const [kind, us, , key] of relations) {
      const name = [kind, us].filter((x) => x !== null && x !== undefined && x !== '').join(' ');
      const item = el('li');
      if (key) {
        const button = el('button', name);
        button.type = 'button';
        button.dataset.record = key;
        button.addEventListener('click', () => onRelation(key));
        item.append(button);
      } else {
        item.append(el('span', name));
      }
      list.append(item);
    }
    block.append(list);
  }
  return block;
}

// The published files of an attachment are under data/[<n>/]media/, named by number; anything else is not shown.
const MEDIA_PATH = /^data\/(\d+\/)?media\/[A-Za-z0-9_-]+(\.[A-Za-z0-9]+)?$/;
// kinds a browser would run as a page of the site: the build leaves them out, and the page never links them
const ACTIVE = /\.(html?|xhtml?|xht|shtml|mht|mhtml|svgz?|m?js|cjs|xml|xslt?|kml|kmz|gpx|gml|qgs|qgz|dae|x3d|xsd|rss|atom|rdf|owl|xspf)$/i;

export function mediaPath(path) {
  return typeof path === 'string' && MEDIA_PATH.test(path) && !ACTIVE.test(path) ? path : null;
}

// what a browser plays: a site built before the type ``video`` says ``file``
const VIDEO = /\.(mp4|m4v|webm|mov)$/i;

// ``image``, ``video``, ``pdf`` or ``file``: what the attachment ``item`` is for the page
export function kindOf(item) {
  if (item.type === 'file' && VIDEO.test(item.file)) return 'video';
  return ['image', 'video', 'pdf'].includes(item.type) ? item.type : 'file';
}

export function captionOf(item, k, word) {
  return typeof item.caption === 'string' && item.caption.trim() ? item.caption : `${word('attachment')} ${k}`;
}

// the size of the file of ``item``, for reading ("" when it is not known)
export function sizeOf(item, number) {
  if (!Number.isFinite(item.bytes) || item.bytes <= 0) return '';
  return item.bytes < 1e6 ? `${Math.max(1, Math.round(item.bytes / 1e3))} kB` : `${number(item.bytes / 1e6, 1)} MB`;
}

// the attachments ``keys`` that can be shown, [[k, item], ...], of ``media`` (media.json of the chunk)
export function attachmentsOf(keys, media) {
  return (Array.isArray(keys) ? keys : []).map((k) => [String(k), media ? media[k] : null])
    .filter(([, item]) => item && typeof item === 'object' && mediaPath(item.file));
}

// The attachments ``items`` (of :func:`attachmentsOf`) of a record, or null when it has none: a tile each, with its
// picture, what it is, its caption and its size. A picture and a video are buttons calling ``onOpen(k, button)``; a
// PDF and any other file a link that opens apart. ``url(path)`` the address of a published file, ``word(key)`` a word
// of the page, ``number(value, digits)`` a number for reading.
export function attachmentsBlock(items, {word, url, number, onOpen}) {
  if (!items.length) return null;
  const block = el('div', null, 'attachments');
  const heading = el('h4', word('attachments'));
  heading.append(el('span', ` (${items.length})`));
  block.append(heading);
  const list = el('ul');
  for (const [k, item] of items) {
    const kind = kindOf(item);
    const caption = captionOf(item, k, word);
    const opens = kind === 'image' || kind === 'video';
    const tile = el(opens ? 'button' : 'a', null, `thumb ${kind}`);
    tile.dataset.media = k;
    tile.title = caption;
    if (opens) {
      tile.type = 'button';
      tile.addEventListener('click', () => onOpen(k, tile));
    } else {
      tile.href = url(item.file);
      tile.rel = 'noopener';
      tile.target = '_blank';
    }
    const picture = el('span', null, 'thumb-picture');
    const thumb = mediaPath(item.thumb) || (kind === 'image' ? mediaPath(item.file) : null);
    if (thumb) {
      const img = el('img');
      img.src = url(thumb);
      img.alt = '';
      img.loading = 'lazy';
      picture.append(img);
    }
    const suffix = kind === 'pdf' ? 'PDF' : (item.file.match(/\.([A-Za-z0-9]{1,5})$/) || ['', word('file')])[1].toUpperCase();
    if (kind !== 'image') picture.append(el('span', kind === 'video' ? null : suffix, `badge ${kind}`));
    const what = {image: '', video: word('video'), pdf: 'PDF', file: suffix}[kind];
    tile.append(picture, el('span', caption, 'thumb-caption'));
    if (what) tile.append(el('span', [what, sizeOf(item, number)].filter(Boolean).join(' · '), 'thumb-about'));
    const li = el('li');
    li.append(tile);
    list.append(li);
  }
  block.append(list);
  return block;
}
