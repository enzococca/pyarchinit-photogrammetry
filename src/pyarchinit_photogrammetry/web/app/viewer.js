// The pictures and the videos of a record seen large over the page, one at a time: previous and next (the buttons, the
// arrows of the keyboard, a swipe), the caption whole, the original file. A video is played here and nowhere else, so
// that closing it, or going on, stops it. Nothing of a video is asked before it is played.

import {dialogOver} from './dialog.js';
import {captionOf, kindOf, mediaPath, sizeOf} from './records.js';

const SWIPE = 45; // pixels of a finger across the picture, more than it went up or down

let current = null; // the viewer that is open

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

function button(text, label, cls, pressed) {
  const node = el('button', text, cls);
  node.type = 'button';
  node.setAttribute('aria-label', label);
  node.title = label;
  node.addEventListener('click', pressed);
  return node;
}

// the viewer closed (another unit is picked, the page under it changes)
export function closeViewer() {
  if (current) current.shut(false);
}

// ``items``: [[k, item], ...] of media.json, pictures and videos; ``at`` the one to open; ``url``, ``word``, ``number``
// as in records.js; ``opener`` has the focus back.
export function openViewer(items, at, {url, word, number, opener}) {
  closeViewer();
  let index = at;
  let video = null;
  const leave = () => { // a video left: stopped, and its download with it
    if (!video) return;
    video.pause();
    video.removeAttribute('src');
    video.load();
    video = null;
  };
  const box = dialogOver({label: word('attachments'), opener, closeWord: word('close'), cls: 'viewer',
    onClose: () => {
      leave();
      current = null;
    }});
  const count = el('span', null, 'viewer-count');
  const head = el('div', null, 'viewer-head');
  head.append(count, box.close);
  const stage = el('div', null, 'viewer-stage');
  const place = el('div', null, 'viewer-place');
  const before = button('\u2039', word('previous'), 'viewer-step before', () => step(-1));
  const after = button('\u203a', word('next'), 'viewer-step after', () => step(1));
  stage.append(place, before, after);
  const caption = el('p', null, 'viewer-caption');
  caption.setAttribute('role', 'status');
  const foot = el('div', null, 'viewer-foot');
  const link = el('a', word('openOriginal'));
  link.rel = 'noopener';
  link.target = '_blank';
  const about = el('span', null, 'viewer-about');
  foot.append(caption, link, about);
  box.dialog.append(head, stage, foot);

  function paint() {
    leave();
    const [k, item] = items[index];
    const file = mediaPath(item.file);
    const name = captionOf(item, k, word);
    const picture = mediaPath(item.thumb);
    if (kindOf(item) === 'video') {
      video = el('video');
      video.controls = true;
      video.preload = 'none';
      video.setAttribute('playsinline', '');
      video.setAttribute('aria-label', name);
      if (picture) video.poster = url(picture);
      video.src = url(file);
      const shown = video;
      video.addEventListener('error', () => { // a format this browser does not play
        if (video === shown) place.append(el('p', word('videoNotPlayed'), 'viewer-note'));
      });
      place.replaceChildren(video);
    } else {
      const img = el('img');
      img.alt = name;
      img.src = url(file);
      place.replaceChildren(img);
    }
    place.dataset.media = k;
    caption.textContent = name;
    link.href = url(file);
    about.textContent = [kindOf(item) === 'video' ? word('video') : '', sizeOf(item, number)].filter(Boolean).join(' · ');
    count.textContent = `${index + 1} / ${items.length}`;
    before.hidden = after.hidden = items.length < 2;
    before.disabled = index === 0;
    after.disabled = index === items.length - 1;
  }

  function step(by) {
    const next = index + by;
    if (next < 0 || next >= items.length) return;
    const on = document.activeElement;
    index = next;
    paint();
    if (on && on.disabled) (by > 0 ? before : after).focus(); // the last one: the focus is not lost
    else if (!box.dialog.contains(document.activeElement)) box.close.focus(); // it was on the video left
  }

  box.overlay.addEventListener('keydown', (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return; // the browser's: back, forward
    if (event.target instanceof HTMLVideoElement) return; // there the arrows go along the video
    if (event.key === 'ArrowLeft') step(-1);
    else if (event.key === 'ArrowRight') step(1);
    else return;
    event.preventDefault();
  });
  stage.addEventListener('click', (event) => { // beside the picture is outside it
    if ((event.target === stage || event.target === place) && box.pressedOn(stage, place)) box.shut();
  });
  let from = null;
  stage.addEventListener('touchstart', (event) => {
    const zoomed = window.visualViewport && window.visualViewport.scale > 1.05;
    const touch = event.touches.length === 1 && !zoomed && !(event.target instanceof HTMLVideoElement);
    from = touch ? [event.touches[0].clientX, event.touches[0].clientY] : null;
  }, {passive: true});
  stage.addEventListener('touchend', (event) => {
    if (!from || event.touches.length) return;
    const [dx, dy] = [event.changedTouches[0].clientX - from[0], event.changedTouches[0].clientY - from[1]];
    from = null;
    if (Math.abs(dx) < SWIPE || Math.abs(dx) < 1.5 * Math.abs(dy)) return;
    step(dx < 0 ? 1 : -1);
  }, {passive: true});
  paint();
  current = box;
  box.show();
  return box;
}
