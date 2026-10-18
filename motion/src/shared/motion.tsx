import React from 'react';
import {AbsoluteFill, interpolate, random, spring, useCurrentFrame, useVideoConfig, Easing} from 'remotion';
import {FONT} from './fonts';

export const sec = (s: number, fps = 30) => Math.round(s * fps);

export type Theme = {bg: string; bg2: string; accent: string; accent2: string; text: string; muted: string; card: string};

/** Spring that starts at `at` seconds (absolute timeline when used at top level). */
export const usePop = (atFrame: number, cfg: {damping?: number; stiffness?: number; mass?: number} = {}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - atFrame, fps, config: {damping: 13, stiffness: 170, mass: 0.9, ...cfg}});
};

export const clamp = {extrapolateLeft: 'clamp' as const, extrapolateRight: 'clamp' as const};
export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);
export const easeInOut = Easing.bezier(0.65, 0, 0.35, 1);

/** Animated gradient background with drifting glow blobs and rising particles. */
export const Background: React.FC<{theme: Theme}> = ({theme}) => {
  const frame = useCurrentFrame();
  const dots = new Array(46).fill(0).map((_, i) => {
    const x = random(`x${i}`) * 1080;
    const speed = 0.4 + random(`s${i}`) * 1.2;
    const y = (random(`y${i}`) * 2100 - frame * speed) % 2100;
    const r = 2 + random(`r${i}`) * 4;
    const o = 0.08 + random(`o${i}`) * 0.25;
    return {x, y: y < -100 ? y + 2100 : y, r, o};
  });
  const b1x = 200 + Math.sin(frame / 70) * 160;
  const b1y = 420 + Math.cos(frame / 90) * 140;
  const b2x = 880 + Math.cos(frame / 80) * 140;
  const b2y = 1450 + Math.sin(frame / 60) * 160;
  return (
    <AbsoluteFill style={{background: `linear-gradient(170deg, ${theme.bg} 0%, ${theme.bg2} 100%)`}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${b1x}px ${b1y}px, ${theme.accent}33 0px, transparent 520px),
                       radial-gradient(circle at ${b2x}px ${b2y}px, ${theme.accent2}2b 0px, transparent 560px)`,
        }}
      />
      <svg width={1080} height={1920} style={{position: 'absolute'}}>
        {dots.map((d, i) => (
          <circle key={i} cx={d.x} cy={d.y} r={d.r} fill={i % 3 ? '#ffffff' : theme.accent} opacity={d.o} />
        ))}
      </svg>
      {/* soft vignette */}
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.45) 100%)'}} />
    </AbsoluteFill>
  );
};

/** Diagonal brand-colour bars that sweep across the frame to hide a scene cut at `at` (frame). */
export const Wipe: React.FC<{at: number; theme: Theme}> = ({at, theme}) => {
  const frame = useCurrentFrame();
  const t = interpolate(frame, [at - 9, at + 9], [0, 1], {...clamp, easing: easeInOut});
  if (t <= 0 || t >= 1) return null;
  const x = interpolate(t, [0, 1], [-1900, 1900]);
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div style={{position: 'absolute', top: -300, left: 0, width: 1250, height: 2500, background: theme.accent,
        transform: `translateX(${x}px) skewX(-18deg)`}} />
      <div style={{position: 'absolute', top: -300, left: 0, width: 160, height: 2500, background: theme.accent2,
        transform: `translateX(${x - 260}px) skewX(-18deg)`}} />
      <div style={{position: 'absolute', top: -300, left: 0, width: 60, height: 2500, background: '#ffffff',
        transform: `translateX(${x + 1330}px) skewX(-18deg)`}} />
    </AbsoluteFill>
  );
};

/** Wraps a scene: quick zoom-in on enter, slow push while on screen. Use inside a <Sequence>. */
export const SceneShell: React.FC<{children: React.ReactNode; dur: number}> = ({children, dur}) => {
  const frame = useCurrentFrame();
  const enter = interpolate(frame, [0, 10], [1.08, 1], {...clamp, easing: easeOut});
  const push = interpolate(frame, [0, dur], [1, 1.035]);
  const opacity = interpolate(frame, [0, 4, dur - 3, dur], [0, 1, 1, 0], clamp);
  return <AbsoluteFill style={{transform: `scale(${enter * push})`, opacity}}>{children}</AbsoluteFill>;
};

export type CapWord = {w: string; s: number; e: number};

/** Word-highlight captions. Groups are shown one at a time; current word turns accent + pops. */
export const Captions: React.FC<{groups: CapWord[][]; theme: Theme; y?: number; size?: number}> = ({
  groups, theme, y = 1150, size = 62,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const gi = groups.findIndex((g, i) => t >= g[0].s - 0.05 && t < (groups[i + 1]?.[0].s ?? g[g.length - 1].e + 0.4) - 0.05 && t < g[g.length - 1].e + 0.45);
  if (gi < 0) return null;
  const g = groups[gi];
  const pop = spring({frame: frame - sec(g[0].s - 0.05), fps, config: {damping: 14, stiffness: 220}});
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: y, display: 'flex', justifyContent: 'center'}}>
      <div style={{
        transform: `translateY(-50%) scale(${interpolate(pop, [0, 1], [0.7, 1])})`, opacity: pop,
        background: 'rgba(8,11,24,0.78)', borderRadius: 30, padding: '18px 34px',
        border: `3px solid ${theme.accent}55`, boxShadow: '0 18px 50px rgba(0,0,0,0.45)',
        fontFamily: FONT, fontWeight: 900, fontSize: size, color: theme.text, display: 'flex', gap: Math.round(size * 0.34),
        lineHeight: 1.35, maxWidth: 960, flexWrap: 'wrap', justifyContent: 'center',
      }}>
        {g.map((w, i) => {
          const active = t >= w.s && t < w.e + 0.05;
          const k = spring({frame: frame - sec(w.s), fps, config: {damping: 12, stiffness: 300}});
          return (
            <span key={i} style={{
              color: active ? theme.accent : t > w.e ? theme.text : `${theme.text}b0`,
              transform: `scale(${active ? interpolate(k, [0, 1], [1, 1.08]) : 1})`, display: 'inline-block', padding: `0 ${Math.round(size * 0.07)}px`,
            }}>{w.w}</span>
          );
        })}
      </div>
    </div>
  );
};

/** Text that slams in (scale-down + slight shake) at frame `at`. */
export const Slam: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, children, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame: frame - at, fps, config: {damping: 11, stiffness: 260, mass: 0.8}});
  const shake = frame >= at && frame < at + 8 ? Math.sin((frame - at) * 2.6) * (8 - (frame - at)) * 1.6 : 0;
  return (
    <div style={{...style, opacity: frame < at ? 0 : 1,
      transform: `translateX(${shake}px) scale(${interpolate(p, [0, 1], [2.3, 1])})`, filter: `blur(${(1 - p) * 10}px)`}}>
      {children}
    </div>
  );
};

/** Expanding ring pulses, e.g. behind a pin or a tap point. */
export const Ripples: React.FC<{x: number; y: number; at: number; color: string; count?: number; every?: number; size?: number}> = ({
  x, y, at, color, count = 3, every = 14, size = 260,
}) => {
  const frame = useCurrentFrame();
  return (
    <svg width={1080} height={1920} style={{position: 'absolute', left: 0, top: 0, pointerEvents: 'none'}}>
      {new Array(count).fill(0).map((_, i) => {
        const f = frame - at - i * every;
        if (f < 0) return null;
        const t = (f % 42) / 42;
        return <circle key={i} cx={x} cy={y} r={20 + t * size} fill="none" stroke={color} strokeWidth={6 * (1 - t)} opacity={1 - t} />;
      })}
    </svg>
  );
};
