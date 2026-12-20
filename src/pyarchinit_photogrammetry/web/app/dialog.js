// A dialog over the whole page: closed by its button, by Esc or by a press outside it; the focus stays in it and goes
// back to what opened it.

// ``label`` its name for who does not see it; ``opener`` the element that has the focus back; ``closeWord`` the text of
// its button; ``onClose`` called once, however it closes; ``cls`` a class of its overlay. The caller fills ``dialog``
// (its button is ``close``, not placed yet), then calls ``show``. ``shut(back)`` closes it (``back`` false: the focus is
// not given back, as when the page under it changes). ``pressedOn(...nodes)``: whether the click going on began on one
// of the nodes (a drag begun elsewhere and ended there is not a press on it).
export function dialogOver({label, opener, closeWord, onClose, cls}) {
  const overlay = document.createElement('div');
  overlay.className = `overlay${cls ? ` ${cls}` : ''}`;
  const dialog = document.createElement('div');
  dialog.className = 'dialog';
  dialog.tabIndex = -1; // a press on what has no focus leaves it here, not on the page under it: the keys go on
  dialog.setAttribute('role', 'dialog');
  dialog.setAttribute('aria-modal', 'true');
  dialog.setAttribute('aria-label', label);
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'close';
  close.textContent = closeWord;
  let open = true;
  const shut = (back = true) => {
    if (!open) return;
    open = false;
    if (onClose) onClose();
    overlay.remove();
    if (back && opener && opener.isConnected) opener.focus();
  };
  let pressed = null;
  overlay.addEventListener('pointerdown', (event) => { pressed = event.target; }, true);
  const pressedOn = (...nodes) => pressed === null || nodes.includes(pressed); // null: a click without a pointer
  close.addEventListener('click', () => shut());
  overlay.append(dialog);
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay && pressedOn(overlay)) shut();
  });
  overlay.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      shut();
      return;
    }
    if (event.key !== 'Tab') return;
    const stops = [...dialog.querySelectorAll('button, a[href], video, [tabindex="0"]')]
      .filter((node) => !node.disabled && node.getClientRects().length);
    if (!stops.length) return;
    const first = stops[0];
    const last = stops[stops.length - 1];
    const at = document.activeElement;
    if (event.shiftKey && (at === first || at === dialog || !dialog.contains(at))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (at === last || !dialog.contains(at))) {
      event.preventDefault();
      first.focus();
    }
  });
  const show = () => {
    document.body.append(overlay);
    close.focus();
  };
  return {overlay, dialog, close, shut, show, pressedOn};
}
