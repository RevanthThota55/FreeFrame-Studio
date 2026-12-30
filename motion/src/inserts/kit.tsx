import React from 'react';
import {
  AbsoluteFill, Easing, continueRender, delayRender, interpolate, interpolateColors, spring, useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {FACE} from '../shared/typefaces';
import '../shared/fonts';

// Shared parts for the explainer inserts: full-screen 1080x1920 scenes that render.py overlays on the
// talking head while the voice keeps playing. Every timed prop is `at` = seconds from the insert's start.
// Layout rules: content lives in y 292-1180 (Reels safe zone, above the ASS caption band 1190-1500).

export const FPS = 30;
export type Step = {n: number; of: number; label: string};
export type InsertBase = {
  duration: number;
  title?: string;
  emph?: string;           // word(s) inside `title` set in italic serif + accent
  step?: Step;             // "STEP 2/4 · TOOLS" pill
  accent?: string;         // "marigold" | "peacock" | "rose" | "indigo" | any hex
  bg?: 'scene' | 'none';   // none = transparent (alpha overlay on the footage)
};

export const INK = {
  fg: '#F5F2EC', dim: '#A19FA9', mute: '#6D6B77',
  line: 'rgba(255,255,255,0.09)', lineStrong: 'rgba(255,255,255,0.16)', dark: '#0A0A0F',
};
const ACCENTS: Record<string, string> = {
  marigold: '#FF8A1F', peacock: '#22C7B5', rose: '#FF4D6A', indigo: '#6E6BFF', gold: '#FFC145',
};
const HIGHS: Record<string, string> = {
  '#FF8A1F': '#FFC145', '#22C7B5': '#6FF0DE', '#FF4D6A': '#FF8FA2', '#6E6BFF': '#A9A7FF', '#FFC145': '#FFE09A',
};
export const accentOf = (a?: string) => (a ? ACCENTS[a] ?? a : ACCENTS.marigold);
export const partnerOf = (hex: string) => (hex === ACCENTS.peacock ? ACCENTS.marigold : ACCENTS.peacock);
export const hiOf = (hex: string) => HIGHS[hex.toUpperCase()] ?? hex;
export const PALETTE = ACCENTS;

/** "#RRGGBB" + alpha 0..1 -> "#RRGGBBAA" */
export const alpha = (hex: string, a: number) =>
  hex.length === 7 ? hex + Math.round(Math.max(0, Math.min(1, a)) * 255).toString(16).padStart(2, '0') : hex;

/** Lighten (k>0) or darken (k<0) a #RRGGBB colour. */
export const shade = (hex: string, k: number) => {
  const n = parseInt(hex.slice(1), 16);
  const ch = (v: number) => Math.round(k >= 0 ? v + (255 - v) * k : v * (1 + k));
  const r = ch(n >> 16), g = ch((n >> 8) & 255), b = ch(n & 255);
  return '#' + ((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1);
};

// Font stacks: Latin faces from the offline library, Telugu/Devanagari glyphs fall back per character.
const fam = (f: string) => f.split(',')[0];
const INDIC = "'Telugu', 'Deva'";
export const HEAD = `${fam(FACE.bricolage)}, ${INDIC}, sans-serif`;
export const BODY = `${fam(FACE.interTight)}, ${INDIC}, sans-serif`;
export const SERIF = `${fam(FACE.instrument)}, ${INDIC}, serif`;
export const MONO = `${fam(FACE.jetbrains)}, ${INDIC}, monospace`;

// typefaces.ts preloads upright 700 only; the italic serif and heavier weights would otherwise pop in late.
const fontHandle = delayRender('insert fonts');
Promise.all([
  `italic 400 64px ${fam(FACE.instrument)}`, `800 64px ${fam(FACE.bricolage)}`, `600 64px ${fam(FACE.interTight)}`,
  `500 64px ${fam(FACE.interTight)}`, `500 64px ${fam(FACE.jetbrains)}`, `700 64px ${fam(FACE.jetbrains)}`,
].map((f) => document.fonts.load(f).catch(() => null))).finally(() => continueRender(fontHandle));

// ---------------------------------------------------------------- timing
export const easeOut = Easing.bezier(0.23, 1, 0.32, 1);
export const clamp = {extrapolateLeft: 'clamp' as const, extrapolateRight: 'clamp' as const};
/** 0 -> 1 between `at` and `at + d` seconds, ease-out. */
export const ramp = (t: number, at: number, d = 0.26) => interpolate(t, [at, at + d], [0, 1], {...clamp, easing: easeOut});
/** Low-overshoot spring starting at `at` seconds. */
export const pop = (frame: number, fps: number, at: number, stiffness = 260) =>
  spring({frame: frame - at * fps, fps, config: {damping: 19, stiffness, mass: 0.7}});
/** 0 -> 1 -> 0 hump over [at, at + d] (for one-off bumps). */
export const bump = (t: number, at: number, d = 0.32) => Math.sin(Math.PI * interpolate(t, [at, at + d], [0, 1], clamp));
export const useSeconds = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return {frame, fps, t: frame / fps};
};

// ---------------------------------------------------------------- background
const Grain: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <svg width={1080} height={1920} style={{position: 'absolute', inset: 0, opacity: 0.07, mixBlendMode: 'overlay'}}>
      <filter id="ins-grain">
        <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves={2} seed={Math.floor(frame / 2) % 6} />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width={1080} height={1920} filter="url(#ins-grain)" />
    </svg>
  );
};

/** Deep ink gradient, two slow drifting glows, a parallax dot grid, grain and vignette. Never static. */
export const SceneBg: React.FC<{accent: string; partner: string}> = ({accent, partner}) => {
  const frame = useCurrentFrame();
  const s = frame / FPS;
  const g1x = 250 + Math.sin(s * 0.42) * 130, g1y = 560 + Math.cos(s * 0.35) * 100;
  const g2x = 840 + Math.cos(s * 0.31) * 120, g2y = 1240 + Math.sin(s * 0.38) * 130;
  const mask = 'radial-gradient(ellipse 85% 62% at 50% 44%, black 25%, transparent 88%)';
  return (
    <AbsoluteFill style={{background: 'linear-gradient(168deg, #0C1124 0%, #080A13 46%, #040509 100%)'}}>
      <AbsoluteFill style={{
        background: `radial-gradient(640px circle at ${g1x}px ${g1y}px, ${alpha(accent, 0.16)}, transparent 70%),
                     radial-gradient(720px circle at ${g2x}px ${g2y}px, ${alpha(partner, 0.13)}, transparent 70%)`,
      }} />
      <AbsoluteFill style={{
        backgroundImage: 'radial-gradient(rgba(255,255,255,0.10) 1.7px, transparent 2px)',
        backgroundSize: '56px 56px', backgroundPosition: `${(s * 4) % 56}px ${-(s * 11) % 56}px`,
        maskImage: mask, WebkitMaskImage: mask,
      }} />
      <Grain />
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 42%, transparent 48%, rgba(0,0,0,0.6) 100%)'}} />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- chrome
export const StepPill: React.FC<{step: Step; accent: string}> = ({step, accent}) => {
  const {t} = useSeconds();
  const p = ramp(t, 0.04, 0.28);
  return (
    <div style={{
      alignSelf: 'flex-start', display: 'flex', alignItems: 'center', gap: 16, padding: '9px 22px 9px 9px',
      borderRadius: 999, background: 'rgba(255,255,255,0.055)', border: `1.5px solid ${INK.lineStrong}`,
      opacity: p, transform: `translateX(${(1 - p) * -28}px)`,
    }}>
      <span style={{
        background: accent, color: INK.dark, fontFamily: MONO, fontWeight: 700, fontSize: 21, letterSpacing: 1.5,
        padding: '7px 15px', borderRadius: 999,
      }}>STEP {step.n}/{step.of}</span>
      <span style={{fontFamily: MONO, fontWeight: 500, fontSize: 21, letterSpacing: 3, color: INK.fg, textTransform: 'uppercase'}}>
        {step.label}
      </span>
      <span style={{display: 'flex', gap: 5, marginLeft: 4}}>
        {new Array(Math.max(1, step.of)).fill(0).map((_, i) => (
          <span key={i} style={{
            width: 18, height: 5, borderRadius: 3,
            background: i < step.n ? accent : 'rgba(255,255,255,0.16)',
            opacity: i === step.n - 1 ? 0.55 + 0.45 * ramp(t, 0.2 + i * 0.05, 0.3) : 1,
          }} />
        ))}
      </span>
    </div>
  );
};

/** Split the title around `emph` (case-insensitive) into words; the emphasis stays one unit. */
const titleTokens = (title: string, emph?: string) => {
  const i = emph ? title.toLowerCase().indexOf(emph.toLowerCase()) : -1;
  const words = (s: string) => s.split(/\s+/).filter(Boolean).map((w) => ({w, em: false}));
  if (i < 0 || !emph) return words(title);
  return [...words(title.slice(0, i)), {w: title.slice(i, i + emph.length), em: true}, ...words(title.slice(i + emph.length))];
};

export const Title: React.FC<{
  title: string; emph?: string; accent: string; size?: number; at?: number; shadow?: boolean; align?: 'left' | 'center';
}> = ({title, emph, accent, size = 82, at = 0.1, shadow = false, align = 'left'}) => {
  const {t} = useSeconds();
  const toks = titleTokens(title, emph);
  return (
    <div style={{
      display: 'flex', flexWrap: 'wrap', justifyContent: align === 'center' ? 'center' : 'flex-start',
      columnGap: size * 0.24, rowGap: 0, maxWidth: 912, alignItems: 'baseline',
      textShadow: shadow ? '0 4px 24px rgba(0,0,0,0.65), 0 2px 4px rgba(0,0,0,0.5)' : undefined,
    }}>
      {toks.map((k, i) => {
        const p = ramp(t, at + i * 0.045, 0.3);
        return (
          <span key={i} style={{
            display: 'inline-block', opacity: p, transform: `translateY(${(1 - p) * 34}px)`,
            filter: p < 1 ? `blur(${(1 - p) * 6}px)` : undefined,
            fontFamily: k.em ? SERIF : HEAD, fontStyle: k.em ? 'italic' : 'normal', fontWeight: k.em ? 400 : 800,
            fontSize: k.em ? size * 1.16 : size, lineHeight: 1.06, letterSpacing: k.em ? -0.5 : -2.4,
            color: k.em ? hiOf(accent) : INK.fg,
          }}>{k.w}</span>
        );
      })}
    </div>
  );
};

/** Card surface. `lit` 0..1 moves the border to the accent and adds a soft glow. */
export const glass = (accent: string, lit = 0, solid = false): React.CSSProperties => ({
  background: solid
    ? 'linear-gradient(180deg, rgba(22,24,36,0.93), rgba(12,13,22,0.91))'
    : 'linear-gradient(180deg, rgba(255,255,255,0.07), rgba(255,255,255,0.025))',
  border: `1.5px solid ${interpolateColors(lit, [0, 1], ['rgba(255,255,255,0.10)', accent])}`,
  borderRadius: 28,
  boxShadow: `0 0 ${46 * lit}px ${alpha(accent, 0.28 * lit)}, inset 0 1px 0 rgba(255,255,255,0.07), 0 24px 60px rgba(0,0,0,0.35)`,
});

/** Circle tick: outline when p=0, fills and draws the check as p -> 1. */
export const Tick: React.FC<{p: number; color: string; size?: number}> = ({p, color, size = 56}) => {
  const fill = Math.min(1, p * 1.8);
  const draw = interpolate(p, [0.25, 1], [0, 1], clamp);
  return (
    <svg width={size} height={size} viewBox="0 0 56 56" style={{transform: `scale(${0.86 + 0.14 * fill})`}}>
      <circle cx={28} cy={28} r={25} fill={color} fillOpacity={fill} stroke={fill > 0 ? color : 'rgba(255,255,255,0.2)'} strokeWidth={2.5} />
      <path d="M16.5 29 L24.5 37 L40 20.5" fill="none" stroke={INK.dark} strokeWidth={5.2} strokeLinecap="round"
        strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
    </svg>
  );
};

/** A folder; `open` 0..1 lifts the front flap and the sheet inside. */
export const Folder: React.FC<{w: number; color: string; open?: number}> = ({w, color, open = 0}) => (
  <svg width={w} height={w * 0.8} viewBox="0 0 100 80" style={{overflow: 'visible'}}>
    <path d="M4 12a6 6 0 0 1 6-6h24l8 8h48a6 6 0 0 1 6 6v52a6 6 0 0 1-6 6H10a6 6 0 0 1-6-6z" fill={shade(color, -0.38)} />
    <rect x={13} y={18 - open * 9} width={74} height={44} rx={3} fill="#F5F2EC" opacity={0.94} />
    <rect x={20} y={25 - open * 9} width={38} height={3.5} rx={1.75} fill="#0A0A0F" opacity={0.18} />
    <rect x={20} y={32 - open * 9} width={52} height={3.5} rx={1.75} fill="#0A0A0F" opacity={0.12} />
    <g transform={`translate(0 78) scale(1 ${1 - open * 0.16}) translate(0 -78)`}>
      <path d="M2 30a6 6 0 0 1 6-6h84a6 6 0 0 1 6 6v42a6 6 0 0 1-6 6H8a6 6 0 0 1-6-6z" fill={color} />
      <path d="M8 26h84" stroke="#ffffff" strokeOpacity={0.35} strokeWidth={1.6} strokeLinecap="round" />
    </g>
  </svg>
);

/** Giant outlined step number low in the frame (Reels UI zone, decoration only), drifting up slowly. */
const StepNumeral: React.FC<{n: number; accent: string}> = ({n, accent}) => {
  const {t} = useSeconds();
  const p = ramp(t, 0.1, 0.5);
  return (
    <div style={{
      position: 'absolute', right: 60, top: 1500 - t * 6, fontFamily: HEAD, fontWeight: 800, fontSize: 380,
      lineHeight: 1, letterSpacing: -16, color: 'transparent', WebkitTextStroke: `2.5px ${alpha(accent, 0.22)}`,
      opacity: p, transform: `translateY(${(1 - p) * 40}px)`,
    }}>{String(n).padStart(2, '0')}</div>
  );
};

// ---------------------------------------------------------------- frame
/** Background + slow push + the step/title column. Children fill the content area below the title. */
export const InsertFrame: React.FC<{
  base: InsertBase; children: React.ReactNode; contentJustify?: React.CSSProperties['justifyContent'];
}> = ({base, children, contentJustify = 'center'}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const accent = accentOf(base.accent);
  const scene = (base.bg ?? 'scene') === 'scene';
  const enter = interpolate(frame, [0, 9], [1.04, 1], {...clamp, easing: easeOut});
  const push = interpolate(frame, [0, durationInFrames], [0, 0.022]);
  const out = scene ? 1 : interpolate(frame, [durationInFrames - 7, durationInFrames - 1], [1, 0], clamp);
  return (
    <AbsoluteFill>
      {scene && <SceneBg accent={accent} partner={partnerOf(accent)} />}
      {scene && base.step && <StepNumeral n={base.step.n} accent={accent} />}
      <AbsoluteFill style={{transform: `scale(${enter + push})`, opacity: out}}>
        <div style={{
          position: 'absolute', left: 84, right: 84, top: 292, bottom: 1920 - 1180,
          display: 'flex', flexDirection: 'column', gap: 30,
        }}>
          {base.step && <StepPill step={base.step} accent={accent} />}
          {base.title && <Title title={base.title} emph={base.emph} accent={accent} shadow={!scene} />}
          <div style={{flex: 1, minHeight: 0, position: 'relative', display: 'flex', flexDirection: 'column', justifyContent: contentJustify}}>
            {children}
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
