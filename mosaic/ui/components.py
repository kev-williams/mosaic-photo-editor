"""Custom interface pieces built with Streamlit Components v2 (no build step, no extra package).

- crop_frame: the crop editor. Drag the frame to move it (it snaps to the photo's centre and edges;
  hold Option to move freely), drag a corner or edge to resize it (the shape is kept), arrow keys
  nudge it (Shift = bigger steps), pinch / Cmd+scroll / + and - zoom. Only the final position is
  sent to Python when you let go, so dragging is smooth and never fights with the app.
- danger_button: hold-to-confirm button for actions that delete things.
- thumb_tiles: a grid of thumbnails; click a picture to open it in the editor.
"""
from __future__ import annotations

import streamlit as st

# --------------------------------------------------------------------------- crop editor
CROP_HTML = """
<div class="mpe-crop" tabindex="0"
     aria-label="Crop frame. Drag to move, drag a handle to resize, arrow keys to nudge, pinch or Cmd+scroll to zoom.">
 <div class="mpe-stage">
  <img class="mpe-img" draggable="false" alt="">
  <div class="mpe-photo"></div>
  <div class="mpe-guide mpe-gv"></div><div class="mpe-guide mpe-gh"></div>
  <div class="mpe-frame">
    <div class="mpe-thirds"></div>
    <div class="mpe-eye"></div>
    <span class="mpe-h mpe-c" data-h="nw"></span><span class="mpe-h mpe-c" data-h="ne"></span>
    <span class="mpe-h mpe-c" data-h="sw"></span><span class="mpe-h mpe-c" data-h="se"></span>
    <span class="mpe-h mpe-e" data-h="n"></span><span class="mpe-h mpe-e" data-h="s"></span>
    <span class="mpe-h mpe-e" data-h="w"></span><span class="mpe-h mpe-e" data-h="e"></span>
    <div class="mpe-dim"></div>
  </div>
 </div>
</div>
"""

# Crop overlay modelled on Lightroom / Photoshop / Figma: a dark mask outside the frame, a thin
# frame with L-shaped corner brackets and edge bars, thirds while working, a size readout and
# magenta snap guides.
CROP_CSS = """
.mpe-crop { position: relative; overflow: hidden; margin: 0 auto; user-select: none; -webkit-user-select: none;
  touch-action: none; outline: none; background: #1E1917; border-radius: 6px;
  box-shadow: 0 0 0 1px rgba(128,110,100,.28); }
.mpe-stage { position: absolute; left: 0; top: 0; transform-origin: 0 0; }
.mpe-crop.kb:focus { box-shadow: inset 0 0 0 2px var(--st-primary-color), 0 0 0 1px rgba(128,110,100,.28); }
.mpe-img { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.mpe-photo { position: absolute; pointer-events: none; outline: 1px dashed rgba(255,255,255,.55); outline-offset: -1px; }
.mpe-frame { position: absolute; cursor: move; box-sizing: border-box; border: 1px solid rgba(255,255,255,.95);
  box-shadow: 0 0 0 9999px rgba(18, 12, 10, .62), inset 0 0 0 1px rgba(0,0,0,.25);
  transition: box-shadow .18s ease; will-change: left, top, width, height; }
.mpe-crop.working .mpe-frame { box-shadow: 0 0 0 9999px rgba(18, 12, 10, .42), inset 0 0 0 1px rgba(0,0,0,.25); }
.mpe-thirds { position: absolute; inset: 0; pointer-events: none; opacity: 0; transition: opacity .18s ease;
  background:
    linear-gradient(to right, transparent calc(33.333% - .5px), rgba(255,255,255,.5) calc(33.333% - .5px),
      rgba(255,255,255,.5) calc(33.333% + .5px), transparent calc(33.333% + .5px),
      transparent calc(66.666% - .5px), rgba(255,255,255,.5) calc(66.666% - .5px),
      rgba(255,255,255,.5) calc(66.666% + .5px), transparent calc(66.666% + .5px)),
    linear-gradient(to bottom, transparent calc(33.333% - .5px), rgba(255,255,255,.5) calc(33.333% - .5px),
      rgba(255,255,255,.5) calc(33.333% + .5px), transparent calc(33.333% + .5px),
      transparent calc(66.666% - .5px), rgba(255,255,255,.5) calc(66.666% - .5px),
      rgba(255,255,255,.5) calc(66.666% + .5px), transparent calc(66.666% + .5px)); }
.mpe-crop.working .mpe-thirds, .mpe-crop:hover .mpe-thirds { opacity: 1; }
.mpe-eye { position: absolute; left: 0; right: 0; height: 0; pointer-events: none; display: none;
  border-top: 1px dashed rgba(255,255,255,.8); }
.mpe-eye::after { content: "EYE LINE"; position: absolute; left: 6px; top: -14px; font: 600 9px/1 var(--st-font);
  color: rgba(255,255,255,.85); letter-spacing: .08em; text-shadow: 0 1px 2px rgba(0,0,0,.5); }
/* handles: generous invisible hit areas, small visible marks */
.mpe-h { position: absolute; box-sizing: border-box; z-index: 2; }
.mpe-c { width: 22px; height: 22px; }
.mpe-c::before { content: ""; position: absolute; width: 14px; height: 14px; border: 0 solid #fff;
  filter: drop-shadow(0 0 1px rgba(0,0,0,.6)); }
.mpe-c[data-h="nw"] { left: -4px; top: -4px; cursor: nwse-resize; }
.mpe-c[data-h="nw"]::before { left: 1px; top: 1px; border-left-width: 3px; border-top-width: 3px; }
.mpe-c[data-h="ne"] { right: -4px; top: -4px; cursor: nesw-resize; }
.mpe-c[data-h="ne"]::before { right: 1px; top: 1px; border-right-width: 3px; border-top-width: 3px; }
.mpe-c[data-h="sw"] { left: -4px; bottom: -4px; cursor: nesw-resize; }
.mpe-c[data-h="sw"]::before { left: 1px; bottom: 1px; border-left-width: 3px; border-bottom-width: 3px; }
.mpe-c[data-h="se"] { right: -4px; bottom: -4px; cursor: nwse-resize; }
.mpe-c[data-h="se"]::before { right: 1px; bottom: 1px; border-right-width: 3px; border-bottom-width: 3px; }
.mpe-e::before { content: ""; position: absolute; background: #fff; border-radius: 2px;
  box-shadow: 0 0 0 .5px rgba(0,0,0,.45); }
.mpe-e[data-h="n"], .mpe-e[data-h="s"] { left: 50%; width: 36px; height: 14px; margin-left: -18px; cursor: ns-resize; }
.mpe-e[data-h="n"] { top: -7px; } .mpe-e[data-h="s"] { bottom: -7px; }
.mpe-e[data-h="n"]::before, .mpe-e[data-h="s"]::before { left: 6px; right: 6px; top: 5.5px; height: 3px; }
.mpe-e[data-h="w"], .mpe-e[data-h="e"] { top: 50%; width: 14px; height: 36px; margin-top: -18px; cursor: ew-resize; }
.mpe-e[data-h="w"] { left: -7px; } .mpe-e[data-h="e"] { right: -7px; }
.mpe-e[data-h="w"]::before, .mpe-e[data-h="e"]::before { top: 6px; bottom: 6px; left: 5.5px; width: 3px; }
/* live size readout, like Figma's dimension label */
.mpe-dim { position: absolute; left: 50%; bottom: -30px; transform: translateX(-50%); padding: 3px 7px;
  border-radius: 4px; background: rgba(20,14,12,.86); color: #fff; font: 600 11px/1.2 var(--st-font);
  font-variant-numeric: tabular-nums; white-space: nowrap; pointer-events: none; opacity: 0;
  transition: opacity .15s ease; }
.mpe-frame.dim-in .mpe-dim { bottom: 8px; }
.mpe-crop.working .mpe-dim { opacity: 1; }
/* snap guides */
.mpe-guide { position: absolute; pointer-events: none; display: none; background: #FF3FA4; z-index: 3; }
.mpe-gv { top: 0; bottom: 0; width: 1px; } .mpe-gh { left: 0; right: 0; height: 1px; }
@media (prefers-reduced-motion: reduce) { .mpe-frame, .mpe-thirds, .mpe-dim { transition: none; } }
"""

CROP_JS = """
const MIN = 28, SNAP = 6;

function clampBox(b, W, H) {
  let [x0, y0, x1, y1] = b;
  const w = x1 - x0, h = y1 - y0;
  x0 = Math.min(Math.max(0, x0), W - w); y0 = Math.min(Math.max(0, y0), H - h);
  return [x0, y0, x0 + w, y0 + h];
}

function render(root, st) {
  const [x0, y0, x1, y1] = st.box;
  const frame = root.querySelector('.mpe-frame'), f = frame.style;
  f.left = x0 + 'px'; f.top = y0 + 'px'; f.width = (x1 - x0) + 'px'; f.height = (y1 - y0) + 'px';
  const eye = root.querySelector('.mpe-eye');
  if (st.data.guide) { eye.style.display = 'block'; eye.style.top = (st.data.guide * (y1 - y0)) + 'px'; }
  else eye.style.display = 'none';
  const k = st.data.scale || 1;
  root.querySelector('.mpe-dim').textContent =
    Math.round((x1 - x0) / k) + ' \\u00d7 ' + Math.round((y1 - y0) / k) + ' px';
  frame.classList.toggle('dim-in', y1 > st.data.h - 34);           // keep the readout inside the canvas
}

function guides(root, gx, gy) {
  const v = root.querySelector('.mpe-gv'), h = root.querySelector('.mpe-gh');
  v.style.display = gx == null ? 'none' : 'block'; if (gx != null) v.style.left = gx + 'px';
  h.style.display = gy == null ? 'none' : 'block'; if (gy != null) h.style.top = gy + 'px';
}

// Snap a moved box to the photo's centre lines and edges (Figma-style smart guides).
function snap(b, photo, W, H) {
  const [p0, p1, p2, p3] = photo, w = b[2] - b[0], h = b[3] - b[1];
  let dx = null, gx = null, dy = null, gy = null;
  const xs = [[(b[0] + b[2]) / 2, (p0 + p2) / 2], [b[0], p0], [b[2], p2], [(b[0] + b[2]) / 2, W / 2]];
  const ys = [[(b[1] + b[3]) / 2, (p1 + p3) / 2], [b[1], p1], [b[3], p3], [(b[1] + b[3]) / 2, H / 2]];
  for (const [a, t] of xs) if (dx == null && Math.abs(a - t) < SNAP) { dx = t - a; gx = t; }
  for (const [a, t] of ys) if (dy == null && Math.abs(a - t) < SNAP) { dy = t - a; gy = t; }
  const out = clampBox([b[0] + (dx || 0), b[1] + (dy || 0), b[2] + (dx || 0), b[3] + (dy || 0)], W, H);
  return { box: out, gx: Math.abs(out[0] - b[0] - (dx || 0)) < .5 ? gx : null,
           gy: Math.abs(out[1] - b[1] - (dy || 0)) < .5 ? gy : null };
}

function fit(root, st) {
  if (!st.data) return;
  const avail = root.parentElement.clientWidth || st.data.w;
  const z = st.zoom = Math.min(1, avail / st.data.w);
  root.style.width = (st.data.w * z) + 'px'; root.style.height = (st.data.h * z) + 'px';
  const stage = root.querySelector('.mpe-stage').style;
  stage.width = st.data.w + 'px'; stage.height = st.data.h + 'px'; stage.transform = 'scale(' + z + ')';
}

function commit(st) {
  st.seq = (st.seq || 0) + 1;
  st.pending = st.seq;
  st.setStateValue('box', { box: st.box.map(v => Math.round(v * 100) / 100), seq: st.seq });
}

// Resize keeping the shape. Corners pin the opposite corner; edges pin the opposite edge's centre.
function resize(mode, b, px, py, W, H, ratio) {
  let [x0, y0, x1, y1] = b;
  if (mode.length === 2) {
    const sx = mode.includes('e') ? 1 : -1, sy = mode.includes('s') ? 1 : -1;
    const ax = sx > 0 ? x0 : x1, ay = sy > 0 ? y0 : y1;
    const maxW = Math.min(sx > 0 ? W - ax : ax, (sy > 0 ? H - ay : ay) * ratio);
    let w = Math.max((px - ax) * sx, (py - ay) * sy * ratio);
    w = Math.min(Math.max(w, MIN), maxW);
    const h = w / ratio;
    return [sx > 0 ? ax : ax - w, sy > 0 ? ay : ay - h, sx > 0 ? ax + w : ax, sy > 0 ? ay + h : ay];
  }
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  if (mode === 'e' || mode === 'w') {
    const ax = mode === 'e' ? x0 : x1;
    const maxW = Math.min(mode === 'e' ? W - ax : ax, 2 * Math.min(cy, H - cy) * ratio);
    const w = Math.min(Math.max(mode === 'e' ? px - ax : ax - px, MIN), maxW), h = w / ratio;
    return mode === 'e' ? [ax, cy - h / 2, ax + w, cy + h / 2] : [ax - w, cy - h / 2, ax, cy + h / 2];
  }
  const ay = mode === 's' ? y0 : y1;
  const maxH = Math.min(mode === 's' ? H - ay : ay, 2 * Math.min(cx, W - cx) / ratio);
  const h = Math.min(Math.max(mode === 's' ? py - ay : ay - py, MIN / ratio), maxH), w = h * ratio;
  return mode === 's' ? [cx - w / 2, ay, cx + w / 2, ay + h] : [cx - w / 2, ay - h, cx + w / 2, ay];
}

// Zoom around a point (pinch / Cmd+scroll / + and - keys), keeping the shape and staying on the canvas.
function zoom(b, f, ox, oy, W, H, ratio) {
  const w0 = b[2] - b[0];
  let w = Math.min(Math.max(w0 * f, MIN), W, H * ratio), h = w / ratio;
  const t = w / w0;
  const x0 = ox - (ox - b[0]) * t, y0 = oy - (oy - b[1]) * t;
  return clampBox([x0, y0, x0 + w, y0 + h], W, H);
}

function init(root, st) {
  let drag = null, timer = null;
  const later = () => { clearTimeout(timer); timer = setTimeout(() => { root.classList.remove('working'); commit(st); }, 380); };
  const pt = e => { const r = root.getBoundingClientRect(), z = st.zoom || 1;
                    return [(e.clientX - r.left) / z, (e.clientY - r.top) / z]; };
  const down = e => {
    if (e.button !== 0) return;
    const frame = root.querySelector('.mpe-frame');
    const h = e.target.dataset ? e.target.dataset.h : null;
    if (!h && !frame.contains(e.target)) return;
    e.preventDefault(); root.classList.remove('kb'); root.focus({ preventScroll: true });
    drag = { mode: h || 'move', p: pt(e), box: st.box.slice() };
    root.classList.add('working');
    root.setPointerCapture(e.pointerId);
  };
  const move = e => {
    if (!drag) return;
    const [px, py] = pt(e), W = st.data.w, H = st.data.h;
    const [x0, y0, x1, y1] = drag.box;
    if (drag.mode === 'move') {
      const dx = px - drag.p[0], dy = py - drag.p[1];
      const moved = clampBox([x0 + dx, y0 + dy, x1 + dx, y1 + dy], W, H);
      const s = e.altKey ? { box: moved, gx: null, gy: null } : snap(moved, st.data.photo, W, H);
      st.box = s.box; guides(root, s.gx, s.gy);
    } else {
      st.box = resize(drag.mode, drag.box, px, py, W, H, st.data.ratio);
    }
    render(root, st);
  };
  const up = () => {
    if (!drag) return;
    const moved = st.box.some((v, i) => Math.abs(v - drag.box[i]) > 0.5);
    drag = null; root.classList.remove('working'); guides(root, null, null);
    if (moved) commit(st);
  };
  const key = e => {
    const W = st.data.w, H = st.data.h, b = st.box;
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (d) {
      const s = e.shiftKey ? 10 : 1;
      st.box = clampBox([b[0] + d[0] * s, b[1] + d[1] * s, b[2] + d[0] * s, b[3] + d[1] * s], W, H);
    } else if (e.key === '+' || e.key === '=' || e.key === '-' || e.key === '_') {
      const f = (e.key === '-' || e.key === '_') ? 1 / 0.96 : 0.96;
      st.box = zoom(b, f, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, W, H, st.data.ratio);
    } else return;
    e.preventDefault();
    root.classList.add('working', 'kb'); render(root, st); later();
  };
  const wheel = e => {
    if (!(e.ctrlKey || e.metaKey || e.altKey)) return;           // plain scrolling still scrolls the page
    e.preventDefault();
    const [px, py] = pt(e), b = st.box;
    const f = Math.exp(Math.max(-0.25, Math.min(0.25, e.deltaY * (e.ctrlKey ? 0.01 : 0.002))));
    const ox = Math.min(Math.max(px, b[0]), b[2]), oy = Math.min(Math.max(py, b[1]), b[3]);
    st.box = zoom(b, f, ox, oy, st.data.w, st.data.h, st.data.ratio);
    root.classList.add('working'); render(root, st); later();
  };
  root.addEventListener('pointerdown', down);
  root.addEventListener('pointermove', move);
  root.addEventListener('pointerup', up);
  root.addEventListener('pointercancel', up);
  root.addEventListener('keydown', key);
  root.addEventListener('wheel', wheel, { passive: false });
  // fit the canvas to its column: the editor works in canvas pixels and is scaled for display
  const ro = new ResizeObserver(() => fit(root, st));
  ro.observe(root.parentElement);
  st.teardown = () => {
    clearTimeout(timer); ro.disconnect();
    root.removeEventListener('pointerdown', down); root.removeEventListener('pointermove', move);
    root.removeEventListener('pointerup', up); root.removeEventListener('pointercancel', up);
    root.removeEventListener('keydown', key); root.removeEventListener('wheel', wheel);
  };
}

export default function (component) {
  const { parentElement, data, setStateValue } = component;
  const root = parentElement.querySelector('.mpe-crop');
  if (!root || !data) return;
  let st = root.__mpe;
  if (!st) { st = root.__mpe = {}; init(root, st); }
  st.setStateValue = setStateValue;
  st.data = data;
  fit(root, st);
  const img = root.querySelector('.mpe-img');
  if (img.getAttribute('src') !== data.img) img.setAttribute('src', data.img);
  const ph = root.querySelector('.mpe-photo').style, [p0, p1, p2, p3] = data.photo;
  const padded = p0 > 0.5 || p1 > 0.5 || p2 < data.w - 0.5 || p3 < data.h - 0.5;
  ph.display = padded ? 'block' : 'none';
  ph.left = p0 + 'px'; ph.top = p1 + 'px'; ph.width = (p2 - p0) + 'px'; ph.height = (p3 - p1) + 'px';
  const incoming = JSON.stringify(data.box);
  const answered = st.pending && data.seq >= st.pending;
  if (answered) st.pending = null;
  // never yank the frame away while the user is still working on it
  if (!root.classList.contains('working') && (incoming !== st.lastIncoming || answered || !st.box)) {
    st.lastIncoming = incoming;
    st.box = data.box.slice();
  }
  render(root, st);
  return () => st.teardown && st.teardown();
}
"""

_crop_component = st.components.v2.component("mpe_crop_frame", html=CROP_HTML, css=CROP_CSS, js=CROP_JS)


def crop_frame(key: str, img_data_url: str, size, box, ratio: float, photo, guide: float | None,
               seq: int, on_change, scale: float = 1.0):
    """Render the crop editor. box/photo are (x0, y0, x1, y1) in display pixels.
    on_change runs (before the rerun) when the user lets go of the frame; read the new box with
    crop_frame_value(key)."""
    w, h = size
    return _crop_component(
        key=key, width="stretch", on_box_change=on_change,
        data={"img": img_data_url, "w": w, "h": h, "box": [float(v) for v in box], "ratio": float(ratio),
              "photo": [float(v) for v in photo], "guide": guide, "seq": seq, "scale": float(scale)})


def crop_frame_value(key: str):
    """The last box the user set: {"box": [...], "seq": n} or None."""
    state = st.session_state.get(key)
    if state is None:
        return None
    val = state.get("box") if hasattr(state, "get") else getattr(state, "box", None)
    return val if isinstance(val, dict) and "box" in val else None


# --------------------------------------------------------------------------- light / dark switch
THEME_HTML = """
<button class="mpe-theme" type="button">
  <svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/>
    <path d="M12 2.5v2.2M12 19.3v2.2M4.6 4.6l1.6 1.6M17.8 17.8l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.6 19.4l1.6-1.6M17.8 6.2l1.6-1.6"/></svg>
  <svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 14.6A8.3 8.3 0 0 1 9.4 3.8a8.3 8.3 0 1 0 10.8 10.8z"/></svg>
</button>
"""

THEME_CSS = """
.mpe-theme { position: relative; width: 34px; height: 34px; border-radius: 999px; cursor: pointer; padding: 0;
  display: grid; place-items: center; border: 1px solid var(--st-border-color);
  background: var(--st-secondary-background-color); color: var(--st-text-color);
  transition: background .15s ease, border-color .15s ease, transform .2s cubic-bezier(.3,1.4,.5,1); }
.mpe-theme:hover { border-color: var(--st-primary-color); color: var(--st-primary-color); }
.mpe-theme:active { transform: scale(.92); }
.mpe-theme:focus-visible { outline: 2px solid var(--st-primary-color); outline-offset: 2px; }
.mpe-theme svg { grid-area: 1 / 1; width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round; transition: opacity .2s ease, transform .35s cubic-bezier(.3,1.3,.5,1); }
.mpe-theme .sun circle { fill: currentColor; stroke: none; }
.mpe-theme .moon { fill: currentColor; stroke: none; }
.mpe-theme[data-mode="light"] .sun, .mpe-theme[data-mode="dark"] .moon { opacity: 0; transform: rotate(-60deg) scale(.6); }
@media (prefers-reduced-motion: reduce) { .mpe-theme, .mpe-theme svg { transition: none; } }
"""

THEME_JS = """
const KEY = `stActiveTheme-${window.location.pathname}-v2`;

function apply(mode, data) {
  document.documentElement.dataset.mpeTheme = mode;
  // Streamlit's host-message API switches the theme live, without reloading the page
  window.postMessage({ stCommVersion: 1, type: 'SET_CUSTOM_THEME_CONFIG', themeName: 'mosaic-' + mode,
                       themeInfo: data[mode] }, '*');
  try { localStorage.setItem(KEY, JSON.stringify(mode === 'dark' ? 'Dark' : 'Light')); } catch (e) {}
}

export default function (component) {
  const { parentElement, data, setStateValue } = component;
  const btn = parentElement.querySelector('.mpe-theme');
  if (!btn || !data) return;
  const set = mode => {
    btn.dataset.mode = mode;
    btn.title = mode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
    btn.setAttribute('aria-label', btn.title);
  };
  if (btn.__mode !== data.mode) { btn.__mode = data.mode; set(data.mode); apply(data.mode, data); }
  btn.onclick = () => {
    const mode = btn.dataset.mode === 'dark' ? 'light' : 'dark';
    btn.__mode = mode; set(mode); apply(mode, data);
    setStateValue('mode', mode);
  };
}
"""

_theme_component = st.components.v2.component("mpe_theme_toggle", html=THEME_HTML, css=THEME_CSS, js=THEME_JS)


def theme_toggle(mode: str, light: dict, dark: dict, on_change):
    """Sun / moon button that switches the page between the light and dark themes."""
    return _theme_component(key="mpe-theme", data={"mode": mode, "light": light, "dark": dark},
                            on_mode_change=on_change)


# --------------------------------------------------------------------------- hold-to-confirm button
DANGER_HTML = """
<button class="mpe-danger" type="button">
  <span class="mpe-fill"></span>
  <svg class="mpe-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>
  <span class="mpe-label"></span>
</button>
<div class="mpe-sub"></div>
"""

DANGER_CSS = """
.mpe-danger { position: relative; overflow: hidden; width: 100%; min-height: 2.6rem; padding: .45rem .9rem;
  display: flex; align-items: center; justify-content: center; gap: .5rem; cursor: pointer;
  border-radius: var(--st-button-radius, .6rem); border: 1px solid var(--st-red-color);
  background: var(--st-background-color); color: var(--st-red-color);
  font: 600 .875rem/1.2 var(--st-font); transition: transform .15s ease, background .2s ease; }
.mpe-danger:hover { background: var(--st-red-background-color); }
.mpe-danger:active:not(:disabled) { transform: scale(.985); }
.mpe-danger:disabled { cursor: not-allowed; opacity: .55; }
.mpe-danger.holding { animation: mpe-pulse .6s ease-in-out infinite; }
.mpe-danger.done { background: var(--st-red-color); color: #fff; }
.mpe-fill { position: absolute; inset: 0; width: 0; background: var(--st-red-color); opacity: .22; pointer-events: none; }
.mpe-icon { width: 1.05rem; height: 1.05rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round;
  stroke-linejoin: round; position: relative; }
.mpe-label { position: relative; }
.mpe-sub { margin-top: .3rem; font: .75rem/1.35 var(--st-font); color: var(--st-text-color); opacity: .65; }
@keyframes mpe-pulse { 0%, 100% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--st-red-color) 45%, transparent); }
  50% { box-shadow: 0 0 0 6px transparent; } }
"""

DANGER_JS = """
export default function ({ parentElement, setTriggerValue, data }) {
  const HOLD = (data && data.hold_ms) || 1500;
  const btn = parentElement.querySelector('.mpe-danger');
  const fill = parentElement.querySelector('.mpe-fill');
  const label = parentElement.querySelector('.mpe-label');
  const sub = parentElement.querySelector('.mpe-sub');
  const idle = (data && data.label) || 'Hold to delete';
  label.textContent = idle;
  sub.textContent = (data && data.help) || '';
  btn.disabled = !!(data && data.disabled);
  if (btn.__mpeBound) return;
  btn.__mpeBound = true;
  let start = null, raf = null, cool = false;
  const tick = () => {
    if (!start) return;
    const p = Math.min((Date.now() - start) / HOLD, 1);
    fill.style.width = (p * 100) + '%';
    if (p >= 1) fire(); else raf = requestAnimationFrame(tick);
  };
  const begin = e => {
    if (cool || btn.disabled) return;
    if (e && e.cancelable) e.preventDefault();
    start = Date.now(); btn.classList.add('holding');
    label.textContent = (btn.__data && btn.__data.holding) || 'Keep holding...';
    raf = requestAnimationFrame(tick);
  };
  const cancel = () => {
    if (cool) return;
    start = null; btn.classList.remove('holding'); fill.style.width = '0';
    label.textContent = (btn.__data && btn.__data.label) || idle;
    if (raf) cancelAnimationFrame(raf);
  };
  const fire = () => {
    cancelAnimationFrame(raf); start = null; cool = true;
    btn.classList.remove('holding'); btn.classList.add('done');
    label.textContent = (btn.__data && btn.__data.done) || 'Done';
    setTriggerValue('confirmed', true);
    setTimeout(() => { cool = false; btn.classList.remove('done'); fill.style.width = '0';
      label.textContent = (btn.__data && btn.__data.label) || idle; }, 1600);
  };
  btn.addEventListener('mousedown', begin);
  btn.addEventListener('mouseup', cancel);
  btn.addEventListener('mouseleave', cancel);
  btn.addEventListener('touchstart', begin, { passive: false });
  btn.addEventListener('touchend', cancel);
  btn.addEventListener('touchcancel', cancel);
  btn.addEventListener('keydown', e => { if ((e.key === ' ' || e.key === 'Enter') && !start) begin(e); });
  btn.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') cancel(); });
}
"""

DANGER_JS = DANGER_JS.replace(
    "  btn.disabled = !!(data && data.disabled);\n",
    "  btn.disabled = !!(data && data.disabled);\n  btn.__data = data;\n")

_danger_component = st.components.v2.component("mpe_danger_button", html=DANGER_HTML, css=DANGER_CSS, js=DANGER_JS)


def danger_button(key: str, label: str, on_confirm, help: str = "", done: str = "Done",
                  disabled: bool = False, hold_ms: int = 1500):
    """Hold-to-confirm button. on_confirm runs once the button has been held for hold_ms."""
    return _danger_component(
        key=key, width="stretch", on_confirmed_change=on_confirm,
        data={"label": label, "holding": "Keep holding...", "done": done, "help": help,
              "disabled": disabled, "hold_ms": hold_ms})


# --------------------------------------------------------------------------- clickable thumbnails
GRID_HTML = '<div class="mpe-grid" role="list"></div>'

GRID_CSS = """
.mpe-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(var(--mpe-min, 140px), 1fr));
  gap: 18px 14px; }
.mpe-tile { position: relative; display: flex; flex-direction: column; justify-content: flex-start; align-self: start;
  width: 100%; padding: 0; margin: 0; border: 0; background: none;
  text-align: left; font: inherit; color: var(--st-text-color); cursor: pointer; }
.mpe-tile.static { cursor: default; }
.mpe-tile:focus-visible { outline: none; }
.mpe-pic { position: relative; aspect-ratio: var(--mpe-aspect, 2 / 3); border-radius: 8px; overflow: hidden;
  background: #FFF1E9; box-shadow: 0 0 0 1px #E3C3B4; transition: box-shadow .15s ease, transform .15s ease; }
.mpe-pic img { display: block; width: 100%; height: 100%; object-fit: contain; }
.mpe-tile:not(.static):hover .mpe-pic, .mpe-tile:focus-visible .mpe-pic {
  box-shadow: 0 0 0 2px var(--st-primary-color); transform: translateY(-2px); }
.mpe-tile.sel .mpe-pic { box-shadow: 0 0 0 3px var(--st-primary-color); }
.mpe-over { position: absolute; left: 0; right: 0; bottom: 0; padding: 18px 8px 7px; color: #fff;
  font: 600 .72rem/1.2 var(--st-font); background: linear-gradient(rgba(43,20,14,0), rgba(43,20,14,.7));
  opacity: 0; transition: opacity .15s ease; pointer-events: none; }
.mpe-tile:not(.static):hover .mpe-over, .mpe-tile:focus-visible .mpe-over { opacity: 1; }
.mpe-chip { position: absolute; top: 6px; right: 6px; padding: 4px 7px; border-radius: 999px;
  font: 700 .66rem/1 var(--st-font); letter-spacing: .02em; color: #fff; background: #B45309;
  box-shadow: 0 1px 3px rgba(0,0,0,.25); }
.mpe-chip.man { background: var(--st-primary-color); }
.mpe-seen { position: absolute; top: 6px; left: 6px; width: 1.25rem; height: 1.25rem; border-radius: 50%;
  display: flex; align-items: center; justify-content: center; background: #D97706; color: #fff;
  font: 800 .78rem/1 var(--st-font); box-shadow: 0 0 0 3px rgba(217,119,6,.25); cursor: help; }
.mpe-t { margin-top: .45rem; font: 600 .78rem/1.3 var(--st-font); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.mpe-l { font: .74rem/1.35 var(--st-font); color: #6B5650; }
.mpe-l.warn { color: #9A3412; font-weight: 600; }
.mpe-l.man { color: var(--st-primary-color); font-weight: 600; }
"""

GRID_JS = """
export default function ({ parentElement, data, setTriggerValue }) {
  const grid = parentElement.querySelector('.mpe-grid');
  grid.style.setProperty('--mpe-min', (data.min || 140) + 'px');
  grid.style.setProperty('--mpe-aspect', data.aspect || '2 / 3');
  const sig = JSON.stringify([data.items.map(i => [i.id, i.src.length, i.label, i.warn, i.manual, i.seen, i.selected]),
                              data.clickable, data.hint]);
  if (grid.__sig !== sig) {
    grid.__sig = sig;
    grid.replaceChildren();
    for (const it of data.items) {
      const tile = document.createElement(data.clickable ? 'button' : 'div');
      tile.className = 'mpe-tile' + (data.clickable ? '' : ' static') + (it.selected ? ' sel' : '');
      tile.setAttribute('role', 'listitem');
      if (data.clickable) { tile.type = 'button'; tile.dataset.id = it.id; tile.title = (data.hint || '') + ': ' + it.title; }
      const pic = document.createElement('div'); pic.className = 'mpe-pic';
      const img = document.createElement('img'); img.src = it.src; img.alt = it.title; img.loading = 'lazy';
      pic.appendChild(img);
      if (it.seen) { const s = document.createElement('span'); s.className = 'mpe-seen'; s.textContent = '!';
        s.title = it.seen; pic.appendChild(s); }
      if (it.warn) { const c = document.createElement('span'); c.className = 'mpe-chip'; c.textContent = 'Check';
        pic.appendChild(c); }
      else if (it.manual) { const c = document.createElement('span'); c.className = 'mpe-chip man';
        c.textContent = 'Adjusted'; pic.appendChild(c); }
      if (data.clickable) { const o = document.createElement('div'); o.className = 'mpe-over';
        o.textContent = data.hint || ''; pic.appendChild(o); }
      const t = document.createElement('div'); t.className = 'mpe-t'; t.textContent = it.title; t.title = it.title;
      const l = document.createElement('div');
      l.className = 'mpe-l' + (it.warn ? ' warn' : it.manual ? ' man' : ''); l.textContent = it.label;
      tile.append(pic, t, l);
      grid.appendChild(tile);
    }
  }
  grid.__data = data;
  if (!grid.__bound) {
    grid.__bound = true;
    grid.addEventListener('click', e => {
      const tile = e.target.closest('button.mpe-tile');
      if (!tile || !grid.contains(tile)) return;
      setTriggerValue('clicked', tile.dataset.id);
      const target = grid.__data && grid.__data.scroll_to;
      if (target) {
        let tries = 0;
        const go = () => {
          const el = document.querySelector(target);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
          else if (++tries < 15) setTimeout(go, 150);
        };
        setTimeout(go, 250);
      }
    });
  }
}
"""

_grid_component = st.components.v2.component("mpe_thumb_grid", html=GRID_HTML, css=GRID_CSS, js=GRID_JS)


def thumb_tiles(key: str, items: list[dict], on_click=None, min_px: int = 140, aspect: str = "2 / 3",
                hint: str = "Click to adjust", scroll_to: str | None = None):
    """Grid of thumbnails. items: dict(id, src (data URL), title, label, warn, manual, seen (tooltip text or ""),
    selected). When on_click is given, clicking a picture runs it; read the id with thumb_clicked(key)."""
    return _grid_component(
        key=key, width="stretch", on_clicked_change=on_click or (lambda: None),
        data={"items": items, "min": min_px, "aspect": aspect, "clickable": on_click is not None,
              "hint": hint, "scroll_to": scroll_to})


def thumb_clicked(key: str):
    state = st.session_state.get(key)
    if state is None:
        return None
    return state.get("clicked") if hasattr(state, "get") else getattr(state, "clicked", None)
