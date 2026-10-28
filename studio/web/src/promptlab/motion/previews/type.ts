import { E, charXs, clamp, lerp, rng, seg, spring, txt, with_, type Draw, type G } from "../engine";

const WORD = "MOTION";
const chars = (g: G, s: string, size: number, f: (ch: string, x: number, i: number, n: number) => void, track = 0) =>
  charXs(g, s, g.w / 2, size, 800, track).forEach((x, i, a) => f(s[i], x, i, a.length));

/** Kinetic type previews (Text Animator thinking: one property animator + a range selector over characters). */
export const type: Record<string, Draw> = {
  // Range selector by character: Position Y 120% + Rotation X −90° → 0, 50 ms each, back-out 1.6.
  "char-hinge": (g, t) => {
    const size = g.h * 0.3;
    chars(g, WORD, size, (ch, x, i) => {
      const e = clamp(E.back(seg(t, 0.06 + i * 0.05, 0.36 + i * 0.05)), 0, 1.15), sy = Math.abs(Math.cos((1 - Math.min(e, 1)) * Math.PI / 2));
      with_(g.ctx, () => { g.ctx.beginPath(); g.ctx.rect(0, g.h * 0.2, g.w, g.h * 0.5); g.ctx.clip();
        g.ctx.translate(x, g.h / 2 + (1 - e) * size * 0.9); g.ctx.scale(1, Math.max(0.02, sy)); txt(g, ch, 0, 0, size); });
    });
  },
  // Randomize Order + Skew: letters rise 130% with 10° skew in a seeded random order.
  "char-random-rise": (g, t) => {
    const size = g.h * 0.3, r = rng(5), order = [...WORD].map((_, i) => ({ i, k: r() })).sort((a, b) => a.k - b.k).map((o) => o.i);
    chars(g, WORD, size, (ch, x, i) => {
      const e = E.out(seg(t, 0.06 + order.indexOf(i) * 0.04, 0.4 + order.indexOf(i) * 0.04));
      with_(g.ctx, () => { g.ctx.beginPath(); g.ctx.rect(0, g.h * 0.2, g.w, g.h * 0.48); g.ctx.clip();
        g.ctx.translate(x, g.h / 2 + (1 - e) * size * 1.2); g.ctx.transform(1, 0, Math.tan((1 - e) * 0.18), 1, 0, 0); txt(g, ch, 0, 0, size); });
    });
  },
  // Zoom-blur slam from the centre outwards: scale 5 → 1, blur 20 → 0, 40 ms each, then a 4-frame settle.
  "char-slam": (g, t) => {
    const size = g.h * 0.28, mid = (WORD.length - 1) / 2;
    chars(g, WORD, size, (ch, x, i) => {
      const e = E.out(seg(t, 0.08 + Math.abs(i - mid) * 0.04, 0.3 + Math.abs(i - mid) * 0.04));
      with_(g.ctx, () => { g.ctx.globalAlpha = clamp(e * 3); g.ctx.filter = `blur(${(1 - e) * 10}px)`; g.ctx.translate(x, g.h / 2); g.ctx.scale(lerp(5, 1, e), lerp(5, 1, e)); txt(g, ch, 0, 0, size, { color: i === 2 ? g.p.a : g.p.fg }); });
    });
  },
  // Word swap: the old word exits up and the new one enters from below inside one mask, 2-frame blur on the swap.
  "word-swap-mask": (g, t) => {
    const { ctx, w, h } = g, words = ["FAST", "SHARP", "BOLD"], k = t * 3, i = Math.floor(k), f = E.inOut(seg(k - i, 0.55, 0.9));
    txt(g, "make it", w / 2, h * 0.3, h * 0.13, { weight: 600, color: g.p.mute });
    with_(ctx, () => { ctx.beginPath(); ctx.rect(0, h * 0.42, w, h * 0.32); ctx.clip(); ctx.filter = f > 0.05 && f < 0.95 ? "blur(1.5px)" : "none";
      txt(g, words[i % 3], w / 2, h * 0.58 - f * h * 0.32, h * 0.26, { color: g.p.a }); txt(g, words[(i + 1) % 3], w / 2, h * 0.58 + (1 - f) * h * 0.32, h * 0.26, { color: g.p.a }); });
  },
  // Scale-crop: one word scales until it is cropped by the frame edges (fills edge to edge on the drop).
  "scale-crop": (g, t) => {
    const e = E.inOut(seg(t, 0.15, 0.55)), s = lerp(1, 3.4, e);
    g.ctx.translate(g.w / 2, g.h / 2); g.ctx.scale(s, s); txt(g, "BIG", 0, 0, g.h * 0.24, { color: e > 0.5 ? g.p.a : g.p.fg });
  },
  // Variable-width stretch from the centre letter outwards (font-variation wdth 100 → 62 → 100), baseline locked.
  "elastic-width": (g, t) => {
    const size = g.h * 0.3, mid = (WORD.length - 1) / 2;
    chars(g, WORD, size, (ch, x, i) => {
      const d = Math.abs(i - mid), wave = Math.sin(clamp((t - 0.1 - d * 0.06) / 0.45) * Math.PI);
      with_(g.ctx, () => { g.ctx.translate(x, g.h * 0.66); g.ctx.scale(1 - wave * 0.3, 1 + wave * (0.55 - d * 0.12)); txt(g, ch, 0, -size * 0.36, size); });
    });
  },
  // Text as alpha matte: an outlined word fills bottom-up as a colour field rises through the letters.
  "type-matte-fill": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.1, 0.7)), size = h * 0.42;
    ctx.font = `900 ${size}px ${p.display}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.strokeStyle = p.fg; ctx.lineWidth = 1.5; ctx.strokeText("FILL", w / 2, h / 2);
    with_(ctx, () => { ctx.beginPath(); ctx.rect(0, lerp(h * 0.75, h * 0.25, e), w, h); ctx.clip(); txt(g, "FILL", w / 2, h / 2, size, { weight: 900, color: p.a }); });
  },
  // Kinetic stack: each new word slams in and pushes the stack down; the one before shrinks.
  "kinetic-stack": (g, t) => {
    const { h } = g, ws = ["WE", "BUILD", "THINGS"], n = ws.length;
    ws.forEach((s, i) => {
      const e = spring(t - 0.08 - i * 0.18, 320, 22), push = ws.slice(i + 1).reduce((a, _, j) => a + spring(t - 0.08 - (i + 1 + j) * 0.18, 320, 22), 0);
      const size = h * lerp(0.26, 0.16, Math.min(1, push));
      g.ctx.save(); g.ctx.globalAlpha = clamp(e * 2); g.ctx.translate(lerp(-g.w * 0.6, 0, e), 0);
      txt(g, s, g.w / 2, h * (0.26 + i * 0.25) - (n - 1 - i) * 0 + (1 - Math.min(1, push)) * 0, size, { color: i === n - 1 ? g.p.a : g.p.fg }); g.ctx.restore();
    });
  },
  // Text on a path: a phrase travels along a curve (First Margin animated), letters rotate to the tangent.
  "text-on-path": (g, t) => {
    const { ctx, w, h, p } = g, s = "ALONG THE CURVE ", size = h * 0.11;
    ctx.strokeStyle = p.line; ctx.lineWidth = 1.5; ctx.beginPath();
    const P = (u: number) => [lerp(w * 0.05, w * 0.95, u), h * 0.55 - Math.sin(u * Math.PI * 1.6) * h * 0.22] as const;
    for (let u = 0; u <= 1.001; u += 0.02) { const [x, y] = P(u); u === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y); } ctx.stroke();
    ctx.font = `800 ${size}px ${p.display}`;
    [...s].forEach((ch, i) => { const u = (i * 0.055 + t * 0.6) % 1.1; if (u > 1) return; const [x, y] = P(u), [x2, y2] = P(Math.min(1, u + 0.01));
      with_(ctx, () => { ctx.translate(x, y); ctx.rotate(Math.atan2(y2 - y, x2 - x)); txt(g, ch, 0, -size * 0.4, size, { color: i % 6 === 0 ? p.a : p.fg }); }); });
  },
  // Tracking breathe: letter-spacing opens from tight to wide with a long ease (editorial, luxury).
  "tracking-breathe": (g, t) => {
    const e = Math.sin(seg(t, 0.05, 0.95) * Math.PI), tr = lerp(-2, g.h * 0.09, E.easy(e));
    chars(g, "LUXE", g.h * 0.26, (ch, x) => txt(g, ch, x, g.h / 2, g.h * 0.26, { weight: 500 }), tr);
  },
};
