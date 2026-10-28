/**
 * Tiny deterministic motion engine for the Motion Moves previews: every preview is draw(g, t) with t in [0,1)
 * over one loop. Easing follows After Effects' graph editor vocabulary (bezier influence, overshoot, springs).
 * One shared ticker drives every visible card (IntersectionObserver), so 60 previews cost one rAF.
 */
export type Ease = (x: number) => number;

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
/** Normalised progress of t inside [a, b]. */
export const seg = (t: number, a: number, b: number) => clamp((t - a) / (b - a));

export function bezier(x1: number, y1: number, x2: number, y2: number): Ease {
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx, cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const X = (t: number) => ((ax * t + bx) * t + cx) * t, Y = (t: number) => ((ay * t + by) * t + cy) * t;
  return (x) => { if (x <= 0) return 0; if (x >= 1) return 1; let lo = 0, hi = 1, t = x;
    for (let i = 0; i < 22; i++) { t = (lo + hi) / 2; if (X(t) < x) lo = t; else hi = t; } return Y(t); };
}
/** AE-style easy ease with influence % (33 = Easy Ease, 80+ = strong). */
export const easyEase = (inf = 0.75) => bezier(inf, 0, 1 - inf, 1);
export const E = {
  linear: (x: number) => x,
  out: bezier(0.16, 1, 0.3, 1),        // expo-ish out: snappy arrivals
  in: bezier(0.7, 0, 0.84, 0),
  inOut: bezier(0.77, 0, 0.175, 1),    // committed in-out (camera)
  easy: easyEase(0.33),
  strong: easyEase(0.8),
  back: (x: number) => { const c = 1.70158; const y = x - 1; return 1 + (c + 1) * y * y * y + c * y * y; },
  quadIn: (x: number) => x * x,
};
/** Damped spring step response (stiffness k, damping c, mass 1). Overshoots when under-damped. */
export function spring(dt: number, k = 220, c = 18) {
  if (dt <= 0) return 0;
  const w0 = Math.sqrt(k), z = c / (2 * w0);
  if (z >= 1) return 1 - (1 + w0 * dt) * Math.exp(-w0 * dt);
  const wd = w0 * Math.sqrt(1 - z * z), e = Math.exp(-z * w0 * dt);
  return 1 - e * (Math.cos(wd * dt) + (z * w0 / wd) * Math.sin(wd * dt));
}
/** Impulse response, peak ≈ 1: squash on impact. */
export function kick(dt: number, k = 220, c = 18) {
  if (dt <= 0) return 0;
  const w0 = Math.sqrt(k), z = Math.min(c / (2 * w0), 0.99), wd = w0 * Math.sqrt(1 - z * z);
  const peak = Math.exp(-z * w0 * (Math.atan(wd / (z * w0)) / wd)) * Math.sin(Math.atan(wd / (z * w0)));
  return (Math.exp(-z * w0 * dt) * Math.sin(wd * dt)) / peak;
}
export function rng(seed: number) { let a = seed | 0; return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
/** Smooth value noise in [-1,1] (for wiggle()). */
export function noise1(x: number, seed = 1) {
  const h = (n: number) => { const s = Math.sin(n * 127.1 + seed * 311.7) * 43758.5453; return (s - Math.floor(s)) * 2 - 1; };
  const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(h(i), h(i + 1), u);
}
/** AE wiggle(freq, amp). */
export const wiggle = (t: number, freq: number, amp: number, seed = 1) => noise1(t * freq, seed) * amp;

export interface Pal { bg: string; fg: string; a: string; b: string; c: string; mute: string; line: string; display: string; mono: string }
export interface G { ctx: CanvasRenderingContext2D; w: number; h: number; p: Pal }
export type Draw = (g: G, t: number) => void;

// ---------- drawing helpers ----------
export function rr(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const m = Math.max(0, Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2));
  ctx.beginPath(); ctx.roundRect(x, y, w, h, m);
}
export function txt(g: G, s: string, x: number, y: number, size: number, opts: { color?: string; weight?: number; align?: CanvasTextAlign; font?: string; track?: number } = {}) {
  const { ctx } = g;
  ctx.font = `${opts.weight ?? 800} ${size}px ${opts.font ?? g.p.display}`;
  ctx.fillStyle = opts.color ?? g.p.fg; ctx.textAlign = opts.align ?? "center"; ctx.textBaseline = "middle";
  if (opts.track) (ctx as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = `${opts.track}px`;
  ctx.fillText(s, x, y);
  if (opts.track) (ctx as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = "0px";
}
/** Per-character layout: returns x centres for a string set at size, centred on cx. */
export function charXs(g: G, s: string, cx: number, size: number, weight = 800, track = 0) {
  const { ctx } = g; ctx.font = `${weight} ${size}px ${g.p.display}`;
  const ws = [...s].map((ch) => ctx.measureText(ch).width + track), tot = ws.reduce((a, b) => a + b, 0) - track;
  let x = cx - tot / 2; return ws.map((w) => { const c = x + (w - track) / 2; x += w; return c; });
}
export function with_(ctx: CanvasRenderingContext2D, f: () => void) { ctx.save(); f(); ctx.restore(); }

// ---------- shared ticker ----------
type Card = { el: HTMLCanvasElement; draw: Draw; dur: number; visible: boolean; pal: () => Pal; offset: number; id: string; failed?: boolean };
const cards = new Set<Card>();
let raf = 0;
const reduced = () => typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

function paint(c: Card, now: number) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2), r = c.el.getBoundingClientRect();
  const w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
  if (c.el.width !== w * dpr || c.el.height !== h * dpr) { c.el.width = w * dpr; c.el.height = h * dpr; }
  const ctx = c.el.getContext("2d"); if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const p = c.pal();
  ctx.clearRect(0, 0, w, h); ctx.fillStyle = p.bg; ctx.fillRect(0, 0, w, h);
  const t = reduced() ? 0.62 : (((now / 1000 + c.offset) % c.dur) / c.dur);
  ctx.save();
  try { if (!c.failed) c.draw({ ctx, w, h, p }, t); }
  catch (e) { c.failed = true; console.warn(`motion preview "${c.id}" failed`, e); }   // one bad preview never stops the ticker
  ctx.restore();
}
function loop(now: number) {
  raf = 0;
  let any = false;
  for (const c of cards) if (c.visible) { paint(c, now); any = true; }
  if (any && !reduced()) raf = requestAnimationFrame(loop);
}
const io = typeof IntersectionObserver !== "undefined" ? new IntersectionObserver((es) => {
  for (const e of es) for (const c of cards) if (c.el === e.target) c.visible = e.isIntersecting;
  if (!raf) raf = requestAnimationFrame(loop);
}) : null;

export function mount(el: HTMLCanvasElement, draw: Draw, dur: number, pal: () => Pal, offset = 0, id = "") {
  const c: Card = { el, draw, dur, visible: !io, pal, offset, id };
  cards.add(c); io?.observe(el);
  paint(c, performance.now());
  if (!raf) raf = requestAnimationFrame(loop);
  return () => { cards.delete(c); io?.unobserve(el); };
}

export function studioPal(accent?: string[]): Pal {
  const cs = getComputedStyle(document.documentElement), v = (n: string, d: string) => cs.getPropertyValue(n).trim() || d;
  return {
    bg: "#0c0c12", fg: v("--color-fg", "#f5f2ec"), a: accent?.[0] ?? v("--color-marigold", "#ff8a1f"),
    b: accent?.[1] ?? v("--color-peacock", "#22c7b5"), c: accent?.[2] ?? v("--color-rose", "#ff4d6a"),
    mute: v("--color-mute", "#6d6b77"), line: "rgba(255,255,255,.1)",
    display: v("--font-display", "system-ui"), mono: v("--font-mono", "monospace"),
  };
}
