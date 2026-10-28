import { E, clamp, kick, lerp, noise1, rng, rr, seg, spring, txt, with_, type Draw } from "../engine";

const two = (g: Parameters<Draw>[0], e: number, fa: string, fb: string, la = "A", lb = "B") => {
  g.ctx.fillStyle = fa; g.ctx.fillRect(0, 0, g.w, g.h); txt(g, la, g.w / 2, g.h / 2, g.h * 0.3, { color: "#0b0b10" });
  return e;
};

/** Shape-layer tricks, scene transitions (seams), camera, compositing and 3D previews. */
export const scene: Record<string, Draw> = {
  // Repeater: 12 copies, rotation 30° each, scale 92% per copy, opacity end 0; the whole set rotates in.
  "repeater-radial": ({ ctx, w, h, p }, t) => {
    const n = 12, e = E.out(seg(t, 0.05, 0.6)), rot = lerp(-1.2, 0, e);
    ctx.translate(w / 2, h / 2); ctx.rotate(rot);
    for (let i = 0; i < n; i++) { const k = clamp(e * n - i, 0, 1); ctx.save(); ctx.rotate((i / n) * Math.PI * 2); ctx.globalAlpha = k * (1 - i / n * 0.6);
      ctx.fillStyle = i % 2 ? p.a : p.b; rr(ctx, h * 0.12, -h * 0.025, h * 0.24 * Math.pow(0.95, i), h * 0.05, h * 0.025); ctx.fill(); ctx.restore(); }
  },
  // Offset Paths: contours expand from a shape (copies 4, offset +8 px each, opacity falls), on a loop.
  "offset-contours": ({ ctx, w, h, p }, t) => {
    for (let i = 4; i >= 0; i--) { const o = ((t * 4 + i) % 5) * h * 0.06; ctx.strokeStyle = i === 0 ? p.a : p.b; ctx.globalAlpha = 1 - o / (h * 0.32);
      ctx.lineWidth = 2; rr(ctx, w / 2 - h * 0.12 - o, h / 2 - h * 0.12 - o, h * 0.24 + o * 2, h * 0.24 + o * 2, h * 0.06 + o); ctx.stroke(); }
    ctx.globalAlpha = 1; ctx.fillStyle = p.a; rr(ctx, w / 2 - h * 0.12, h / 2 - h * 0.12, h * 0.24, h * 0.24, h * 0.06); ctx.fill();
  },
  // Shape morph: circle → pill → rounded square → card, one element, radius and size continuous.
  "shape-morph": ({ ctx, w, h, p }, t) => {
    const k = t * 4, i = Math.floor(k) % 4, f = E.inOut(seg(k - Math.floor(k), 0.15, 0.75));
    const S = [[0.3, 0.3, 0.15], [0.6, 0.22, 0.11], [0.32, 0.32, 0.07], [0.7, 0.45, 0.04]].map(([a, b, c]) => [a * h, b * h, c * h]);
    const A = S[i], Bs = S[(i + 1) % 4], sw = lerp(A[0], Bs[0], f), sh = lerp(A[1], Bs[1], f), r = lerp(A[2], Bs[2], f);
    ctx.fillStyle = [p.a, p.b, p.c, p.a][(i + (f > 0.5 ? 1 : 0)) % 4]; rr(ctx, w / 2 - sw / 2, h / 2 - sh / 2, sw, sh, r); ctx.fill();
  },
  // Wiggle Paths / Zig Zag: a line becomes a travelling wave, amplitude rising and falling.
  "zigzag-wave": ({ ctx, w, h, p }, t) => {
    const amp = Math.sin(seg(t, 0.05, 0.95) * Math.PI) * h * 0.16; ctx.strokeStyle = p.b; ctx.lineWidth = 3; ctx.lineJoin = "round"; ctx.beginPath();
    for (let i = 0; i <= 28; i++) { const x = lerp(w * 0.08, w * 0.92, i / 28), y = h / 2 + (i % 2 ? 1 : -1) * amp * Math.sin(i * 0.35 + t * 12) * 0.9; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }
    ctx.stroke();
  },
  // Gooey merge: two blobs travel, merge with a liquid bridge (blur + alpha threshold), split again.
  "liquid-merge": ({ ctx, w, h, p }, t) => {
    const d = Math.cos(t * Math.PI * 2) * w * 0.2;
    ctx.filter = "blur(7px) contrast(18)"; ctx.fillStyle = "#000"; ctx.fillRect(0, 0, w, h); ctx.fillStyle = p.a;
    for (const x of [w / 2 - d, w / 2 + d]) { ctx.beginPath(); ctx.arc(x, h / 2, h * 0.16, 0, Math.PI * 2); ctx.fill(); }
    ctx.beginPath(); ctx.arc(w / 2, h / 2 + Math.sin(t * Math.PI * 4) * h * 0.08, h * 0.1, 0, Math.PI * 2); ctx.fill();
  },
  // Pulses along paths: dash segments travel on lines (Trim Paths offset), nodes ring on arrival.
  "path-pulses": ({ ctx, w, h, p }, t) => {
    const nodes = [[0.15, 0.5], [0.45, 0.25], [0.45, 0.75], [0.85, 0.5]].map(([x, y]) => [x * w, y * h]);
    const links = [[0, 1], [0, 2], [1, 3], [2, 3]];
    links.forEach(([a, b], i) => { const [x1, y1] = nodes[a], [x2, y2] = nodes[b]; ctx.strokeStyle = p.line; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      const u = seg(t, (i < 2 ? 0.05 : 0.4), (i < 2 ? 0.4 : 0.75)); if (u > 0 && u < 1) { const L = Math.hypot(x2 - x1, y2 - y1); ctx.strokeStyle = p.a; ctx.lineWidth = 3;
        ctx.setLineDash([L * 0.18, L * 2]); ctx.lineDashOffset = -L * (u * 1.18 - 0.18); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); ctx.setLineDash([]); } });
    nodes.forEach(([x, y], i) => { const ring = i === 0 ? 0 : kick(t - (i === 3 ? 0.75 : 0.4), 300, 16); ctx.fillStyle = i === 3 ? p.a : p.fg; ctx.beginPath(); ctx.arc(x, y, h * 0.04 * (1 + 0.5 * ring), 0, Math.PI * 2); ctx.fill(); });
  },
  // --- transitions (seams) ---
  // Shape wipe: a circle from the hero grows past the frame corners, carrying the next scene's colour.
  "shape-wipe": (g, t) => {
    const e = E.inOut(seg(t, 0.2, 0.7)); two(g, e, g.p.b, g.p.a);
    g.ctx.fillStyle = g.p.a; g.ctx.beginPath(); g.ctx.arc(g.w * 0.5, g.h * 0.5, e * Math.hypot(g.w, g.h) * 0.6, 0, Math.PI * 2); g.ctx.fill();
    if (e > 0.98) txt(g, "B", g.w / 2, g.h / 2, g.h * 0.3, { color: "#0b0b10" });
  },
  // Match cut: scene A ends on a circle; scene B starts on a circle of the same size and position.
  "match-cut-shape": ({ ctx, w, h, p }, t) => {
    const a = t < 0.5, r = h * 0.2 * (a ? lerp(0.6, 1, E.out(seg(t, 0, 0.45))) : 1);
    ctx.fillStyle = a ? "#15151d" : p.b; ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = a ? p.a : "#0b0b10"; ctx.beginPath(); ctx.arc(w / 2, h / 2, r, 0, Math.PI * 2); ctx.fill();
    if (!a) { ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(w / 2, h / 2, r * 0.55 * E.out(seg(t, 0.55, 0.9)), 0, Math.PI * 2); ctx.fill(); }
  },
  // Zoom-through: push into the counter of the O; its inside becomes the next frame.
  "zoom-through": (g, t) => {
    const { ctx, w, h, p } = g, e = E.in(seg(t, 0.15, 0.6)), s = lerp(1, 26, e);
    ctx.fillStyle = p.b; ctx.fillRect(0, 0, w, h); txt(g, "NEXT", w / 2, h / 2, h * 0.24, { color: "#0b0b10" });
    with_(ctx, () => { ctx.translate(w / 2, h / 2); ctx.scale(s, s); ctx.beginPath(); ctx.rect(-w, -h, w * 2, h * 2); ctx.arc(0, 0, h * 0.1, 0, Math.PI * 2, true);
      ctx.fillStyle = "#15151d"; ctx.fill("evenodd"); ctx.strokeStyle = p.a; ctx.lineWidth = h * 0.05; ctx.beginPath(); ctx.arc(0, 0, h * 0.12, 0, Math.PI * 2); ctx.stroke(); });
  },
  // Venetian slats: 7 slats collapse to their centre lines left to right, revealing the next scene.
  "slat-reveal": (g, t) => {
    const { ctx, w, h, p } = g; ctx.fillStyle = p.a; ctx.fillRect(0, 0, w, h); txt(g, "B", w / 2, h / 2, h * 0.3, { color: "#0b0b10" });
    const n = 7, sw = w / n;
    for (let i = 0; i < n; i++) { const e = E.inOut(seg(t, 0.15 + i * 0.05, 0.5 + i * 0.05)), cw = sw * (1 - e);
      ctx.fillStyle = "#15151d"; ctx.fillRect(i * sw + (sw - cw) / 2, 0, cw + 0.5, h); ctx.fillStyle = "rgba(255,255,255,.08)"; ctx.fillRect(i * sw + (sw - cw) / 2, 0, Math.min(1, cw), h); }
  },
  // Skewed colour bands: three bands (skewY −7°) sweep up with 80 ms stagger; the last one becomes scene B.
  "band-sweep": (g, t) => {
    const { ctx, w, h, p } = g, cols = [p.b, p.c, p.a];
    ctx.fillStyle = "#15151d"; ctx.fillRect(0, 0, w, h);
    cols.forEach((c, i) => { const e = E.inOut(seg(t, 0.1 + i * 0.08, 0.55 + i * 0.08)), y = lerp(h * 1.4, i === 2 ? -h * 0.2 : -h * 1.5, e);
      with_(ctx, () => { ctx.transform(1, Math.tan(-0.12), 0, 1, 0, 0); ctx.fillStyle = c; ctx.fillRect(-w * 0.1, y, w * 1.2, h * 1.4); }); });
  },
  // Split slide: the frame splits along a diagonal and the halves slide apart, revealing scene B.
  "split-slide": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.2, 0.65));
    ctx.fillStyle = p.a; ctx.fillRect(0, 0, w, h); txt(g, "B", w / 2, h / 2, h * 0.3, { color: "#0b0b10" });
    for (const s of [-1, 1]) with_(ctx, () => { ctx.translate(s * e * w * 0.6, -s * e * h * 0.3); ctx.beginPath();
      if (s < 0) { ctx.moveTo(0, 0); ctx.lineTo(w * 0.62, 0); ctx.lineTo(w * 0.38, h); ctx.lineTo(0, h); } else { ctx.moveTo(w * 0.62, 0); ctx.lineTo(w, 0); ctx.lineTo(w, h); ctx.lineTo(w * 0.38, h); }
      ctx.closePath(); ctx.fillStyle = p.b; ctx.fill(); });
  },
  // Ink flood: the accent floods from one edge with a wavy, noise-driven front.
  "ink-flood": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.15, 0.7)); ctx.fillStyle = "#15151d"; ctx.fillRect(0, 0, w, h); txt(g, "A", w / 2, h / 2, h * 0.3, { color: p.mute });
    ctx.fillStyle = p.c; ctx.beginPath(); ctx.moveTo(0, h);
    for (let i = 0; i <= 30; i++) { const x = (w * i) / 30; ctx.lineTo(x, lerp(h * 1.1, -h * 0.2, e) + noise1(i * 0.5 + t * 6, 3) * h * 0.08 * (1 - e)); }
    ctx.lineTo(w, h); ctx.fill();
  },
  // Pixel grid flip: squares flip to the next scene in a diagonal, stepped sequence (hold on twos).
  "grid-flip": (g, t) => {
    const { ctx, w, h, p } = g, n = 8, m = 5, cw = w / n, ch = h / m, tq = Math.floor(t * 24) / 24;
    for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) { const e = seg(tq, 0.1 + (i + j) * 0.03, 0.25 + (i + j) * 0.03), sx = Math.abs(Math.cos(e * Math.PI));
      ctx.fillStyle = e < 0.5 ? "#15151d" : p.b; ctx.fillRect(i * cw + cw * (1 - sx) / 2, j * ch + 1, cw * sx - 1, ch - 2); }
  },
  // Whip pan: accelerate out with a directional smear, the next frame enters already moving and settles.
  "whip-pan": (g, t) => {
    const { ctx, w, h, p } = g, x1 = E.in(seg(t, 0.25, 0.42)), x2 = E.out(seg(t, 0.42, 0.62)), v = (x1 > 0 && x1 < 1) || (x2 > 0 && x2 < 1) ? 14 : 0;
    ctx.filter = v ? `blur(${v}px)` : "none";
    if (t < 0.42) { ctx.translate(-x1 * w, 0); ctx.fillStyle = "#15151d"; ctx.fillRect(0, 0, w, h); txt(g, "A", w / 2, h / 2, h * 0.3, { color: p.mute }); }
    else { ctx.translate((1 - x2) * w, 0); ctx.fillStyle = p.a; ctx.fillRect(0, 0, w, h); txt(g, "B", w / 2, h / 2, h * 0.3, { color: "#0b0b10" }); }
  },
  // Persistent-object handoff: a dot travels across the cut and becomes the next scene's hero card.
  "object-handoff": ({ ctx, w, h, p }, t) => {
    const go = E.inOut(seg(t, 0.1, 0.45)), grow = spring(t - 0.45, 220, 22);
    ctx.fillStyle = t > 0.45 ? "#121a1a" : "#15151d"; ctx.fillRect(0, 0, w, h);
    const x = lerp(w * 0.15, w / 2, go), y = lerp(h * 0.7, h / 2, go) - Math.sin(go * Math.PI) * h * 0.25;
    const cw = lerp(h * 0.1, h * 0.9, grow), ch = lerp(h * 0.1, h * 0.55, grow);
    ctx.fillStyle = p.b; rr(ctx, x - cw / 2, y - ch / 2, cw, ch, lerp(h * 0.05, h * 0.06, grow)); ctx.fill();
  },
  // Container transform (shared element): a card expands into a full screen; old label out in the first 25%.
  "container-transform": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.15, 0.65));
    const x = lerp(w * 0.35, 0, e), y = lerp(h * 0.35, 0, e), cw = lerp(w * 0.3, w, e), ch = lerp(h * 0.3, h, e);
    ctx.fillStyle = p.line; rr(ctx, w * 0.35, h * 0.35, w * 0.3, h * 0.3, 8); ctx.fill();
    ctx.fillStyle = p.a; rr(ctx, x, y, cw, ch, lerp(10, 0, e)); ctx.fill();
    with_(ctx, () => { ctx.globalAlpha = 1 - seg(e, 0, 0.25); txt(g, "OPEN", x + cw / 2, y + ch / 2, h * 0.09, { color: "#0b0b10" }); });
    with_(ctx, () => { ctx.globalAlpha = seg(e, 0.5, 1); txt(g, "DETAIL", w / 2, h * 0.3, h * 0.14, { color: "#0b0b10" }); ctx.fillStyle = "rgba(0,0,0,.25)"; ctx.fillRect(w * 0.2, h * 0.5, w * 0.6 * seg(e, 0.6, 1), 6); ctx.fillRect(w * 0.2, h * 0.6, w * 0.45 * seg(e, 0.65, 1), 6); });
  },
  // Speed ramp: 100% speed → slows to 25% around the impact on the beat → back to 100%.
  "speed-ramp": ({ ctx, w, h, p }, t) => {
    const ramp = (u: number) => (u < 0.4 ? u : u < 0.6 ? 0.4 + (u - 0.4) * 0.25 : 0.45 + (u - 0.6) * 1.375);
    const u = ramp(t), x = lerp(-w * 0.1, w * 1.1, u);
    for (let k = 1; k <= 4; k++) { ctx.globalAlpha = 0.12 * (5 - k) * (t > 0.4 && t < 0.6 ? 0.2 : 1); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(x - k * w * 0.03, h / 2, h * 0.1, 0, Math.PI * 2); ctx.fill(); }
    ctx.globalAlpha = 1; ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(x, h / 2, h * 0.1, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = p.mute; ctx.fillRect(w * 0.48, h * 0.75, 2, h * 0.08);
  },
  // --- camera ---
  // Dolly zoom: the subject keeps its size while the background perspective stretches (FOV compensates distance).
  "dolly-zoom": ({ ctx, w, h, p }, t) => {
    const e = Math.sin(seg(t, 0.05, 0.95) * Math.PI), f = lerp(1, 2.6, E.easy(e));
    ctx.strokeStyle = p.line; ctx.lineWidth = 1.5;
    for (let i = 1; i <= 6; i++) { const s = (i / 6) * f; ctx.strokeRect(w / 2 - w * 0.5 * s / f * i * 0.3, h / 2 - h * 0.5 * s / f * i * 0.3, w * s / f * i * 0.3, h * s / f * i * 0.3); }
    for (const sx of [-1, 1]) for (const sy of [-1, 1]) { ctx.beginPath(); ctx.moveTo(w / 2 + sx * w * 0.06 * f, h / 2 + sy * h * 0.06 * f); ctx.lineTo(w / 2 + sx * w, h / 2 + sy * h); ctx.stroke(); }
    ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(w / 2, h / 2, h * 0.14, 0, Math.PI * 2); ctx.fill();
  },
  // Multiplane parallax: bg 0.2×, mid 0.6×, fg 1.3× with blur on the foreground pass.
  "parallax-layers": ({ ctx, w, h, p }, t) => {
    const cam = Math.sin(t * Math.PI * 2) * w * 0.25;
    const layer = (k: number, col: string, ys: number, r: number, blur = 0) => { ctx.filter = blur ? `blur(${blur}px)` : "none"; ctx.fillStyle = col;
      for (let i = -2; i < 6; i++) { ctx.beginPath(); ctx.arc(((i * w * 0.35 - cam * k) % (w * 1.8)) + w * 0.4, h * ys, h * r, 0, Math.PI * 2); ctx.fill(); } };
    layer(0.2, "#1d1d28", 0.35, 0.22); layer(0.6, p.b, 0.62, 0.12); layer(1.3, p.a, 0.9, 0.16, 3);
  },
  // Push-in with rack focus: slow 100 → 115% push on the subject, background blurs 0 → 6 px.
  "push-in-rack": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.05, 0.9)), s = lerp(1, 1.15, e);
    with_(ctx, () => { ctx.filter = `blur(${e * 4}px)`; ctx.translate(w / 2, h / 2); ctx.scale(s * 1.1, s * 1.1); ctx.translate(-w / 2, -h / 2);
      ctx.fillStyle = "#1d1d28"; for (let i = 0; i < 6; i++) { rr(ctx, i * w * 0.18, h * 0.15, w * 0.12, h * 0.7, 6); ctx.fill(); } });
    ctx.translate(w / 2, h / 2); ctx.scale(s, s); ctx.fillStyle = p.a; rr(ctx, -h * 0.18, -h * 0.25, h * 0.36, h * 0.5, 10); ctx.fill();
  },
  // --- compositing ---
  // Echo: time-delayed copies trail the lead layer (delay 0.08 s × index, opacity decays).
  "echo-trail": ({ ctx, w, h, p }, t) => {
    const pos = (u: number) => [lerp(w * 0.15, w * 0.85, E.inOut(seg(u, 0.05, 0.7))), h / 2 + Math.sin(seg(u, 0.05, 0.7) * Math.PI) * -h * 0.25];
    for (let k = 6; k >= 0; k--) { const [x, y] = pos(t - k * 0.03); ctx.globalAlpha = k ? 0.5 * (1 - k / 7) : 1; ctx.fillStyle = k ? p.b : p.a; rr(ctx, x - h * 0.08, y - h * 0.08, h * 0.16, h * 0.16, h * 0.04); ctx.fill(); }
  },
  // Light sweep: a soft specular band crosses the logotype once, then a long pause.
  "light-sweep": (g, t) => {
    const { ctx, w, h, p } = g, x = lerp(-w * 0.3, w * 1.3, E.inOut(seg(t, 0.2, 0.6)));
    txt(g, "BRAND", w / 2, h / 2, h * 0.3, { color: p.a });
    with_(ctx, () => { ctx.globalCompositeOperation = "source-atop"; const gr = ctx.createLinearGradient(x - w * 0.12, 0, x + w * 0.12, 0);
      gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(0.5, "rgba(255,255,255,.85)"); gr.addColorStop(1, "rgba(255,255,255,0)"); ctx.fillStyle = gr; ctx.fillRect(0, 0, w, h); });
  },
  // Displacement ripple: a heat/water ripple runs through a striped field (Displacement Map driven by a moving ring).
  "displacement-ripple": ({ ctx, w, h, p }, t) => {
    const r0 = E.out(seg(t, 0.05, 0.8)) * w * 0.7;
    for (let y = 0; y < h; y += 6) { ctx.beginPath(); for (let x = 0; x <= w; x += 6) { const d = Math.hypot(x - w / 2, y - h / 2), k = Math.exp(-Math.pow((d - r0) / 18, 2)) * 9 * (1 - t);
      const yy = y + Math.sin(d * 0.15) * k; x ? ctx.lineTo(x, yy) : ctx.moveTo(x, yy); } ctx.strokeStyle = y % 12 ? p.line : p.b; ctx.lineWidth = 1.2; ctx.stroke(); }
  },
  // Halftone field: dot size responds to a moving light (CC Ball Action / halftone screen).
  "halftone-field": ({ ctx, w, h, p }, t) => {
    const lx = lerp(w * 0.2, w * 0.8, (Math.sin(t * Math.PI * 2) + 1) / 2), ly = h * 0.5, s = 11;
    ctx.fillStyle = p.a; for (let y = s / 2; y < h; y += s) for (let x = (y / s) % 2 ? s : s / 2; x < w; x += s) {
      const d = Math.hypot(x - lx, y - ly) / (h * 0.7), r = clamp(1 - d) * s * 0.48; if (r > 0.4) { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); } }
  },
  // Motion Tile / mirror kaleido: one animated tile mirrored into a 4-way pattern.
  "mirror-kaleido": ({ ctx, w, h, p }, t) => {
    const cx = w / 2, cy = h / 2;
    for (const [sx, sy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) with_(ctx, () => { ctx.translate(cx, cy); ctx.scale(sx, sy); ctx.rotate(t * Math.PI * 0.5);
      ctx.fillStyle = p.a; rr(ctx, h * 0.05, h * 0.05, h * 0.18, h * 0.06, 3); ctx.fill(); ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(h * 0.3, h * 0.12, h * 0.05, 0, Math.PI * 2); ctx.fill(); });
  },
  // Mesh gradient drift with grain: slow colour blobs (blur 80 px, screen) plus 4% grain.
  "mesh-drift": ({ ctx, w, h, p }, t) => {
    ctx.filter = "blur(18px)"; ctx.globalCompositeOperation = "screen";
    [[p.a, 0], [p.b, 2.1], [p.c, 4.2]].forEach(([c, ph]) => { ctx.fillStyle = c as string; ctx.globalAlpha = 0.65; ctx.beginPath();
      ctx.arc(w / 2 + Math.cos(t * Math.PI * 2 + (ph as number)) * w * 0.25, h / 2 + Math.sin(t * Math.PI * 2 + (ph as number)) * h * 0.25, h * 0.32, 0, Math.PI * 2); ctx.fill(); });
    ctx.filter = "none"; ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 0.05; const r = rng(Math.floor(t * 24));
    for (let i = 0; i < 260; i++) { ctx.fillStyle = r() < 0.5 ? "#000" : "#fff"; ctx.fillRect(r() * w, r() * h, 1.5, 1.5); }
  },
  // On twos: motion held every 2 frames with ±1.5 px seeded jitter (Posterize Time 12 fps): handmade.
  "on-twos": (g, t) => {
    const tq = Math.floor(t * 12) / 12, r = rng(Math.floor(t * 12) + 1), { ctx, w, h, p } = g;
    ctx.translate((r() - 0.5) * 3, (r() - 0.5) * 3); ctx.rotate((r() - 0.5) * 0.03);
    const e = E.inOut(seg(tq, 0.05, 0.6)); ctx.fillStyle = "#e9e1cf"; rr(ctx, lerp(-w * 0.4, w * 0.25, e), h * 0.25, w * 0.5, h * 0.5, 4); ctx.fill();
    txt(g, "paper", lerp(-w * 0.15, w * 0.5, e), h / 2, h * 0.16, { color: "#1a1a1a", weight: 700 });
    void p;
  },
  // --- 3D ---
  // Extrude: flat type gains depth (12 stacked layers), then tilts to show its side.
  "extrude-type": (g, t) => {
    const e = E.out(seg(t, 0.1, 0.6)), depth = Math.round(e * 12), tilt = E.inOut(seg(t, 0.3, 0.8)) * 0.8;
    for (let i = depth; i >= 0; i--) txt(g, "3D", g.w / 2 + i * 1.6 * tilt, g.h / 2 + i * 1.2 * tilt, g.h * 0.42, { weight: 900, color: i ? (i === depth ? "#5b2a0a" : "#a14810") : g.p.a });
  },
  // Card flip: rotateY 0 → 180° with perspective; the back face is the next scene.
  "card-flip": ({ ctx, w, h, p }, t) => {
    const a = E.inOut(seg(t, 0.15, 0.65)) * Math.PI, c = Math.cos(a), back = c < 0;
    ctx.translate(w / 2, h / 2); ctx.scale(Math.abs(c), 1 + Math.sin(a) * 0.06); ctx.fillStyle = back ? p.b : p.a; rr(ctx, -h * 0.4, -h * 0.28, h * 0.8, h * 0.56, 10); ctx.fill();
    ctx.scale(back ? -1 : 1, 1); txt({ ctx, w, h, p }, back ? "BACK" : "FRONT", 0, 0, h * 0.12, { color: "#0b0b10" });
  },
  // Glass shatter: the title breaks into shards that fly outwards and spin (seeded).
  "glass-shatter": ({ ctx, w, h, p }, t) => {
    const e = E.out(seg(t, 0.3, 0.9)), r = rng(9);
    for (let i = 0; i < 16; i++) { const x = (i % 4) * w * 0.12 + w * 0.26, y = Math.floor(i / 4) * h * 0.12 + h * 0.26, ang = Math.atan2(y - h / 2, x - w / 2) + (r() - 0.5);
      with_(ctx, () => { ctx.translate(x + Math.cos(ang) * e * w * 0.5, y + Math.sin(ang) * e * h * 0.6 + e * e * h * 0.3); ctx.rotate(e * (r() - 0.5) * 6); ctx.globalAlpha = 1 - e * 0.8;
        ctx.fillStyle = i % 3 ? p.a : p.b; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(w * 0.12, h * 0.02 * r()); ctx.lineTo(w * 0.06 * r(), h * 0.12); ctx.closePath(); ctx.fill(); }); }
  },
  // Cube rotate transition: scene A on one face turns away as scene B's face turns in (3D cube, 90°).
  "cube-turn": ({ ctx, w, h, p }, t) => {
    const a = E.inOut(seg(t, 0.2, 0.7)) * Math.PI / 2, wa = Math.cos(a) * w, wb = Math.sin(a) * w;
    ctx.fillStyle = "#15151d"; ctx.fillRect(0, 0, wa, h); ctx.fillStyle = p.a; ctx.fillRect(wa, 0, wb, h);
    ctx.fillStyle = "rgba(0,0,0,.35)"; ctx.globalAlpha = Math.sin(a); ctx.fillRect(0, 0, wa, h); ctx.globalAlpha = Math.cos(a) * 0.6; ctx.fillRect(wa, 0, wb, h);
  },
};
