// Kinetic primitives shared by all styles: easing presets, time helpers, speed-shaped directional blur,
// sliced-band text reveals and in-place word swaps. Style-neutral: pass colours/faces from the style card.
import React from 'react';
import {Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {FACE} from './typefaces';

const INK = '#F2F0EA';
export const OUT = Easing.bezier(0.16, 1, 0.3, 1);      // fast in, long settle
export const INOUT = Easing.bezier(0.77, 0, 0.175, 1);  // strong on-screen moves
export const SNAP = Easing.bezier(0.7, 0, 0.2, 1);

export const useT = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return f / fps;
};
/** 0..1 progress of t across [a, b] with easing (clamped). */
export const p = (t: number, a: number, b: number, ease = OUT) =>
  interpolate(t, [a, b], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease});
export const mix = (a: number, b: number, k: number) => a + (b - a) * k;
/** Velocity-shaped motion blur amount for a move that runs a..b (peaks mid-move). */
export const blurOf = (t: number, a: number, b: number, max = 18) => {
  if (t <= a || t >= b) return 0;
  const k = (t - a) / (b - a);
  return max * Math.sin(Math.PI * k) ** 2;
};

/** Directional blur via an SVG filter (CSS blur is isotropic; this smears only along the motion). */
export const DirBlur: React.FC<{id: string; x: number; y?: number}> = ({id, x, y = 0}) => (
  <svg width={0} height={0} style={{position: 'absolute'}}>
    <filter id={id} x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation={`${Math.max(x, 0.001)} ${Math.max(y, 0.001)}`} />
    </filter>
  </svg>
);

/**
 * Text revealed by horizontal bands that slide in from alternating sides (the "LINE" slice effect).
 * inAt/outAt in seconds; `accent` colours given letter indices.
 */
export const SliceText: React.FC<{
  text: string; t: number; inAt: number; outAt?: number; size: number; bands?: number; accent?: Record<number, string>;
  color?: string; weight?: number; tracking?: number; id: string; dur?: number; align?: 'center' | 'left'; font?: string;
}> = ({text, t, inAt, outAt = 1e9, size, bands = 6, accent = {}, color = INK, weight = 800, tracking = -0.04, id, dur = 0.55, align = 'center', font = FACE.interTight}) => {
  const rows = new Array(bands).fill(0).map((_, i) => i);
  return (
    <div style={{position: 'relative', height: size * 1.05, lineHeight: 1}}>
      {rows.map((i) => {
        const st = inAt + i * 0.025;
        const kIn = p(t, st, st + dur, INOUT);
        const kOut = p(t, outAt + i * 0.02, outAt + i * 0.02 + dur * 0.8, INOUT);
        const dir = i % 2 ? 1 : -1;
        const x = (1 - kIn) * dir * 900 + kOut * -dir * 900;
        const bl = blurOf(t, st, st + dur, 22) + blurOf(t, outAt + i * 0.02, outAt + i * 0.02 + dur * 0.8, 22);
        const top = (i / bands) * 100, bottom = 100 - ((i + 1) / bands) * 100;
        return (
          <div key={i} style={{position: 'absolute', inset: 0, clipPath: `inset(${top}% -20% ${bottom}% -20%)`,
            transform: `translateX(${x}px)`, filter: bl > 0.5 ? `url(#${id}-${i})` : undefined, opacity: kIn > 0 && kOut < 1 ? 1 : 0}}>
            <DirBlur id={`${id}-${i}`} x={bl} />
            <div style={{fontFamily: font, fontSize: size, fontWeight: weight, letterSpacing: `${tracking}em`, color, whiteSpace: 'nowrap', textAlign: align}}>
              {text.split('').map((ch, j) => <span key={j} style={{color: accent[j] ?? color}}>{ch}</span>)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

/** Words that swap in place with a vertical slide + blur, each keyed to a VO time. */
export const WordSwap: React.FC<{t: number; items: {w: string; at: number; color?: string}[]; until: number; size: number; font?: string}> = ({t, items, until, size, font = FACE.interTight}) => {
  const idx = items.reduce((acc, it, i) => (t >= it.at ? i : acc), -1);
  if (idx < 0 || t > until + 0.4) return null;
  return (
    <div style={{position: 'relative', height: size * 1.1, overflow: 'hidden'}}>
      {items.map((it, i) => {
        const next = items[i + 1]?.at ?? until;
        const kIn = p(t, it.at, it.at + 0.32, INOUT);
        const kOut = p(t, next - 0.05, next + 0.25, INOUT);
        if (t < it.at || t > next + 0.3) return null;
        const y = (1 - kIn) * size * 1.1 - kOut * size * 1.1;
        const bl = blurOf(t, it.at, it.at + 0.32, 10) + blurOf(t, next - 0.05, next + 0.25, 10);
        return (
          <div key={i} style={{position: 'absolute', inset: 0, textAlign: 'center', transform: `translateY(${y}px)`,
            fontFamily: font, fontWeight: 800, fontSize: size, letterSpacing: '-0.04em', color: it.color ?? INK, lineHeight: 1.05,
            filter: bl > 0.5 ? `blur(${bl * 0.35}px)` : undefined}}>
            {it.w}
          </div>
        );
      })}
    </div>
  );
};
