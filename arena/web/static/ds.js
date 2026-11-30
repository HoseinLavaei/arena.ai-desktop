/* Arena Desktop UI helpers. Vanilla, no dependencies; every behaviour degrades to plain HTML without it. */
(function () {
  'use strict';
  var ICONS = {
    "plus": "<path d=\"M12 5v14M5 12h14\"/>",
    "panel-left": "<rect x=\"3\" y=\"4\" width=\"18\" height=\"16\" rx=\"2.5\"/><path d=\"M9 4v16\"/>",
    "panel-right": "<rect x=\"3\" y=\"4\" width=\"18\" height=\"16\" rx=\"2.5\"/><path d=\"M15 4v16\"/>",
    "search": "<circle cx=\"11\" cy=\"11\" r=\"6.8\"/><path d=\"m16 16 4.2 4.2\"/>",
    "settings": "<circle cx=\"12\" cy=\"12\" r=\"3.2\"/><path d=\"M19.2 13.5a7.7 7.7 0 0 0 0-3l2-1.6-2-3.4-2.4 1a8.4 8.4 0 0 0-2.6-1.5L14 2.5h-4L9.8 5a8.4 8.4 0 0 0-2.6 1.5l-2.4-1-2 3.4 2 1.6a7.7 7.7 0 0 0 0 3l-2 1.6 2 3.4 2.4-1A8.4 8.4 0 0 0 9.8 19l.2 2.5h4l.2-2.5a8.4 8.4 0 0 0 2.6-1.5l2.4 1 2-3.4-2-1.6Z\"/>",
    "help": "<circle cx=\"12\" cy=\"12\" r=\"8.7\"/><path d=\"M9.6 9.2a2.5 2.5 0 1 1 3.5 2.3c-.7.35-1.1.9-1.1 1.7v.4\"/><path d=\"M12 17.2h.01\"/>",
    "x": "<path d=\"m6 6 12 12M18 6 6 18\"/>",
    "chevron-down": "<path d=\"m6.5 9 5.5 5.5L17.5 9\"/>",
    "chevron-right": "<path d=\"m9 6.5 5.5 5.5L9 17.5\"/>",
    "arrow-up": "<path d=\"M12 19V5M6.5 10.5 12 5l5.5 5.5\"/>",
    "arrow-down": "<path d=\"M12 5v14M6.5 13.5 12 19l5.5-5.5\"/>",
    "stop": "<rect x=\"6.5\" y=\"6.5\" width=\"11\" height=\"11\" rx=\"1.6\" fill=\"currentColor\" stroke=\"none\"/>",
    "shield": "<path d=\"M12 3.2 19 6v5.1c0 4.4-2.9 7.8-7 9.6-4.1-1.8-7-5.2-7-9.6V6l7-2.8Z\"/><path d=\"m9.2 12 1.9 1.9 3.8-4\"/>",
    "shield-alert": "<path d=\"M12 3.2 19 6v5.1c0 4.4-2.9 7.8-7 9.6-4.1-1.8-7-5.2-7-9.6V6l7-2.8Z\"/><path d=\"M12 8v4.5\"/><path d=\"M12 16h.01\"/>",
    "scale": "<path d=\"M12 4v16M7.5 20h9M12 4 6 6.4M12 4l6 2.4M6 6.4 3.4 12a3.4 3.4 0 0 0 5.2 0L6 6.4ZM18 6.4 15.4 12a3.4 3.4 0 0 0 5.2 0L18 6.4Z\"/>",
    "thumbs-up": "<path d=\"M6.8 10.2v9.3H4.3a.8.8 0 0 1-.8-.8v-7.7a.8.8 0 0 1 .8-.8h2.5ZM6.8 12.4l3.9-7.3c1.3-.2 2.4.8 2.3 2l-.6 3.1h5.9c1 0 1.7 1 1.4 1.9l-1.4 5.4a2 2 0 0 1-2 1.5H8.5c-.9 0-1.7-.7-1.7-1.7v-4.9Z\"/>",
    "thumbs-down": "<path d=\"M17.2 13.8V4.5h2.5a.8.8 0 0 1 .8.8v7.7a.8.8 0 0 1-.8.8h-2.5ZM17.2 11.6l-3.9 7.3c-1.3.2-2.4-.8-2.3-2l.6-3.1H5.7c-1 0-1.7-1-1.4-1.9l1.4-5.4a2 2 0 0 1 2-1.5h7.8c.9 0 1.7.7 1.7 1.7v4.9Z\"/>",
    "menu": "<path d=\"M4 7h16M4 12h16M4 17h16\"/>",
    "trash": "<path d=\"M4.8 7h14.4M9.2 7V4.6h5.6V7M7.2 7l.9 13h7.8l.9-13M10 10.5v6M14 10.5v6\"/>",
    "copy": "<rect x=\"8.2\" y=\"8.2\" width=\"11.3\" height=\"11.3\" rx=\"2\"/><path d=\"M15.8 8.2V6a1.8 1.8 0 0 0-1.8-1.8H6A1.8 1.8 0 0 0 4.2 6v8a1.8 1.8 0 0 0 1.8 1.8h2.2\"/>",
    "check": "<path d=\"m5 12.4 4.4 4.4L19 7\"/>",
    "refresh": "<path d=\"M20 11a8 8 0 1 0-2.1 6.5\"/><path d=\"M20 4v7h-7\"/>",
    "external": "<path d=\"M13 4h7v7M20 4l-8 8\"/><path d=\"M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5\"/>",
    "terminal": "<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"2\"/><path d=\"m7.2 9 2.8 2.7L7.2 14.5M12.4 15h4.2\"/>",
    "plug": "<path d=\"M9 3v5M15 3v5M6.8 8h10.4v3.4a5.2 5.2 0 0 1-10.4 0V8Z\"/><path d=\"M12 16.6V21\"/>",
    "info": "<circle cx=\"12\" cy=\"12\" r=\"8.7\"/><path d=\"M12 10.5v5.2M12 7.8h.01\"/>",
    "alert": "<path d=\"M10.3 4.6a2 2 0 0 1 3.4 0l7.4 12.7a2 2 0 0 1-1.7 3H4.6a2 2 0 0 1-1.7-3L10.3 4.6Z\"/><path d=\"M12 9v4M12 16.4h.01\"/>",
    "lock": "<rect x=\"4.8\" y=\"10\" width=\"14.4\" height=\"10.5\" rx=\"2\"/><path d=\"M8.2 10V7.5a3.8 3.8 0 0 1 7.6 0V10M12 14v2.4\"/>",
    "user": "<circle cx=\"12\" cy=\"8.5\" r=\"3.7\"/><path d=\"M4.8 20a7.2 7.2 0 0 1 14.4 0\"/>",
    "file": "<path d=\"M7 3.5h7l4 4V20H7z\"/><path d=\"M14 3.5V8h4\"/>",
    "file-text": "<path d=\"M7 3.5h7l4 4V20H7z\"/><path d=\"M14 3.5V8h4M9.5 12h5M9.5 15.5h5\"/>",
    "file-code": "<path d=\"M7 3.5h7l4 4V20H7z\"/><path d=\"M14 3.5V8h4\"/><path d=\"m10 12.5-2 1.5 2 1.5M14 12.5l2 1.5-2 1.5\"/>",
    "archive": "<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"5\" rx=\"1.2\"/><path d=\"M5 9.5V20h14V9.5M9.5 13h5\"/>",
    "message": "<path d=\"M20.5 12a8.3 8.3 0 0 1-12 7.2L4 20.5l1.4-4.2A8.3 8.3 0 1 1 20.5 12Z\"/>",
    "swords": "<path d=\"M4.5 4.5 15 15M19.5 4.5 9 15M4.5 4.5v3.2M4.5 4.5h3.2M19.5 4.5v3.2M19.5 4.5h-3.2M13.8 13.8 19 19M10.2 13.8 5 19\"/>",
    "columns": "<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"2\"/><path d=\"M12 4.5v15\"/>",
    "type": "<path d=\"M5 5h14M12 5v14M9.5 19h5\"/>",
    "image": "<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"2\"/><circle cx=\"9\" cy=\"9.5\" r=\"1.5\"/><path d=\"m4 17 4.6-4.5 3.3 3 2.4-2.1 5.7 5\"/>",
    "video": "<rect x=\"3.5\" y=\"5.5\" width=\"12.5\" height=\"13\" rx=\"2\"/><path d=\"m16 10 4.5-2.5v9L16 14\"/>",
    "code": "<path d=\"m8.5 8-4 4 4 4M15.5 8l4 4-4 4M13.5 5l-3 14\"/>",
    "globe": "<circle cx=\"12\" cy=\"12\" r=\"8.7\"/><path d=\"M3.6 12h16.8M12 3.3c2.2 2.3 3.4 5.3 3.4 8.7s-1.2 6.4-3.4 8.7c-2.2-2.3-3.4-5.3-3.4-8.7S9.8 5.6 12 3.3Z\"/>",
    "folder": "<path d=\"M3.5 6.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-10Z\"/>",
    "layers": "<path d=\"m12 3 9 5-9 5-9-5 9-5Z\"/><path d=\"m3 13 9 5 9-5\"/>",
    "clock": "<circle cx=\"12\" cy=\"12\" r=\"8.7\"/><path d=\"M12 7.6v4.9l3.2 1.8\"/>",
    "git-branch": "<circle cx=\"6\" cy=\"5\" r=\"2\"/><circle cx=\"18\" cy=\"6\" r=\"2\"/><circle cx=\"6\" cy=\"19\" r=\"2\"/><path d=\"M6 7v10M8 7c4 0 4.5-1 8-1\"/>",
    "download": "<path d=\"M12 3.5v11M7.5 10.5 12 15l4.5-4.5M4 19.5h16\"/>",
    "sliders": "<path d=\"M4 7h9M17 7h3M4 17h3M11 17h9\"/><circle cx=\"15\" cy=\"7\" r=\"2\"/><circle cx=\"9\" cy=\"17\" r=\"2\"/>",
    "play": "<circle cx=\"12\" cy=\"12\" r=\"8.7\"/><path d=\"m10 8.5 5 3.5-5 3.5v-7Z\"/>",
    "wifi-off": "<path d=\"m3 3 18 18M8.6 15.3a5.2 5.2 0 0 1 6.8 0M5.5 12.2a10.2 10.2 0 0 1 4-2M14.2 9.9a10.2 10.2 0 0 1 4.3 2.3M2.5 8.8A15.8 15.8 0 0 1 7 6.4M12 5c2.1 0 4.1.5 6 1.4M12 20h.01\"/>",
    "flask": "<path d=\"M9 3h6M10 3v6.1l-5 8.2A2 2 0 0 0 6.7 20h10.6a2 2 0 0 0 1.7-2.7l-5-8.2V3\"/><path d=\"M7.3 14h9.4\"/>"
  };

  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // The mark: two blades leaning in, a point between them. Drawn in currentColor.
  var MARK = '<svg viewBox="0 0 32 32" fill="currentColor" aria-hidden="true" focusable="false"><path d="M4 27 12.6 5h3.1L8.6 27z"/><path d="M28 27 19.4 5h-3.1l7.1 22z"/><circle cx="16" cy="21" r="2.6"/></svg>';
  // Thinking glyph: the mark with its point rising between the blades. Used wherever a model is working.
  var THINK = '<svg class="a-think" viewBox="0 0 32 32" fill="currentColor" aria-hidden="true" focusable="false"><path class="a-think__blade" d="M4 27 12.6 5h3.1L8.6 27z"/><path class="a-think__blade" d="M28 27 19.4 5h-3.1l7.1 22z"/><circle class="a-think__dot" cx="16" cy="21" r="3"/></svg>';

  function icon(name) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + (ICONS[name] || ICONS.info) + '</svg>';
  }

  // Fill every empty [data-icon] under root. Same attribute the app's index.html already uses.
  function icons(root) {
    var list = (root || document).querySelectorAll('[data-icon]:empty');
    for (var i = 0; i < list.length; i++) list[i].innerHTML = icon(list[i].getAttribute('data-icon'));
    var marks = (root || document).querySelectorAll('[data-mark]:empty');
    for (var j = 0; j < marks.length; j++) marks[j].innerHTML = MARK;
    var thinks = (root || document).querySelectorAll('[data-think]:empty');
    for (var k = 0; k < thinks.length; k++) thinks[k].innerHTML = THINK;
  }

  // Wrap a DOM change in a view transition when the engine has one and motion is allowed.
  function transition(update) {
    if (!reduced && document.startViewTransition) return document.startViewTransition(update);
    update();
  }

  function theme(next) {
    var root = document.documentElement;
    next = next || (root.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
    transition(function () { root.setAttribute('data-theme', next); });
    return next;
  }

  // Segmented control: one thumb slides under the checked item. Arrow keys move the selection.
  function segmented(el, onChange) {
    var items = [].slice.call(el.querySelectorAll('.a-seg__item'));
    var thumb = el.querySelector('.a-seg__thumb');
    if (!thumb) { thumb = document.createElement('span'); thumb.className = 'a-seg__thumb'; el.insertBefore(thumb, el.firstChild); }
    var current = null;
    function place(btn, instant) {
      if (instant) thumb.style.transition = 'none';
      thumb.style.width = btn.offsetWidth + 'px';
      thumb.style.transform = 'translateX(' + btn.offsetLeft + 'px)';
      if (instant) { void thumb.offsetWidth; thumb.style.transition = ''; }
    }
    function select(btn, opts) {
      opts = opts || {};
      current = btn;
      items.forEach(function (b) { var on = b === btn; b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; });
      place(btn, opts.instant);
      if (opts.focus) btn.focus();
      if (onChange && !opts.silent) onChange(btn.value || btn.textContent.trim());
    }
    el.setAttribute('role', 'radiogroup');
    items.forEach(function (b) { b.setAttribute('role', 'radio'); });
    el.addEventListener('click', function (e) {
      var b = e.target.closest('.a-seg__item');
      if (b && !b.disabled && b !== current) select(b);
    });
    el.addEventListener('keydown', function (e) {
      var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      var live = items.filter(function (b) { return !b.disabled; });
      var i = live.indexOf(current);
      select(live[(i + step + live.length) % live.length], { focus: true });
    });
    el.classList.add('is-live');
    select(items.filter(function (b) { return b.getAttribute('aria-checked') === 'true'; })[0] || items[0], { instant: true, silent: true });
    if (window.ResizeObserver) new ResizeObserver(function () { if (current) place(current, true); }).observe(el);
  }

  // Menu on the Popover API: top layer, light dismiss and Esc come from the engine.
  function menu(trigger, pop) {
    pop.setAttribute('popover', 'auto');
    trigger.setAttribute('aria-haspopup', 'menu');
    trigger.setAttribute('aria-expanded', 'false');
    var items = function () { return [].slice.call(pop.querySelectorAll('.a-menu__item:not([hidden]):not(:disabled)')); };
    function position() {
      var r = trigger.getBoundingClientRect(), h = pop.offsetHeight, w = pop.offsetWidth;
      var up = r.bottom + 6 + h > innerHeight && r.top - 6 - h > 0;
      pop.style.top = (up ? r.top - 6 - h : r.bottom + 6) + 'px';
      pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
      pop.style.transformOrigin = up ? 'bottom left' : 'top left';
    }
    trigger.addEventListener('click', function () { pop.togglePopover(); });
    pop.addEventListener('toggle', function (e) {
      var open = e.newState === 'open';
      trigger.setAttribute('aria-expanded', String(open));
      if (open) {
        position();
        var first = pop.querySelector('input') || items()[0];
        if (first) first.focus();
      } else if (pop.contains(document.activeElement) || document.activeElement === document.body) {
        trigger.focus();
      }
    });
    pop.addEventListener('keydown', function (e) {
      var list = items(), i = list.indexOf(document.activeElement);
      var next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: list.length - 1 }[e.key];
      if (next === undefined || !list.length) return;
      e.preventDefault();
      list[(next + list.length) % list.length].focus();
    });
    pop.addEventListener('click', function (e) {
      var item = e.target.closest('.a-menu__item');
      if (!item || item.hasAttribute('data-keep')) return;
      if (item.getAttribute('role') === 'menuitemradio') {
        items().forEach(function (b) { if (b.getAttribute('role') === 'menuitemradio') b.setAttribute('aria-checked', String(b === item)); });
      }
      pop.hidePopover();
    });
    var search = pop.querySelector('.a-menu__search input');
    if (search) search.addEventListener('input', function () {
      var q = search.value.trim().toLowerCase();
      [].forEach.call(pop.querySelectorAll('.a-menu__item'), function (b) { b.hidden = q !== '' && b.textContent.toLowerCase().indexOf(q) < 0; });
    });
  }

  // Modal on <dialog>: focus trap, Esc and the top layer come from the engine.
  function modal(dialog) {
    dialog.addEventListener('click', function (e) {
      if (e.target === dialog || e.target.closest('[data-close]')) dialog.close();
    });
    return { open: function () { dialog.showModal(); }, close: function () { dialog.close(); } };
  }

  // Toasts: polite live region, 6s by default, paused while hovered or focused.
  var TONE_ICON = { ok: 'check', err: 'alert', warn: 'shield-alert', info: 'info' };
  function toast(opts) {
    var region = document.querySelector('.a-toasts');
    if (!region) {
      region = document.createElement('div');
      region.className = 'a-toasts';
      region.setAttribute('role', 'status');
      region.setAttribute('aria-live', 'polite');
      document.body.appendChild(region);
    }
    var tone = opts.tone || 'info';
    var el = document.createElement('div');
    el.className = 'a-toast a-toast--' + tone;
    el.innerHTML = '<span data-icon="' + TONE_ICON[tone] + '"></span><div class="a-toast__text"></div>' +
      '<button class="a-icon-btn a-icon-btn--sm" type="button" aria-label="Dismiss"><span data-icon="x"></span></button>';
    var text = el.querySelector('.a-toast__text');
    if (opts.title) { var s = document.createElement('strong'); s.textContent = opts.title; text.appendChild(s); }
    text.appendChild(document.createTextNode(opts.body || ''));
    if (opts.actions) {
      var row = document.createElement('div');
      row.className = 'a-toast__actions';
      opts.actions.forEach(function (a) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'a-btn a-btn--sm'; b.textContent = a.label;
        b.addEventListener('click', function () { if (a.run) a.run(); close(); });
        row.appendChild(b);
      });
      text.appendChild(row);
    }
    icons(el);
    region.appendChild(el);
    var left = opts.duration || 6000, started = Date.now(), timer = setTimeout(close, left);
    function pause() { clearTimeout(timer); left -= Date.now() - started; }
    function resume() { started = Date.now(); timer = setTimeout(close, Math.max(left, 1500)); }
    function close() {
      clearTimeout(timer);
      el.classList.add('is-leaving');
      setTimeout(function () { el.remove(); }, 200);
    }
    el.addEventListener('pointerenter', pause);
    el.addEventListener('pointerleave', resume);
    el.addEventListener('focusin', pause);
    el.querySelector('.a-icon-btn').addEventListener('click', close);
    return close;
  }


  // Smooth streaming. Network chunks arrive in bursts; this releases them at an even pace
  // (at least minRate chars/s, faster when the buffer grows) and fades each new run in.
  // Runs older than 400ms fold back into plain text, so a long answer stays one text node per paragraph.
  function stream(container, opts) {
    opts = opts || {};
    var minRate = opts.minRate || 80, drain = opts.drain || 0.6;
    var queue = '', raf = 0, last = 0, ended = false, onEnd = null, live = [];
    var para = container.lastElementChild && container.lastElementChild.tagName === 'P' ? container.lastElementChild : null;
    container.classList.add('is-streaming');
    function newPara() { para = document.createElement('p'); container.appendChild(para); }
    function settle(now, all) {
      var touched = false;
      while (live.length && (all || now - live[0].t > 400)) {
        var item = live.shift();
        if (item.el.isConnected) { item.el.replaceWith(item.el.textContent); touched = true; }
      }
      if (touched) container.normalize();
    }
    // Frames drive the reveal; a timer keeps it moving when frames stop (minimised window, background tab).
    var timer = 0;
    function schedule() {
      if (raf) return;
      raf = requestAnimationFrame(tick);
      timer = setTimeout(tick, 120);
    }
    function tick() {
      cancelAnimationFrame(raf); clearTimeout(timer); raf = 0;
      frame(performance.now());
    }
    function frame(now) {
      var dt = last ? Math.min(0.1, (now - last) / 1000) : 1 / 60;
      last = now;
      var instant = reduced || document.hidden;
      var avail = pending();
      if (avail) {
        var n = instant ? avail : Math.min(avail, Math.max(1, Math.round(Math.max(minRate, queue.length / drain) * dt)));
        if (n < queue.length && queue.charAt(n - 1) === '\n') n++; // keep a blank line in one piece
        var chunk = queue.slice(0, n);
        queue = queue.slice(n);
        var parts = chunk.split('\n\n');
        for (var i = 0; i < parts.length; i++) {
          if (i > 0 || !para) newPara();
          if (!parts[i]) continue;
          var span = document.createElement('span');
          span.className = 'a-tok';
          span.textContent = parts[i];
          para.appendChild(span);
          live.push({ el: span, t: now });
        }
      }
      settle(now, instant);
      if (pending() || live.length) schedule();
      else if (ended) finish();
      else last = 0;
    }
    // A trailing newline waits for the next chunk: it may be half of a paragraph break.
    function pending() { return !ended && queue.charAt(queue.length - 1) === '\n' ? queue.length - 1 : queue.length; }
    function finish() {
      settle(0, true);
      container.classList.remove('is-streaming');
      if (onEnd) { var cb = onEnd; onEnd = null; cb(); }
    }
    return {
      push: function (text) { queue += text; if (document.hidden) tick(); else schedule(); },
      end: function (cb) {
        ended = true; onEnd = cb || null;
        if (document.hidden || !(pending() || live.length)) tick(); else schedule();
      }
    };
  }

  // Composer casts its shadow only while messages scroll beneath it.
  function floatComposer(composer, sentinel) {
    if (!window.IntersectionObserver) return;
    new IntersectionObserver(function (entries) {
      composer.classList.toggle('is-floating', !entries[0].isIntersecting);
    }).observe(sentinel);
  }

  // Elapsed-time label for the working indicator. Returns a stop function.
  function elapsed(el, startedAt) {
    startedAt = startedAt || Date.now();
    function tick() {
      var s = Math.floor((Date.now() - startedAt) / 1000);
      el.textContent = s < 60 ? s + 's' : Math.floor(s / 60) + 'm ' + (s % 60) + 's';
    }
    tick();
    var id = setInterval(tick, 1000);
    return function () { clearInterval(id); };
  }

  window.ArenaUI = {
    icon: icon, icons: icons, mark: MARK, think: THINK, stream: stream, transition: transition, theme: theme,
    segmented: segmented, menu: menu, modal: modal, toast: toast,
    floatComposer: floatComposer, elapsed: elapsed
  };
})();
