/* Spyglass — gestes fiables souris + doigt + stylet (Pointer Events), sans dépendance.
   Gestures.on(el, { tap, doubletap, press }, { ignore }) → off()
   - tap       : appui + relâché en moins de 500 ms, bougé de moins de 10 px
   - doubletap : deux taps à moins de 300 ms et 30 px l'un de l'autre
   - press     : appui maintenu 500 ms sans bouger (ou clic droit à la souris) ; le clic qui suit est annulé */
(function () {
  'use strict';
  var TAP_MS = 500, MOVE_PX = 10, DBL_MS = 300, DBL_PX = 30, PRESS_MS = 500;

  function on(el, h, opts) {
    h = h || {}; opts = opts || {};
    var down = null;          // appui en cours : { id, x, y, t, timer, pressed }
    var pending = null;       // tap simple en attente d'un éventuel 2e tap : { x, y, t, timer, ev }
    var pointers = new Set(); // pointeurs posés sur l'élément (un relâché hors de l'élément peut manquer : on repart à zéro au pointeur principal)
    var eatClick = false;     // annuler le clic qui suit un appui long
    var oldStyle = null;

    function ev(e) { return e; }   // l'événement d'origine porte déjà clientX / clientY
    function lock() {             // pas de loupe ni de sélection iOS pendant l'appui
      if (oldStyle !== null) return;
      oldStyle = [el.style.webkitTouchCallout, el.style.userSelect, el.style.webkitUserSelect];
      el.style.webkitTouchCallout = 'none'; el.style.userSelect = 'none'; el.style.webkitUserSelect = 'none';
    }
    function unlock() {
      if (oldStyle === null) return;
      el.style.webkitTouchCallout = oldStyle[0]; el.style.userSelect = oldStyle[1]; el.style.webkitUserSelect = oldStyle[2];
      oldStyle = null;
    }
    function cancel() { if (down) { clearTimeout(down.timer); down = null; } unlock(); }
    function ignored(e) { return opts.ignore && e.target && e.target.closest && e.target.closest(opts.ignore); }
    function fire(name, e) { if (typeof h[name] === 'function') { try { h[name](ev(e)); } catch (x) { setTimeout(function () { throw x; }); } } }

    function onDown(e) {
      if (e.isPrimary) pointers.clear();
      pointers.add(e.pointerId);
      if (pointers.size > 1) { cancel(); if (pending) { clearTimeout(pending.timer); pending = null; } return; }   // 2e doigt : pinch / zoom, pas un geste
      if (ignored(e)) return;
      if (e.pointerType === 'mouse' && e.button === 2) {   // clic droit = appui long à la souris
        if (h.press) { eatClick = true; fire('press', e); }
        return;
      }
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      eatClick = false;
      lock();
      down = { id: e.pointerId, x: e.clientX, y: e.clientY, t: Date.now(), pressed: false, timer: 0 };
      if (h.press) {
        var d = down;
        d.timer = setTimeout(function () {
          if (down !== d) return;
          d.pressed = true; eatClick = true;
          if (navigator.vibrate) { try { navigator.vibrate(10); } catch (x) {} }
          fire('press', e);
        }, PRESS_MS);
      }
    }
    function onMove(e) {
      if (!down || e.pointerId !== down.id) return;
      if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > MOVE_PX) cancel();   // ça glisse ou ça défile
    }
    function onUp(e) {
      pointers.delete(e.pointerId);
      if (!down || e.pointerId !== down.id) return;
      var d = down; cancel();
      if (d.pressed) return;                                 // l'appui long a déjà parlé
      if (Date.now() - d.t > TAP_MS || Math.hypot(e.clientX - d.x, e.clientY - d.y) > MOVE_PX) return;
      if (!h.doubletap) { fire('tap', e); return; }
      if (pending && Date.now() - pending.t < DBL_MS && Math.hypot(e.clientX - pending.x, e.clientY - pending.y) < DBL_PX) {
        clearTimeout(pending.timer); pending = null; fire('doubletap', e); return;
      }
      if (pending) { clearTimeout(pending.timer); var p0 = pending; pending = null; fire('tap', p0.ev); }
      var p = pending = { x: e.clientX, y: e.clientY, t: Date.now(), ev: e, timer: 0 };
      p.timer = setTimeout(function () { if (pending === p) { pending = null; fire('tap', e); } }, DBL_MS);
    }
    function onCancel(e) { pointers.delete(e.pointerId); if (down && e.pointerId === down.id) cancel(); }
    function onLeave(e) { if (down && e.pointerId === down.id && e.pointerType === 'mouse') cancel(); }   // la souris sort de l'élément
    function onCtx(e) { if (h.press && (eatClick || (down && down.pressed) || e.pointerType !== 'touch')) e.preventDefault(); }
    function onClick(e) { if (eatClick) { eatClick = false; e.preventDefault(); e.stopPropagation(); } }
    function onDbl(e) { if (h.doubletap && !ignored(e)) e.preventDefault(); }   // le dblclick natif ne sert plus

    el.addEventListener('pointerdown', onDown);
    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerup', onUp);
    el.addEventListener('pointercancel', onCancel);
    el.addEventListener('pointerleave', onLeave);
    el.addEventListener('contextmenu', onCtx);
    el.addEventListener('click', onClick, true);
    el.addEventListener('dblclick', onDbl);
    return function off() {
      cancel(); if (pending) { clearTimeout(pending.timer); pending = null; }
      el.removeEventListener('pointerdown', onDown);
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerup', onUp);
      el.removeEventListener('pointercancel', onCancel);
      el.removeEventListener('pointerleave', onLeave);
      el.removeEventListener('contextmenu', onCtx);
      el.removeEventListener('click', onClick, true);
      el.removeEventListener('dblclick', onDbl);
    };
  }
  window.Gestures = { on: on };
})();
