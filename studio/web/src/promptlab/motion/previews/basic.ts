import { E, charXs, clamp, kick, lerp, rr, seg, spring, txt, wiggle, with_, type Draw } from "../engine";

/** Enter / exit / emphasis previews. t ∈ [0,1) is one loop; most moves play in, hold, then reset. */
export const basic: Record<string, Draw> = {
  // Trim Paths: stroke draws on (start 0 → end 100%), then the fill pops in behind it.
  "trim-path-draw": ({ ctx, w, h, p }, t) => {
    const cx = w / 2, cy = h / 2, r = h * 0.28, d = E.out(seg(t, 0.05, 0.5));
    ctx.lineWidth = 3; ctx.strokeStyle = p.a; ctx.lineCap = "round";
    ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + d * Math.PI * 2); ctx.stroke();
    const f = spring(t - 0.5, 260, 20) * (1 - seg(t, 0.9, 1));
    with_(ctx, () => { ctx.globalAlpha = clamp(f); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(cx, cy, r * 0.82 * f, 0, Math.PI * 2); ctx.fill(); });
  },
  // Track matte: a bar sweeps across; the word exists only inside the bar's trail (alpha matte).
  "matte-wipe-reveal": (g, t) => {
    const { ctx, w, h, p } = g, x = lerp(-w * 0.2, w * 1.2, E.inOut(seg(t, 0.05, 0.55)));
    with_(ctx, () => { ctx.beginPath(); ctx.rect(0, 0, Math.min(x, w), h); ctx.clip(); txt(g, "REVEAL", w / 2, h / 2, h * 0.24); });
    ctx.fillStyle = p.a; ctx.fillRect(x - 6, h * 0.25, 6, h * 0.5);
  },
  // Scale pop: 0 → 108% → 100% on a spring, with a short anticipation dip.
  "scale-pop-overshoot": ({ ctx, w, h, p }, t) => {
    const s = spring(t - 0.12, 300, 14);
    ctx.translate(w / 2, h / 2); ctx.scale(s, s); ctx.fillStyle = p.b; rr(ctx, -h * 0.22, -h * 0.22, h * 0.44, h * 0.44, h * 0.08); ctx.fill();
  },
  // Line reveal: each line rises from behind its own mask, 80 ms stagger, expo-out.
  "mask-line-reveal": (g, t) => {
    const { ctx, w, h } = g;
    ["MAKE", "IT", "MOVE"].forEach((s, i) => {
      const y = h * (0.28 + i * 0.22), e = E.out(seg(t, 0.08 + i * 0.07, 0.5 + i * 0.07));
      with_(ctx, () => { ctx.beginPath(); ctx.rect(0, y - h * 0.11, w, h * 0.22); ctx.clip(); txt(g, s, w / 2, y + (1 - e) * h * 0.22, h * 0.17); });
    });
  },
  // Focus pull in: blur 18 px → 0, scale 112% → 100%, opacity 0 → 1.
  "blur-focus-in": (g, t) => {
    const e = E.out(seg(t, 0.05, 0.6)), { ctx, w, h } = g;
    ctx.filter = `blur(${(1 - e) * 10}px)`; ctx.globalAlpha = e;
    ctx.translate(w / 2, h / 2); ctx.scale(lerp(1.12, 1, e), lerp(1.12, 1, e)); txt(g, "focus", 0, 0, h * 0.26, { weight: 700 });
  },
  // Stagger cascade: a 4×3 grid enters with a diagonal delay offset (index × 35 ms).
  "stagger-cascade": ({ ctx, w, h, p }, t) => {
    const cols = 5, rows = 3, s = h * 0.17, gx = (w - cols * s * 1.25) / 2 + s * 0.12, gy = (h - rows * s * 1.25) / 2 + s * 0.12;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const k = spring(t - 0.05 - (r + c) * 0.035, 280, 18);
      ctx.save(); ctx.translate(gx + c * s * 1.25 + s / 2, gy + r * s * 1.25 + s / 2 + (1 - k) * s * 0.6); ctx.scale(k, k);
      ctx.fillStyle = (r + c) % 3 === 0 ? p.a : p.line; rr(ctx, -s / 2, -s / 2, s, s, s * 0.22); ctx.fill(); ctx.restore();
    }
  },
  // Iris: a circular mask grows from the click point to reveal the next colour field.
  "iris-reveal": ({ ctx, w, h, p }, t) => {
    const r = E.inOut(seg(t, 0.1, 0.6)) * Math.hypot(w, h);
    ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(w * 0.3, h * 0.62, r, 0, Math.PI * 2); ctx.fill();
  },
  // Stroke → fill: outline draws (trim paths), then fill floods upward inside it like liquid.
  "stroke-to-fill": ({ ctx, w, h, p }, t) => {
    const x = w / 2 - h * 0.25, y = h * 0.22, s = h * 0.5, d = E.out(seg(t, 0.05, 0.45)), f = E.inOut(seg(t, 0.45, 0.85));
    with_(ctx, () => { rr(ctx, x, y, s, s, s * 0.2); ctx.clip(); ctx.fillStyle = p.a; ctx.beginPath(); ctx.moveTo(x, y + s);
      for (let i = 0; i <= 20; i++) ctx.lineTo(x + (s * i) / 20, y + s - f * s * 1.08 + Math.sin(i * 0.9 + t * 30) * 3 * (1 - f)); ctx.lineTo(x + s, y + s); ctx.fill(); });
    ctx.strokeStyle = p.fg; ctx.lineWidth = 2.5; ctx.setLineDash([s * 4 * d, 9999]); rr(ctx, x, y, s, s, s * 0.2); ctx.stroke(); ctx.setLineDash([]);
  },
  // Collapse to dot: the card scales to a dot that keeps its momentum and exits right.
  "collapse-to-dot": ({ ctx, w, h, p }, t) => {
    const c = E.in(seg(t, 0.2, 0.5)), x = w / 2 + E.quadIn(seg(t, 0.5, 0.8)) * w * 0.7;
    const cw = lerp(h * 0.7, 10, c), ch = lerp(h * 0.42, 10, c);
    ctx.fillStyle = p.a; rr(ctx, x - cw / 2, h / 2 - ch / 2, cw, ch, lerp(h * 0.06, 5, c)); ctx.fill();
  },
  // Slice exit: the word is cut into 5 bands that slide out alternately left/right with 30 ms offsets.
  "slice-exit": (g, t) => {
    const { ctx, w, h } = g, n = 5, bh = (h * 0.4) / n;
    for (let i = 0; i < n; i++) {
      const e = E.in(seg(t, 0.35 + i * 0.03, 0.65 + i * 0.03)), dx = (i % 2 ? 1 : -1) * e * w;
      with_(ctx, () => { ctx.beginPath(); ctx.rect(0, h * 0.3 + i * bh, w, bh + 0.5); ctx.clip(); ctx.translate(dx, 0); txt(g, "SLICE", w / 2, h / 2, h * 0.36); });
    }
  },
  // Whoosh out: accelerates (ease-in), smears with directional blur scaled by speed.
  "whoosh-out": (g, t) => {
    const { ctx, w, h } = g, e = E.in(seg(t, 0.3, 0.62)), v = e * e * 30;
    ctx.translate(e * w * 0.9, 0); ctx.filter = `blur(${v * 0.25}px)`; ctx.scale(1 + v * 0.02, 1 - v * 0.004);
    txt(g, "GO", w / 2, h / 2, h * 0.4);
  },
  // Squash & stretch landing: falls with gravity, squashes on impact (sx = 1/sy), springs back.
  "squash-land": ({ ctx, w, h, p }, t) => {
    const tl = 0.42, fall = seg(t, 0.1, tl), y = lerp(-h * 0.3, h * 0.66, fall * fall);
    const s = 1 - 0.35 * kick(t - tl, 260, 14) * (t > tl ? 1 : 0), st = t < tl ? 1 + fall * 0.18 : 1;
    const sy = t < tl ? st : s, sx = 1 / Math.sqrt(sy * sy);
    ctx.fillStyle = p.line; ctx.fillRect(w * 0.15, h * 0.78, w * 0.7, 2);
    ctx.translate(w / 2, t < tl ? y : h * 0.78); ctx.scale(sx, sy); ctx.fillStyle = p.c;
    ctx.beginPath(); ctx.arc(0, -h * 0.12, h * 0.12, 0, Math.PI * 2); ctx.fill();
  },
  // wiggle(8, 6): seeded noise on position and rotation for attention, then settles.
  "wiggle-attention": (g, t) => {
    const { ctx, w, h, p } = g, amp = Math.sin(seg(t, 0.15, 0.7) * Math.PI);
    ctx.translate(w / 2 + wiggle(t * 2.4, 8, 6 * amp), h / 2 + wiggle(t * 2.4, 8, 4 * amp, 7)); ctx.rotate(wiggle(t * 2.4, 6, 0.08 * amp, 3));
    ctx.fillStyle = p.a; rr(ctx, -h * 0.34, -h * 0.13, h * 0.68, h * 0.26, h * 0.13); ctx.fill(); txt(g, "NEW", 0, 1, h * 0.15, { color: "#0b0b10" });
  },
  // Ripple rings: three rings expand from an impact with 70 ms offsets and fading stroke width.
  "impact-ripple": ({ ctx, w, h, p }, t) => {
    for (let i = 0; i < 3; i++) { const e = E.out(seg(t, 0.1 + i * 0.07, 0.75 + i * 0.07));
      ctx.strokeStyle = p.b; ctx.globalAlpha = 1 - e; ctx.lineWidth = 3 * (1 - e) + 0.5; ctx.beginPath(); ctx.arc(w / 2, h / 2, e * h * 0.48, 0, Math.PI * 2); ctx.stroke(); }
    ctx.globalAlpha = 1; ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(w / 2, h / 2, h * 0.07 * (1 + 0.4 * kick(t - 0.1)), 0, Math.PI * 2); ctx.fill();
  },
  // Highlighter swipe: a marker bar wipes in under the key word (scaleX from the left), text darkens.
  "highlight-swipe": (g, t) => {
    const { ctx, w, h, p } = g, e = E.out(seg(t, 0.2, 0.5));
    ctx.fillStyle = p.a; ctx.fillRect(w * 0.2, h * 0.42, w * 0.6 * e, h * 0.2);
    txt(g, "the point", w / 2, h * 0.5, h * 0.2, { weight: 700 });
  },
  // Number roll: each digit is a slot reel with its own spring and 50 ms stagger, tabular figures.
  "counter-roll": (g, t) => {
    const { ctx, w, h, p } = g, digits = "2048".split(""), xs = charXs(g, "0000", w / 2, h * 0.36, 800);
    digits.forEach((dch, i) => {
      const k = spring(t - 0.08 - i * 0.05, 120, 16), n = +dch + 10 * (3 + i), v = k * n;
      with_(ctx, () => { ctx.beginPath(); ctx.rect(xs[i] - h * 0.13, h * 0.3, h * 0.26, h * 0.4); ctx.clip();
        for (let j = -1; j <= 1; j++) { const d = Math.floor(v) + j, off = (v - Math.floor(v) - j) * h * 0.4; txt(g, String(((d % 10) + 10) % 10), xs[i], h / 2 - off, h * 0.36, { color: i === 0 ? p.a : p.fg }); } });
    });
  },
  // Anticipation → overshoot: pulls back 8%, shoots past by 6%, settles critically.
  "anticipate-overshoot": ({ ctx, w, h, p }, t) => {
    const a = Math.sin(seg(t, 0.05, 0.22) * Math.PI) * -0.12, go = spring(t - 0.22, 240, 15);
    const x = lerp(w * 0.2, w * 0.7, go) + a * w;
    ctx.fillStyle = p.line; ctx.fillRect(w * 0.1, h * 0.7, w * 0.8, 2);
    ctx.fillStyle = p.b; rr(ctx, x - h * 0.13, h * 0.44, h * 0.26, h * 0.26, h * 0.06); ctx.fill();
  },
};
