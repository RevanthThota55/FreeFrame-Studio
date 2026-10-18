import type { Seg } from "./api";

export function tc(t: number, frac = true) {
  if (!isFinite(t)) t = 0;
  const m = Math.floor(t / 60);
  const s = t - m * 60;
  return frac ? `${String(m).padStart(2, "0")}:${s.toFixed(2).padStart(5, "0")}` : `${m}:${String(Math.floor(s)).padStart(2, "0")}`;
}

export function bytes(n: number) {
  if (n > 1e9) return `${(n / 1e9).toFixed(1)} GB`;
  if (n > 1e6) return `${(n / 1e6).toFixed(1)} MB`;
  return `${Math.round(n / 1e3)} KB`;
}

export function ago(ts: number) {
  const d = Date.now() / 1000 - ts;
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.floor(d / 60)}m ago`;
  if (d < 86400) return `${Math.floor(d / 3600)}h ago`;
  return `${Math.floor(d / 86400)}d ago`;
}

const r2 = (x: number) => Math.round(x * 100) / 100;

/** Merge overlapping/touching segments, keeping the flags of the earlier one. */
export function normalize(segs: Seg[]): Seg[] {
  const sorted = [...segs].filter((s) => s.e - s.s > 0.05).sort((a, b) => a.s - b.s);
  const out: Seg[] = [];
  for (const s of sorted) {
    const last = out[out.length - 1];
    if (last && s.s <= last.e + 0.02) last.e = Math.max(last.e, s.e);
    else out.push({ ...s });
  }
  return out.map((s) => ({ ...s, s: r2(s.s), e: r2(s.e) }));
}

/** Remove [a,b] from the kept segments (text-based "cut"). */
export function cutRange(segs: Seg[], a: number, b: number): Seg[] {
  const out: Seg[] = [];
  for (const s of segs) {
    if (b <= s.s || a >= s.e) { out.push(s); continue; }
    if (a > s.s) out.push({ ...s, e: a });
    if (b < s.e) out.push({ ...s, s: b, push: false });
  }
  return normalize(out);
}

/** Add [a,b] back into the kept segments (text-based "keep"), padded so cuts land between words. */
export function keepRange(segs: Seg[], a: number, b: number): Seg[] {
  return normalize([...segs, { s: Math.max(0, a - 0.06), e: b + 0.12 }]);
}

export const keptDuration = (segs: Seg[]) => segs.reduce((acc, s) => acc + (s.e - s.s), 0);

export const inSegs = (t: number, segs: Seg[]) => segs.some((s) => t >= s.s && t <= s.e);

/** Output time → source time, for overlays placed with "t". */
export function outToSrc(t: number, segs: Seg[], total: number) {
  if (t < 0) t = total + t;
  let acc = 0;
  for (const s of segs) {
    const d = s.e - s.s;
    if (t <= acc + d) return s.s + (t - acc);
    acc += d;
  }
  return segs.length ? segs[segs.length - 1].e : 0;
}
