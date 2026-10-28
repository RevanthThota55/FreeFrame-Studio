import { E, charXs, clamp, lerp, noise1, rng, rr, seg, spring, txt, with_, type Draw, type G } from "../engine";

const sceneA = (g: G, label = "A") => { g.ctx.fillStyle = "#15151d"; g.ctx.fillRect(0, 0, g.w, g.h); txt(g, label, g.w / 2, g.h / 2, g.h * 0.28, { color: g.p.mute }); };
const sceneB = (g: G, label = "B") => { g.ctx.fillStyle = g.p.a; g.ctx.fillRect(0, 0, g.w, g.h); txt(g, label, g.w / 2, g.h / 2, g.h * 0.28, { color: "#0b0b10" }); };

/** Seam craft and kinetic devices (HyperFrames-derived) plus the remaining library moves. */
export const seam: Record<string, Draw> = {
  // Speed-matched hard cut: hero accelerates left (power4.in), cut mid-motion, next hero keeps sliding (power4.out).
  "cut-the-curve": (g, t) => {
    const cut = 0.45, { ctx, w, h, p } = g; ctx.fillStyle = "#15151d"; ctx.fillRect(0, 0, w, h);
    if (t < cut) { const e = Math.pow(seg(t, 0.25, cut), 4); ctx.globalAlpha = 1 - seg(e, 0, 0.3); txt(g, "BEFORE", w / 2 - e * w * 0.25, h / 2, h * 0.2); }
    else { const e = 1 - Math.pow(1 - seg(t, cut, 0.75), 4); ctx.globalAlpha = lerp(0.35, 1, e); txt(g, "AFTER", w / 2 + (1 - e) * w * 0.25, h / 2, h * 0.2, { color: p.a }); }
  },
  // Waterfall cut: line A peels away word by word while line B cascades in mid-flight.
  "waterfall-cut": (g, t) => {
    const a = ["old", "way", "out"], b = ["new", "way", "in"], { w, h, p } = g;
    a.forEach((s, i) => { const e = Math.pow(seg(t, 0.2 + i * 0.04, 0.42 + i * 0.04), 3); g.ctx.globalAlpha = 1 - seg(e, 0, 0.5); txt(g, s, w * (0.28 + i * 0.22) - e * w * 0.3, h * 0.5, h * 0.17, { color: p.mute }); });
    b.forEach((s, i) => { const e = 1 - Math.pow(1 - seg(t, 0.36 + i * 0.05, 0.6 + i * 0.05), 4); g.ctx.globalAlpha = t < 0.36 + i * 0.05 ? 0 : lerp(0.35, 1, e); txt(g, s, w * (0.28 + i * 0.22) + (1 - e) * w * 0.3, h * 0.5, h * 0.17, { color: i === 0 ? p.a : p.fg }); });
  },
  // Rack-blur cut: defocus to a 10 px peak, swap on the peak frame, snap sharp with slight lens breathing.
  "rack-blur-cut": (g, t) => {
    const peak = 0.45, b = t < peak ? E.quadIn(seg(t, 0.2, peak)) : 1 - E.out(seg(t, peak, 0.7)), s = 1 + b * 0.06;
    g.ctx.filter = `blur(${b * 8}px)`; g.ctx.translate(g.w / 2, g.h / 2); g.ctx.scale(s, s); g.ctx.translate(-g.w / 2, -g.h / 2);
    t < peak ? sceneA(g, "focus") : sceneB(g, "pulled");
  },
  // Waterfall entry: words whip up from below in an accelerating wave, opacity jumps (no fade), power4.out.
  "waterfall-entry": (g, t) => {
    const ws = ["words", "whip", "up"], { w, h, p } = g;
    ws.forEach((s, i) => { const st = 0.12 + i * 0.07 - i * i * 0.008, e = 1 - Math.pow(1 - seg(t, st, st + 0.12), 4);
      if (t >= st) txt(g, s, w * (0.24 + i * 0.26), h * 0.52 + (1 - e) * h * (i === 0 ? 0.3 : 0.2), h * 0.17, { color: i === 1 ? p.a : p.fg }); });
  },
  // Extended keyframe: 87% of the distance in the first 20% of the time, then a slow creep until the cut.
  "extended-keyframe": ({ ctx, w, h, p }, t) => {
    const u = seg(t, 0.08, 0.92), e = u < 0.2 ? 0.87 * (1 - Math.pow(1 - u / 0.2, 3)) : 0.87 + 0.13 * (1 - Math.exp(-(u - 0.2) / 0.29)) / (1 - Math.exp(-0.8 / 0.29));
    const x = lerp(-w * 0.1, w * 0.62, e), v = u < 0.2 ? 1 - u / 0.2 : 0;
    for (let k = 1; k <= 5 && v > 0.05; k++) { ctx.globalAlpha = 0.18 * v; ctx.fillStyle = p.b; rr(ctx, x - k * 9 * v - h * 0.14, h * 0.36, h * 0.28, h * 0.28, 8); ctx.fill(); }
    ctx.globalAlpha = 1; ctx.fillStyle = p.b; rr(ctx, x - h * 0.14, h * 0.36, h * 0.28, h * 0.28, 8); ctx.fill();
  },
  // Shutter blur: sub-frame samples averaged along the real path (180°), sharp at rest.
  "shutter-blur": ({ ctx, w, h, p }, t) => {
    const pos = (u: number) => lerp(w * 0.12, w * 0.88, E.inOut(seg(u, 0.1, 0.6))), n = 10, sh = 0.5 / 60 * 8;
    ctx.globalCompositeOperation = "lighter";
    for (let i = 0; i < n; i++) { const x = pos(t - sh + (i / n) * sh); ctx.globalAlpha = 1 / n * 1.6; ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(x, h / 2, h * 0.13, 0, Math.PI * 2); ctx.fill(); }
  },
  // Directional streak: blur only along the travel axis, razor sharp on landing.
  "directional-streak": (g, t) => {
    const e = E.out(seg(t, 0.15, 0.5)), v = (1 - e) * 30 * (t > 0.15 ? 1 : 0), { ctx, w, h, p } = g;
    for (let k = 0; k < 8 && v > 1; k++) { ctx.globalAlpha = 0.12; txt(g, "STREAK", lerp(-w * 0.3, w / 2, e) - k * v * 0.35, h / 2, h * 0.22, { color: p.a }); }
    ctx.globalAlpha = 1; txt(g, "STREAK", lerp(-w * 0.3, w / 2, e), h / 2, h * 0.22, { color: p.a });
  },
  // Text match cut: line A becomes line B at the speed peak of one scale curve (170% → 100%), no crossfade.
  "text-match-cut": (g, t) => {
    const u = seg(t, 0.1, 0.8), e = bezier85(u), s = lerp(1.7, 1, e), { w, h, p } = g;
    g.ctx.translate(w / 2, h / 2); g.ctx.scale(s, s); txt(g, u < 0.5 ? "IDEA" : "MADE", 0, 0, h * 0.24, { color: u < 0.5 ? p.fg : p.a });
    if (Math.abs(u - 0.5) < 0.04) { g.ctx.fillStyle = p.b; g.ctx.fillRect(-w, -1.5, w * 2, 3); }
  },
  // Headline slam: drops from 160% on expo-out, the stage jolts for 3 frames, drift hold.
  "headline-slam": (g, t) => {
    const e = E.out(seg(t, 0.1, 0.35)), s = lerp(1.6, 1, e), r = rng(Math.floor(t * 60)), jolt = t > 0.3 && t < 0.35 ? 5 : 0;
    g.ctx.translate(g.w / 2 + (r() - 0.5) * jolt, g.h / 2 + (r() - 0.5) * jolt); g.ctx.scale(s, s); g.ctx.globalAlpha = clamp(e * 4);
    txt(g, "HEAVY", 0, 0, g.h * 0.3, { weight: 900, color: g.p.fg });
  },
  // 3D scatter → assemble: a seeded cloud of glyphs spins and collapses into the word.
  "depth-scatter": (g, t) => {
    const s = "ASSEMBLE", xs = charXs(g, s, g.w / 2, g.h * 0.16, 800), r = rng(3), e = E.out(seg(t, 0.1, 0.6)), spin = (1 - e) * 0.9;
    xs.forEach((x, i) => { const a = r() * Math.PI * 2, rad = (0.4 + r() * 0.6) * g.h * 0.7, z = r();
      with_(g.ctx, () => { g.ctx.translate(lerp(g.w / 2 + Math.cos(a + spin) * rad * 1.4, x, e), lerp(g.h / 2 + Math.sin(a + spin) * rad * 0.6, g.h / 2, e)); g.ctx.rotate((1 - e) * (r() - 0.5) * 6);
        const sc = lerp(0.5 + z, 1, e); g.ctx.scale(sc, sc); g.ctx.globalAlpha = lerp(0.4 + z * 0.6, 1, e); txt(g, s[i], 0, 0, g.h * 0.16, { color: i % 3 ? g.p.fg : g.p.a }); }); });
  },
  // Flip decode: letters hinge up flickering seeded glyphs, then the real letter clicks in.
  "hacker-flip": (g, t) => {
    const s = "DECODE", G0 = "#%&@$*+=?", xs = charXs(g, s, g.w / 2, g.h * 0.24, 800);
    xs.forEach((x, i) => { const e = E.out(seg(t, 0.08 + i * 0.06, 0.4 + i * 0.06)), sy = Math.max(0.03, Math.sin(e * Math.PI / 2)), done = e > 0.92;
      const ch = done ? s[i] : G0[Math.floor((t * 60) / 4 + i * 3) % G0.length];
      with_(g.ctx, () => { g.ctx.translate(x, g.h / 2); g.ctx.scale(1, sy); txt(g, e > 0 ? ch : "", 0, 0, g.h * 0.24, { color: done ? g.p.fg : g.p.b }); }); });
  },
  // Slit-scan: each row shows the subject at a staggered time; the smear zips shut.
  "slit-scan": ({ ctx, w, h, p }, t) => {
    const rows = 24, zip = E.inOut(seg(t, 0.45, 0.85));
    for (let i = 0; i < rows; i++) { const off = (1 - zip) * (i / rows) * 0.35, x = lerp(w * 0.15, w * 0.7, E.inOut(seg(t - off, 0.05, 0.45)));
      with_(ctx, () => { ctx.beginPath(); ctx.rect(0, (h / rows) * i, w, h / rows + 0.5); ctx.clip(); ctx.fillStyle = p.a; ctx.beginPath(); ctx.arc(x, h / 2, h * 0.24, 0, Math.PI * 2); ctx.fill(); }); }
  },
  // Torn paper: a fibrous tear crosses the frame; the sheet lifts away showing its white core.
  "torn-paper": (g, t) => {
    const { ctx, w, h } = g, e = t < 0.3 ? 0.2 * E.quadIn(seg(t, 0.1, 0.3)) : 0.2 + 0.8 * E.out(seg(t, 0.3, 0.75)), r = rng(2);
    sceneB(g); const pts: [number, number][] = []; for (let i = 0; i <= 22; i++) pts.push([lerp(w * 0.3, w * 0.75, i / 22) + (r() - 0.5) * 14, (h * i) / 22]);
    with_(ctx, () => { ctx.translate(-e * w * 0.9, e * h * 0.1); ctx.rotate(-e * 0.15); ctx.beginPath(); ctx.moveTo(-w, 0); pts.forEach(([x, y]) => ctx.lineTo(x, y)); ctx.lineTo(-w, h); ctx.closePath();
      ctx.shadowColor = "rgba(0,0,0,.5)"; ctx.shadowBlur = 14; ctx.fillStyle = "#f3eee4"; ctx.fill(); ctx.shadowBlur = 0; ctx.save(); ctx.clip(); ctx.fillStyle = "#15151d";
      ctx.beginPath(); ctx.moveTo(-w, 0); pts.forEach(([x, y]) => ctx.lineTo(x - 8, y)); ctx.lineTo(-w, h); ctx.fill(); ctx.restore(); });
  },
  // Ink bleed: seeded ink blobs bloom and merge (blur + threshold), then contract into a crisp mark.
  "ink-bleed": ({ ctx, w, h, p }, t) => {
    const r = rng(8), grow = Math.sin(seg(t, 0.05, 0.75) * Math.PI) * 0.9 + 0.1 * seg(t, 0.6, 0.75);
    ctx.fillStyle = "#e9e1cf"; ctx.fillRect(0, 0, w, h);
    with_(ctx, () => { ctx.filter = "blur(6px) contrast(16)"; ctx.fillStyle = "#e9e1cf"; ctx.fillRect(0, 0, w, h); ctx.fillStyle = "#111";
      for (let i = 0; i < 5; i++) { ctx.beginPath(); ctx.arc(w / 2 + (r() - 0.5) * w * 0.4 * grow, h / 2 + (r() - 0.5) * h * 0.4 * grow, h * (0.08 + r() * 0.1) * (0.3 + grow), 0, Math.PI * 2); ctx.fill(); } });
    if (t > 0.7) txt({ ctx, w, h, p }, "INK", w / 2, h / 2, h * 0.22, { color: p.a, weight: 900 });
  },
  // Camera push-through: the rig scales 1 → 2 into the text (power2.in), cut, the new text is born at 1.5 and settles.
  "push-through": (g, t) => {
    const cut = 0.4, s = t < cut ? lerp(1, 2, E.quadIn(seg(t, 0.1, cut))) : lerp(1.5, 1, E.out(seg(t, cut, 0.8)));
    g.ctx.translate(g.w / 2, g.h / 2); g.ctx.scale(s, s); g.ctx.translate(-g.w / 2, -g.h / 2); t < cut ? sceneA(g, "INTO") : sceneB(g, "WORLD");
  },
  // Shot-size camera: leans in on the element that is "speaking" (MCU), then back to wide.
  "shot-size-camera": (g, t) => {
    const { ctx, w, h, p } = g, focus = t < 0.5 ? 0 : 1, k = E.inOut(seg(t % 0.5, 0.05, 0.35)), z = lerp(1, 1.9, Math.sin(k * Math.PI));
    const tx = [w * 0.3, w * 0.7][focus]; ctx.translate(w / 2, h / 2); ctx.scale(z, z); ctx.translate(-lerp(w / 2, tx, Math.sin(k * Math.PI)), -h / 2);
    [w * 0.3, w * 0.7].forEach((x, i) => { ctx.fillStyle = i === focus ? p.a : "#2a2a36"; rr(ctx, x - h * 0.16, h * 0.32, h * 0.32, h * 0.36, 8); ctx.fill(); });
  },
  // 3D sentence pan: the camera dollies along an over-wide line; words wake (0.2 → 1) as they pass the centre.
  "sentence-pan": (g, t) => {
    const ws = ["the", "camera", "reads", "the", "line", "aloud"], x0 = lerp(g.w * 0.4, -g.w * 1.6, E.inOut(seg(t, 0.05, 0.95)));
    let x = x0; g.ctx.font = `800 ${g.h * 0.2}px ${g.p.display}`;
    ws.forEach((s) => { const ww = g.ctx.measureText(s).width, cx = x + ww / 2, d = Math.abs(cx - g.w / 2) / (g.w * 0.5), on = clamp(1 - d);
      g.ctx.globalAlpha = lerp(0.2, 1, on); txt(g, s, cx, g.h / 2 + (1 - on) * 6, g.h * 0.2 * lerp(0.96, 1, on), { color: on > 0.8 ? g.p.a : g.p.fg }); x += ww + g.h * 0.08; });
  },
  // Stretch letters: shoot up stretched (scaleY 1.45) with vertical blur, settle sharp.
  "stretch-letters": (g, t) => {
    const s = "RISE", xs = charXs(g, s, g.w / 2, g.h * 0.32, 800);
    xs.forEach((x, i) => { const e = 1 - Math.pow(1 - seg(t, 0.08 + i * 0.03, 0.5 + i * 0.03), 4);
      with_(g.ctx, () => { g.ctx.filter = `blur(${(1 - e) * 4}px)`; g.ctx.translate(x, g.h * 0.66 + (1 - e) * g.h * 0.25); g.ctx.scale(1, lerp(1.45, 1, e)); txt(g, s[i], 0, -g.h * 0.16, g.h * 0.32, { color: i === 0 ? g.p.a : g.p.fg }); }); });
  },
  // Page burn: a noisy fire front eats scene A from a corner over black; scene B rises at 90%.
  "page-burn": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.05, 0.7)), R = e * Math.hypot(w, h) * 1.05;
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, w, h);
    with_(ctx, () => { ctx.globalAlpha = seg(t, 0.62, 0.85); sceneB(g); });
    with_(ctx, () => { ctx.beginPath(); ctx.rect(0, 0, w, h); ctx.moveTo(R, 0);
      for (let i = 0; i <= 40; i++) { const a = (i / 40) * Math.PI / 2, rr2 = R + noise1(i * 0.6, 4) * 18 + noise1(i * 1.7, 9) * 8; ctx.lineTo(Math.cos(a) * rr2, Math.sin(a) * rr2); } ctx.closePath(); ctx.clip("evenodd"); sceneA(g); });
    ctx.strokeStyle = "rgba(255,140,40,.8)"; ctx.lineWidth = 3; ctx.beginPath(); for (let i = 0; i <= 40; i++) { const a = (i / 40) * Math.PI / 2, rr2 = R + noise1(i * 0.6, 4) * 18 + noise1(i * 1.7, 9) * 8; i ? ctx.lineTo(Math.cos(a) * rr2, Math.sin(a) * rr2) : ctx.moveTo(rr2, 0); } ctx.stroke();
    void p;
  },
  // Object-through-lens wipe: a thick brand object sweeps past the lens and covers the cut.
  "object-wipe": (g, t) => {
    const e = E.inOut(seg(t, 0.15, 0.75)), x = lerp(-g.w * 0.8, g.w * 1.8, e), cut = e > 0.5;
    cut ? sceneB(g) : sceneA(g);
    with_(g.ctx, () => { g.ctx.translate(x, g.h * 0.5); g.ctx.rotate(-0.35); g.ctx.fillStyle = g.p.b; g.ctx.shadowColor = "rgba(0,0,0,.5)"; g.ctx.shadowBlur = 20; rr(g.ctx, -g.w * 0.45, -g.h * 1.1, g.w * 0.9, g.h * 2.2, 30); g.ctx.fill(); });
  },
  // Tile flip: tiles under a sweeping field lift, tilt and flip to the rear headline.
  "tile-flip": (g, t) => {
    const { ctx, w, h, p } = g, n = 10, m = 6, cw = w / n, ch = h / m, fx = lerp(-w * 0.2, w * 1.2, seg(t, 0.05, 0.8));
    for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) { const cx = i * cw + cw / 2, f = clamp((fx - cx) / (w * 0.25)), sx = Math.abs(Math.cos(f * Math.PI)), lift = Math.sin(f * Math.PI);
      ctx.fillStyle = f < 0.5 ? "#1d1d28" : p.a; ctx.globalAlpha = 1 - lift * 0.3; ctx.fillRect(i * cw + cw * (1 - sx) / 2, j * ch + 1 - lift * 3, cw * sx - 1, ch - 2); }
    ctx.globalAlpha = 1; if (t > 0.7) txt(g, "REAR", w / 2, h / 2, h * 0.24, { color: "#0b0b10" });
  },
  // Operated camera: follow keys lead the subject by 0.1 s, a two-sine float, a kick only on the hit.
  "operated-camera": ({ ctx, w, h, p }, t) => {
    const subj = (u: number) => lerp(w * 0.1, w * 0.9, E.inOut(seg(u, 0.05, 0.8))), cam = subj(t + 0.06) - w / 2;
    const float = Math.sin(t * 9) * 2 + Math.sin(t * 5.3) * 1.5, kickA = t > 0.8 && t < 0.84 ? 4 : 0;
    ctx.translate(-cam * 0.85, float + kickA);
    ctx.fillStyle = p.line; for (let i = -10; i < 30; i++) ctx.fillRect(i * w * 0.08, h * 0.72, 2, 2);
    ctx.fillStyle = p.b; ctx.beginPath(); ctx.arc(subj(t), h * 0.5, h * 0.1, 0, Math.PI * 2); ctx.fill();
  },
  // Continuous canvas: the camera glides over artboards; the selected one is sharp, neighbours blur by depth.
  "continuous-canvas": ({ ctx, w, h, p }, t) => {
    const k = Math.floor(t * 3) % 3, glide = lerp(k, (k + 1) % 3 === 0 ? k : k + 1, E.inOut(seg((t * 3) % 1, 0.6, 1)));
    for (let i = 0; i < 4; i++) { const dx = (i - glide) * w * 0.42, d = Math.abs(i - glide);
      with_(ctx, () => { ctx.filter = `blur(${Math.min(5, d * 4)}px)`; ctx.globalAlpha = lerp(1, 0.5, Math.min(1, d)); ctx.fillStyle = [p.a, p.b, p.c, p.a][i]; rr(ctx, w / 2 + dx - w * 0.17, h * 0.25, w * 0.34, h * 0.5, 10); ctx.fill(); }); }
  },
  // Glass lens: a lens glides over a list; inside it one row is sharp and magnified 1.1×.
  "glass-lens": (g, t) => {
    const { ctx, w, h, p } = g, ly = lerp(h * 0.25, h * 0.75, (Math.sin(t * Math.PI * 2) + 1) / 2);
    const rows = () => { for (let i = 0; i < 6; i++) { ctx.fillStyle = i === 2 ? p.a : "#3a3a48"; ctx.fillRect(w * 0.2, h * (0.12 + i * 0.14), w * (0.6 - (i % 3) * 0.1), h * 0.06); } };
    with_(ctx, () => { ctx.filter = "blur(3px)"; rows(); });
    with_(ctx, () => { ctx.beginPath(); ctx.arc(w / 2, ly, h * 0.2, 0, Math.PI * 2); ctx.clip(); ctx.translate(w / 2, ly); ctx.scale(1.1, 1.1); ctx.translate(-w / 2, -ly); rows(); });
    ctx.strokeStyle = "rgba(255,255,255,.5)"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(w / 2, ly, h * 0.2, 0, Math.PI * 2); ctx.stroke();
  },
  // Seeded random pop-in: cells appear at fixed random times (seedRandom), 0.4 s each.
  "seeded-pop-grid": ({ ctx, w, h, p }, t) => {
    const r = rng(21), n = 7, m = 4, s = h * 0.15;
    for (let j = 0; j < m; j++) for (let i = 0; i < n; i++) { const st = 0.05 + r() * 0.45, k = spring(t - st, 300, 20), x = w / 2 + (i - (n - 1) / 2) * s * 1.2, y = h / 2 + (j - (m - 1) / 2) * s * 1.2;
      with_(ctx, () => { ctx.translate(x, y); ctx.scale(k * 0.9 + 0.1 * clamp(k), k); ctx.globalAlpha = clamp(k); ctx.fillStyle = r() < 0.18 ? p.a : "#2a2a36"; rr(ctx, -s / 2, -s / 2, s, s, 4); ctx.fill(); }); }
  },
  // Materializing result: an empty shell, then regions fill in order, then the card settles larger.
  "materialize-result": ({ ctx, w, h, p }, t) => {
    const shell = spring(t - 0.05, 260, 24), settle = 1 + 0.03 * Math.sin(seg(t, 0.55, 0.7) * Math.PI);
    ctx.translate(w / 2, h / 2); ctx.scale(shell * settle, shell * settle);
    ctx.fillStyle = "#1d1d28"; rr(ctx, -w * 0.3, -h * 0.32, w * 0.6, h * 0.64, 12); ctx.fill();
    [[0.25, p.b, 0.25], [0.33, p.fg, 0.4], [0.41, p.a, 0.3]].forEach(([st, c, ww], i) => { const on = seg(t, st as number, (st as number) + 0.06);
      ctx.fillStyle = on > 0.5 ? (c as string) : "#2a2a36"; rr(ctx, -w * 0.24, -h * 0.2 + i * h * 0.16, w * (ww as number), h * 0.08, 4); ctx.fill(); });
  },
  // Per-line direction mix: line one rises, line two slides in, line three pops and hops.
  "line-variety": (g, t) => {
    const { w, h, p } = g, a = E.out(seg(t, 0.05, 0.35)), b = E.out(seg(t, 0.18, 0.48)), c = clamp(E.back(seg(t, 0.32, 0.6)), 0, 1.2);
    const hop = t > 0.62 && t < 0.86 ? Math.abs(Math.sin(seg(t, 0.62, 0.86) * Math.PI * 3)) * 5 : 0;
    with_(g.ctx, () => { g.ctx.beginPath(); g.ctx.rect(0, h * 0.14, w, h * 0.22); g.ctx.clip(); txt(g, "rises", w / 2, h * 0.25 + (1 - a) * h * 0.22, h * 0.16); });
    txt(g, "slides", w / 2 - (1 - b) * w * 0.7, h * 0.5, h * 0.16);
    with_(g.ctx, () => { g.ctx.translate(w / 2, h * 0.76 - hop); g.ctx.scale(lerp(2.2, 1, Math.min(c, 1)), lerp(2.2, 1, Math.min(c, 1))); g.ctx.globalAlpha = clamp(c * 3); txt(g, "pops", 0, 0, h * 0.16, { color: p.a }); });
  },
  // Headline becomes layout: the two halves of a headline fly into an editorial page.
  "headline-reflow": (g, t) => {
    const { ctx, w, h, p } = g, e = E.inOut(seg(t, 0.15, 0.55));
    txt(g, "BIG", lerp(w * 0.38, w * 0.22, e), lerp(h / 2, h * 0.2, e), lerp(h * 0.24, h * 0.14, e));
    txt(g, "IDEA", lerp(w * 0.64, w * 0.42, e), lerp(h / 2, h * 0.2, e), lerp(h * 0.24, h * 0.14, e), { color: p.a });
    [[0.6, 0.62], [0.66, 0.5], [0.72, 0.55]].forEach(([st, ww], i) => { ctx.fillStyle = "#3a3a48"; ctx.fillRect(w * 0.12, h * (0.4 + i * 0.12), w * ww * seg(t, st, st + 0.1), h * 0.05); });
    ctx.fillStyle = p.b; ctx.globalAlpha = seg(t, 0.58, 0.68); rr(ctx, w * 0.64, h * 0.38, w * 0.26, h * 0.42, 6); ctx.fill();
  },
};

/** cubic-bezier(.85,0,.15,1) without importing the factory here (kept local for the match cut). */
function bezier85(x: number) { const y = x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; return lerp(y, x < 0.5 ? 8 * x ** 4 : 1 - 8 * (1 - x) ** 4, 0.5); }
