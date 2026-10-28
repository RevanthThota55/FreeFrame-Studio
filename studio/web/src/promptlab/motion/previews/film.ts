import { E, clamp, kick, lerp, rng, rr, seg, spring, txt, with_, type Draw } from "../engine";

/** Launch-film devices distilled from the research (fly-throughs, folds, stacks, dives, beat punches). */
export const film: Record<string, Draw> = {
  // Foreground fly-through: the claim barely moves for 30% of the window, then rockets through the lens; next scene waits underneath.
  "fly-through": (g, t) => {
    const { ctx, w, h, p } = g, e = seg(t, 0.15, 0.6), s = Math.exp(lerp(0, Math.log(30), E.in(e)));
    ctx.fillStyle = p.b; ctx.fillRect(0, 0, w, h); txt(g, "NEXT", w / 2, h / 2, h * 0.22, { color: "#0b0b10" });
    if (e < 1) with_(ctx, () => { ctx.globalAlpha = 1 - seg(e, 0.75, 1); ctx.translate(w / 2, h / 2); ctx.scale(s, s); ctx.filter = e > 0.4 ? `blur(${(e - 0.4) * 6}px)` : "none";
      ctx.fillStyle = "#15151d"; ctx.fillRect(-w, -h, w * 2, h * 2); txt(g, "CLAIM", 0, 0, h * 0.22); });
  },
  // Card fan: three cards rise soft-focused, align and occlude, then collapse back into one.
  "card-fan": ({ ctx, w, h, p }, t) => {
    const cols = [p.c, p.b, p.a];
    cols.forEach((c, i) => { const k = spring(t - 0.08 - i * 0.07, 200, 24), back = E.inOut(seg(t, 0.7, 0.92)), spread = (i - 1) * lerp(h * 0.42, 0, back);
      with_(ctx, () => { ctx.filter = `blur(${(1 - clamp(k)) * 4}px)`; ctx.translate(w / 2 + spread * k, h * 0.55 + (1 - k) * h * 0.5 - Math.abs(i - 1) * -h * 0.03); ctx.rotate((i - 1) * 0.12 * k * (1 - back));
        ctx.fillStyle = c; rr(ctx, -h * 0.2, -h * 0.28, h * 0.4, h * 0.56, 9); ctx.fill(); }); });
  },
  // Perspective fold: a panel folds edge-on into a bright strip (rotateX 0 → 90°), the next panel unfolds out of it.
  "perspective-fold": ({ ctx, w, h, p }, t) => {
    const a = E.in(seg(t, 0.1, 0.45)), b = E.out(seg(t, 0.45, 0.8)), ph = h * 0.55;
    const sh = (t < 0.45 ? Math.cos(a * Math.PI / 2) : Math.sin(b * Math.PI / 2)) * ph, col = t < 0.45 ? p.a : p.b;
    ctx.fillStyle = col; ctx.fillRect(w * 0.2, h * 0.8 - sh, w * 0.6, sh);
    if (sh < ph * 0.15) { ctx.fillStyle = "#fff"; ctx.globalAlpha = 1 - sh / (ph * 0.15); ctx.fillRect(w * 0.2, h * 0.8 - 2, w * 0.6, 3); }
  },
  // Exploded layers: a stack separates along its normal, drifts apart with ≤5 ms stagger, then recombines.
  "exploded-layers": ({ ctx, w, h, p }, t) => {
    const e = Math.sin(seg(t, 0.1, 0.9) * Math.PI), cols = ["#1d1d28", p.b, p.c, p.a];
    cols.forEach((c, i) => { const lift = E.out(clamp(e - i * 0.03)) * i * h * 0.13;
      with_(ctx, () => { ctx.translate(w / 2, h * 0.68 - lift); ctx.transform(1, 0, -0.9, 0.5, 0, 0); ctx.fillStyle = c; ctx.globalAlpha = 0.95; rr(ctx, -h * 0.25, -h * 0.25, h * 0.5, h * 0.5, 8); ctx.fill(); }); });
  },
  // Ripple drain: the light flood drains out in three rings 0.16 s apart; the next scene lives inside the last ring.
  "ripple-drain": ({ ctx, w, h, p }, t) => {
    ctx.fillStyle = p.fg; ctx.fillRect(0, 0, w, h); const R = Math.hypot(w, h) * 0.6;
    [p.a, p.c, "#15151d"].forEach((c, i) => { const e = E.inOut(seg(t, 0.15 + i * 0.1, 0.6 + i * 0.1)); ctx.fillStyle = c; ctx.beginPath(); ctx.arc(w / 2, h / 2, e * R, 0, Math.PI * 2); ctx.fill(); });
  },
  // One-take scale dive: log-space zoom into one cell of a grid that becomes the next level of detail.
  "scale-dive": ({ ctx, w, h, p }, t) => {
    const e = E.inOut(seg(t, 0.05, 0.9)), z = Math.exp(lerp(0, Math.log(9), e));
    ctx.translate(w / 2, h / 2); ctx.scale(z, z); ctx.translate(-w * 0.62, -h * 0.4);
    for (let i = 0; i < 6; i++) for (let j = 0; j < 4; j++) { const hit = i === 3 && j === 1; ctx.fillStyle = hit ? p.a : "#1d1d28"; rr(ctx, w * (0.1 + i * 0.14), h * (0.15 + j * 0.2), w * 0.12, h * 0.16, 3); ctx.fill(); }
    ctx.fillStyle = "#0b0b10"; ctx.globalAlpha = seg(z, 3, 7); for (let k = 0; k < 4; k++) ctx.fillRect(w * 0.53 + k * w * 0.022, h * 0.36, w * 0.015, h * 0.07 * (0.4 + (k % 3) * 0.3));
  },
  // Beat punch: the whole frame kicks +1.2% on every beat with exponential decay (+3% on the bar).
  "beat-punch": (g, t) => {
    const { ctx, w, h, p } = g; let s = 1;
    for (let b = 0; b < 4; b++) { const dt = t - b * 0.25; if (dt >= 0) s += (b === 0 ? 0.06 : 0.025) * Math.exp(-dt * 22); }
    ctx.translate(w / 2, h / 2); ctx.scale(s, s); ctx.translate(-w / 2, -h / 2);
    ctx.fillStyle = "#15151d"; ctx.fillRect(w * 0.08, h * 0.12, w * 0.84, h * 0.76); txt(g, "DROP", w / 2, h / 2, h * 0.28, { color: p.a });
    for (let b = 0; b < 4; b++) { ctx.fillStyle = t >= b * 0.25 ? p.a : p.line; ctx.fillRect(w * (0.36 + b * 0.08), h * 0.82, w * 0.05, 3); }
  },
  // Golden flash: an additive white peak in 0.1 s with a long lingering decay, once, on the reveal.
  "golden-flash": (g, t) => {
    const { ctx, w, h, p } = g; txt(g, "★", w / 2, h / 2, h * 0.4, { color: p.a });
    const f = t < 0.3 ? 0 : t < 0.33 ? seg(t, 0.3, 0.33) : Math.exp(-(t - 0.33) * 7);
    ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = `rgba(255,236,200,${f * 0.9})`; ctx.fillRect(0, 0, w, h);
  },
  // Stretch-smear: the word arrives stretched 200% × 50% along its path and snaps to 100% in 4 frames.
  "stretch-smear": (g, t) => {
    const e = E.out(seg(t, 0.15, 0.32)), x = lerp(-g.w * 0.4, g.w / 2, e), sx = lerp(2.2, 1, E.out(seg(t, 0.22, 0.36))), sy = lerp(0.5, 1, E.out(seg(t, 0.22, 0.36)));
    g.ctx.translate(x, g.h / 2); g.ctx.scale(sx, sy); txt(g, "SNAP", 0, 0, g.h * 0.3, { color: g.p.a });
  },
  // Eye-opening logo: the mark opens vertically from a thin line (scaleY 1.4% → 100%), the line rides the first 12%.
  "eye-open": (g, t) => {
    const { ctx, w, h, p } = g, e = E.out(seg(t, 0.2, 0.55)), line = E.out(seg(t, 0.05, 0.22));
    with_(ctx, () => { ctx.translate(w / 2, h / 2); ctx.scale(1, lerp(0.014, 1, e)); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(0, 0, h * 0.24, 0, Math.PI * 2); ctx.fill(); txt(g, "M", 0, 2, h * 0.24, { color: "#0b0b10", weight: 900 }); });
    ctx.globalAlpha = 1 - seg(e, 0, 0.12); ctx.fillStyle = p.fg; ctx.fillRect(w / 2 - w * 0.3 * line, h / 2 - 1, w * 0.6 * line, 2);
  },
  // Gather → seal: the cast flies in on fanned arcs (80 ms stagger) and folds into a turning disc that becomes the mark.
  "gather-seal": ({ ctx, w, h, p }, t) => {
    const r = rng(4), n = 9, disc = spring(t - 0.62, 200, 18);
    for (let i = 0; i < n; i++) { const a0 = (i / n) * Math.PI * 2, e = E.inOut(seg(t, 0.05 + i * 0.04, 0.55 + i * 0.04)), rad = lerp(h * 0.62, 0, e);
      const x = w / 2 + Math.cos(a0 + e * 2.2) * rad * 1.5, y = h / 2 + Math.sin(a0 + e * 2.2) * rad; ctx.globalAlpha = 1 - seg(t, 0.6, 0.66);
      ctx.fillStyle = [p.a, p.b, p.c][i % 3]; rr(ctx, x - 6, y - 6, 12 + r() * 6, 12, 3); ctx.fill(); }
    ctx.globalAlpha = 1; with_(ctx, () => { ctx.translate(w / 2, h / 2); ctx.rotate(disc * Math.PI * 2); ctx.scale(disc, disc); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(0, 0, h * 0.2, 0, Math.PI * 2); ctx.fill(); ctx.fillStyle = "#0b0b10"; ctx.fillRect(-h * 0.02, -h * 0.17, h * 0.04, h * 0.12); });
  },
  // Chain reaction: every beat is the collision that starts the next (marble → domino → button).
  "chain-reaction": ({ ctx, w, h, p }, t) => {
    const roll = E.quadIn(seg(t, 0.05, 0.32)), x = lerp(w * 0.08, w * 0.4, roll);
    ctx.fillStyle = p.line; ctx.fillRect(0, h * 0.72, w, 2);
    ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(x, h * 0.66, h * 0.06, 0, Math.PI * 2); ctx.fill();
    for (let i = 0; i < 4; i++) { const tip = clamp(spring(t - 0.32 - i * 0.07, 300, 26)) * (i === 3 ? 1.1 : 1.3);
      with_(ctx, () => { ctx.translate(w * (0.46 + i * 0.08), h * 0.72); ctx.rotate(Math.min(tip, 1.25)); ctx.fillStyle = p.fg; ctx.fillRect(-3, -h * 0.26, 6, h * 0.26); }); }
    const press = kick(t - 0.62, 300, 16); ctx.fillStyle = p.a; rr(ctx, w * 0.8, h * 0.6 + press * 4, w * 0.12, h * 0.12 - press * 4, 5); ctx.fill();
  },
  // Frost resolve: new cards arrive frosted (blur 40 px, 60%, 97%) and sharpen after landing in 0.35 s.
  "frost-resolve": ({ ctx, w, h, p }, t) => {
    [0, 1, 2].forEach((i) => { const land = spring(t - 0.1 - i * 0.1, 260, 26), sharp = E.out(seg(t, 0.3 + i * 0.1, 0.5 + i * 0.1));
      with_(ctx, () => { ctx.filter = `blur(${(1 - sharp) * 12}px)`; ctx.globalAlpha = lerp(0.6, 1, sharp); ctx.translate(w * (0.22 + i * 0.28), h / 2 + (1 - land) * h * 0.4); ctx.scale(lerp(0.97, 1, sharp), lerp(0.97, 1, sharp));
        ctx.fillStyle = [p.a, p.b, p.c][i]; rr(ctx, -w * 0.11, -h * 0.25, w * 0.22, h * 0.5, 10); ctx.fill(); }); });
  },
  // Decaying bounce: hops of −200, −90, −35, −12 with shrinking gaps; sharp velocity at contact, zero at the apex.
  "decay-bounce": ({ ctx, w, h, p }, t) => {
    const hops = [[0.05, 0.35, 0.36], [0.35, 0.55, 0.16], [0.55, 0.68, 0.064], [0.68, 0.76, 0.022]];
    let y = 0; for (const [a, b, amp] of hops) if (t >= a && t < b) { const u = (t - a) / (b - a); y = 4 * amp * u * (1 - u); }
    ctx.fillStyle = p.line; ctx.fillRect(w * 0.2, h * 0.8, w * 0.6, 2);
    ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(lerp(w * 0.25, w * 0.7, seg(t, 0.05, 0.8)), h * 0.8 - h * 0.08 - y * h * 1.4, h * 0.08, 0, Math.PI * 2); ctx.fill();
  },
  // Particle assembly: seeded dots arc in leftmost-first and pack the mark's true shape, landing by 70%.
  "particle-assemble": ({ ctx, w, h, p }, t) => {
    const r = rng(11);
    for (let i = 0; i < 90; i++) { const a = r() * Math.PI * 2, rad = Math.sqrt(r()) * h * 0.22, tx = w / 2 + Math.cos(a) * rad, ty = h / 2 + Math.sin(a) * rad;
      const sx = r() * w, sy = r() < 0.5 ? -10 : h + 10, e = E.inOut(seg(t, 0.05 + (tx / w) * 0.3, 0.45 + (tx / w) * 0.3));
      const x = lerp(sx, tx, e), y = lerp(sy, ty, e) - Math.sin(e * Math.PI) * h * 0.15; ctx.fillStyle = rad < h * 0.1 ? p.a : p.b; ctx.fillRect(x - 1.5, y - 1.5, 3, 3); }
  },
  // Bars → line: bars slim left to right while a line draws over their tops; dots pop as it reaches them.
  "bars-to-line": ({ ctx, w, h, p }, t) => {
    const vals = [0.3, 0.45, 0.4, 0.62, 0.55, 0.8], n = vals.length, slim = E.inOut(seg(t, 0.1, 0.45)), draw = seg(t, 0.4, 0.8);
    const X = (i: number) => w * (0.15 + i * 0.14), Y = (i: number) => h * (0.85 - vals[i] * 0.7);
    vals.forEach((_, i) => { const bw = lerp(w * 0.09, 3, clamp(slim * n - i)); ctx.fillStyle = p.line; ctx.fillRect(X(i) - bw / 2, Y(i), bw, h * 0.85 - Y(i)); });
    ctx.strokeStyle = p.a; ctx.lineWidth = 3; ctx.beginPath(); const L = draw * (n - 1);
    for (let i = 0; i <= Math.floor(L); i++) { i ? ctx.lineTo(X(i), Y(i)) : ctx.moveTo(X(i), Y(i)); }
    const k = Math.floor(L); if (k < n - 1) ctx.lineTo(lerp(X(k), X(k + 1), L - k), lerp(Y(k), Y(k + 1), L - k)); ctx.stroke();
    for (let i = 0; i <= k; i++) { const pop = spring(t - 0.4 - (i / (n - 1)) * 0.4, 400, 18); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(X(i), Y(i), 4 * pop, 0, Math.PI * 2); ctx.fill(); }
  },
  // Elastic pill: a selector's leading edge moves on a fast spring, its trailing edge one beat behind.
  "stretch-pill": ({ ctx, w, h, p }, t) => {
    const tabs = 4, tw = w * 0.8 / tabs, x0 = w * 0.1, k = Math.floor(t * 4) % tabs, prev = (k + tabs - 1) % tabs, dt = (t * 4) % 1;
    const lead = lerp(prev, k, spring(dt * 0.6, 420, 30)), trail = lerp(prev, k, spring(dt * 0.6 - 0.06, 300, 26));
    const a = Math.min(lead, trail), b = Math.max(lead, trail);
    for (let i = 0; i < tabs; i++) { ctx.fillStyle = p.line; rr(ctx, x0 + i * tw + 4, h * 0.42, tw - 8, h * 0.16, h * 0.08); ctx.fill(); }
    ctx.fillStyle = p.b; rr(ctx, x0 + a * tw + 4, h * 0.42, (b - a) * tw + tw - 8, h * 0.16, h * 0.08); ctx.fill();
  },
  // Build lockup: base mark from 80%, accents with 80 ms stagger, then the wordmark letters rise; settle 104 → 100%.
  "build-lockup": (g, t) => {
    const { ctx, w, h, p } = g, base = spring(t - 0.05, 260, 20), settle = 1 + 0.04 * Math.sin(seg(t, 0.62, 0.72) * Math.PI);
    ctx.translate(w / 2, h / 2); ctx.scale(settle, settle); ctx.translate(-w / 2, -h / 2);
    with_(ctx, () => { ctx.translate(w * 0.3, h / 2); ctx.scale(lerp(0.8, 1, base), lerp(0.8, 1, base)); ctx.globalAlpha = clamp(base); ctx.fillStyle = p.a; rr(ctx, -h * 0.15, -h * 0.15, h * 0.3, h * 0.3, h * 0.08); ctx.fill(); });
    [0, 1].forEach((i) => { const k = spring(t - 0.2 - i * 0.08, 300, 18); ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(w * 0.3 + h * (0.17 - i * 0.34) * 0.7, h / 2 - h * 0.17, h * 0.035 * k, 0, Math.PI * 2); ctx.fill(); });
    "STUDIO".split("").forEach((ch, i) => { const k = E.back(seg(t, 0.32 + i * 0.04, 0.55 + i * 0.04)); with_(ctx, () => { ctx.beginPath(); ctx.rect(w * 0.42, h * 0.38, w * 0.5, h * 0.24); ctx.clip();
      txt(g, ch, w * 0.47 + i * h * 0.13, h / 2 + (1 - Math.min(k, 1.1)) * h * 0.24, h * 0.18); }); });
  },
  // Artifact ring: small cards orbit a centre line on a shared ellipse, size and opacity scaled by depth.
  "artifact-ring": (g, t) => {
    const { ctx, w, h, p } = g, n = 8, items = Array.from({ length: n }, (_, i) => { const a = (i / n) * Math.PI * 2 + t * Math.PI * 2; return { a, z: Math.sin(a) }; }).sort((x, y) => x.z - y.z);
    const draw = (it: { a: number; z: number }) => { const s = lerp(0.55, 1, (it.z + 1) / 2); with_(ctx, () => { ctx.globalAlpha = lerp(0.35, 1, (it.z + 1) / 2); ctx.translate(w / 2 + Math.cos(it.a) * w * 0.38, h / 2 + it.z * h * 0.14); ctx.scale(s, s); ctx.fillStyle = it.z > 0 ? p.b : "#2a2a36"; rr(ctx, -h * 0.1, -h * 0.07, h * 0.2, h * 0.14, 4); ctx.fill(); }); };
    items.filter((i) => i.z < 0).forEach(draw); txt(g, "one line", w / 2, h / 2, h * 0.15, { weight: 700 }); items.filter((i) => i.z >= 0).forEach(draw);
  },
  // Four-phase kinetic punch: wind-up 100 → 92%, punch to 108%, settle 100%, then a 0.3 Hz idle drift.
  "kinetic-punch": (g, t) => {
    const s = t < 0.12 ? lerp(1, 0.92, E.out(seg(t, 0, 0.12))) : t < 0.26 ? lerp(0.92, 1.08, E.out(seg(t, 0.12, 0.26))) : t < 0.42 ? lerp(1.08, 1, E.inOut(seg(t, 0.26, 0.42))) : 1 + Math.sin(t * 6) * 0.004;
    g.ctx.translate(g.w / 2, g.h / 2); g.ctx.scale(s, s); txt(g, "PUNCH", 0, 0, g.h * 0.3, { color: g.p.a });
  },
  // Spin-implode exit: letters spin 160°, blur 6 px and scale to 0 from the edges inwards, 25 ms each.
  "char-implode": (g, t) => {
    const s = "GONE", size = g.h * 0.32, n = s.length;
    [...s].forEach((ch, i) => { const order = Math.min(i, n - 1 - i), e = E.in(seg(t, 0.3 + order * 0.05, 0.55 + order * 0.05));
      with_(g.ctx, () => { g.ctx.filter = `blur(${e * 4}px)`; g.ctx.translate(g.w / 2 + (i - (n - 1) / 2) * size * 0.62, g.h / 2); g.ctx.rotate(e * 2.8); g.ctx.scale(1 - e, 1 - e); txt(g, ch, 0, 0, size); }); });
  },
};
