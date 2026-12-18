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
// page, ``onRelation(key)`` called by the button of a relation.
export function recordBlock(record, {title, fieldName, word, onRelation}) {
  const block = el('div', null, 'record');
  block.append(el('h3', record.title || ''));
  for (const group of record.groups || []) {
    const fields = (group.fields || []).filter(([, v]) => v !== null && v !== undefined && v !== '');
    if (!fields.length) continue;
    block.append(el('h4', title(group.name)));
    const table = el('table');
    for (const [column, value] of fields) {
      const tr = el('tr');
      tr.append(el('td', fieldName(column)), el('td', value));
      table.append(tr);
    }
    block.append(table);
  }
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

function mediaPath(path) {
  return typeof path === 'string' && MEDIA_PATH.test(path) && !ACTIVE.test(path) ? path : null;
}

// The attachments ``keys`` (of ``media``, media.json of the chunk) of a record, or null when it has none to show:
// the pictures as thumbnails, each a button calling ``onImage(item, k)``; the PDFs and the other files as links that
// open apart. ``url(path)`` the address of a published file, ``word(key)`` a word of the page.
export function attachmentsBlock(keys, media, {word, url, onImage}) {
  const items = (Array.isArray(keys) ? keys : []).map((k) => [String(k), media ? media[k] : null])
    .filter(([, item]) => item && typeof item === 'object' && mediaPath(item.file));
  if (!items.length) return null;
  const block = el('div', null, 'attachments');
  block.append(el('h4', word('attachments')));
  const list = el('ul');
  for (const [k, item] of items) {
    const caption = typeof item.caption === 'string' && item.caption.trim() ? item.caption
      : `${word('attachment')} ${k}`;
    const li = el('li');
    const thumb = item.type === 'image' ? mediaPath(item.thumb) || mediaPath(item.file) : null;
    if (thumb) {
      const button = el('button', null, 'thumb');
      button.type = 'button';
      button.dataset.media = k;
      const img = el('img');
      img.src = url(thumb);
      img.alt = caption;
      img.loading = 'lazy';
      button.append(img, el('span', caption));
      button.addEventListener('click', () => onImage(item, k));
      li.append(button);
    } else {
      const link = el('a', caption);
      link.href = url(item.file);
      link.rel = 'noopener';
      link.target = '_blank';
      link.dataset.media = k;
      li.append(link);
    }
    list.append(li);
  }
  block.append(list);
  return block;
}

// The picture of an attachment shown whole in the panel, with its caption (``url`` and ``word`` as above).
export function imagePreview(item, k, {word, url}) {
  const path = mediaPath(item && item.file);
  if (!path) return null;
  const caption = typeof item.caption === 'string' && item.caption.trim() ? item.caption : `${word('attachment')} ${k}`;
  const figure = el('figure', null, 'preview');
  const img = el('img');
  img.src = url(path);
  img.alt = caption;
  const link = el('a');
  link.href = url(path);
  link.rel = 'noopener';
  link.target = '_blank';
  link.append(img);
  figure.append(link, el('figcaption', caption));
  return figure;
}
