import React from 'react';
import {interpolate, random} from 'remotion';
import {BODY, INK, InsertBase, InsertFrame, MONO, PALETTE, accentOf, alpha, clamp, glass, hiOf, partnerOf, pop, ramp, useSeconds} from './kit';

export type TrackKind = 'video' | 'captions' | 'zoom' | 'music' | 'graphics';
export type TimelineTrack = {name: string; kind: TrackKind; at: number};
export type TimelineProps = InsertBase & {tracks: TimelineTrack[]};

const CARD_W = 912, NAME_W = 196, PAD = 26;
const LANE_W = CARD_W - NAME_W - PAD * 2;

/** One lane's clips, deterministic per track index. Elements pop in left to right from `at`. */
const Lane: React.FC<{kind: TrackKind; at: number; seed: string; h: number; accent: string; partner: string}> = ({
  kind, at, seed, h, accent, partner,
}) => {
  const {frame, fps, t} = useSeconds();
  const ih = h - 22; // inner clip height
  const y0 = 11;
  const items: React.ReactNode[] = [];
  if (kind === 'video' || kind === 'graphics') {
    const cols = kind === 'video' ? [partner, shadeHex(partner)] : [PALETTE.rose, accent, PALETTE.indigo, hiOf(partner)];
    let x = 0, i = 0;
    while (x < LANE_W - 30) {
      const w = kind === 'video' ? 90 + random(`${seed}w${i}`) * 120 : 70 + random(`${seed}w${i}`) * 90;
      const gap = kind === 'video' ? 6 : 24 + random(`${seed}g${i}`) * 50;
      const ww = Math.min(w, LANE_W - x);
      const p = pop(frame, fps, at + i * 0.05, 320);
      items.push(
        <g key={i} transform={`translate(${x} ${y0}) scale(${p} 1)`} opacity={Math.min(1, p * 1.4)}>
          <rect width={ww} height={ih} rx={9} fill={cols[i % cols.length]} opacity={kind === 'video' ? 0.85 : 0.9} />
          {kind === 'video' && new Array(Math.floor(ww / 26)).fill(0).map((_, k) => (
            <rect key={k} x={8 + k * 26} y={6} width={14} height={ih - 12} rx={3} fill="#000" opacity={0.16} />
          ))}
        </g>,
      );
      x += ww + gap;
      i++;
    }
  } else if (kind === 'captions') {
    let x = 0, i = 0;
    while (x < LANE_W - 40) {
      const w = 38 + random(`${seed}c${i}`) * 52;
      const ww = Math.min(w, LANE_W - x);
      const p = pop(frame, fps, at + i * 0.03, 340);
      items.push(
        <g key={i} transform={`translate(${x + ww / 2} ${y0 + ih / 2}) scale(${0.6 + 0.4 * p}) translate(${-ww / 2} ${-ih * 0.32})`}
          opacity={Math.min(1, p * 1.5)}>
          <rect width={ww} height={ih * 0.64} rx={7} fill={INK.fg} opacity={0.88} />
          <rect x={7} y={ih * 0.26} width={ww * 0.62} height={5} rx={2.5} fill={INK.dark} opacity={0.35} />
        </g>,
      );
      x += ww + 7;
      i++;
    }
  } else if (kind === 'zoom') {
    const n = 6;
    const pts = new Array(n).fill(0).map((_, i) => ({x: 30 + (i + random(`${seed}z${i}`) * 0.5) * ((LANE_W - 70) / n), up: i % 2 === 0}));
    const line = ramp(t, at, 0.5);
    items.push(
      <line key="l" x1={0} y1={y0 + ih / 2} x2={LANE_W * line} y2={y0 + ih / 2} stroke={alpha(accent, 0.45)} strokeWidth={3} strokeDasharray="8 8" />,
    );
    pts.forEach((pt, i) => {
      const p = pop(frame, fps, at + i * 0.07, 320);
      const s = ih * 0.36;
      items.push(
        <g key={i} transform={`translate(${pt.x} ${y0 + ih / 2}) scale(${p}) rotate(45)`}>
          <rect x={-s / 2} y={-s / 2} width={s} height={s} rx={4} fill={pt.up ? accent : hiOf(accent)} />
        </g>,
      );
    });
  } else {
    // music: waveform bars, revealed left to right, gently alive
    const reveal = ramp(t, at, 0.6);
    const bars = Math.floor(LANE_W / 11);
    for (let i = 0; i < bars * reveal; i++) {
      const base = 0.25 + 0.75 * Math.abs(Math.sin(i * 0.53) * Math.cos(i * 0.17 + 1.3));
      const live = 0.85 + 0.15 * Math.sin(frame / 3 + i * 0.7);
      const bh = Math.max(4, ih * base * live);
      items.push(<rect key={i} x={i * 11} y={y0 + ih / 2 - bh / 2} width={6} height={bh} rx={3} fill={accent} opacity={0.85} />);
    }
  }
  return <>{items}</>;
};

const shadeHex = (hex: string) => (hex.toUpperCase() === PALETTE.peacock.toUpperCase() ? '#1A8F86' : '#C25E10');

const tc = (s: number) => {
  const f = Math.floor((s % 1) * 30);
  const sec = Math.floor(s);
  return `00:00:${String(sec).padStart(2, '0')}:${String(f).padStart(2, '0')}`;
};

/** NLE timeline: tracks fill in at their `at` while a playhead sweeps across the insert's duration. */
export const InsertTimeline: React.FC<TimelineProps> = (props) => {
  const {t} = useSeconds();
  const accent = accentOf(props.accent);
  const partner = partnerOf(accent);
  const tracks = props.tracks.slice(0, 6);
  const h = tracks.length <= 4 ? 96 : tracks.length === 5 ? 86 : 74;
  const lanesH = tracks.length * h;
  const enter = ramp(t, 0.1, 0.3);
  const head = interpolate(t, [0.2, Math.max(0.5, props.duration - 0.1)], [0, 1], clamp);

  return (
    <InsertFrame base={props}>
      <div style={{...glass(accent, 0, true), width: CARD_W, borderRadius: 26, opacity: enter, transform: `translateY(${(1 - enter) * 40}px)`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18, height: 70, padding: `0 ${PAD}px`, borderBottom: `1.5px solid ${INK.line}`}}>
          <svg width={26} height={26} viewBox="0 0 26 26"><path d="M7 4 L22 13 L7 22 Z" fill={accent} /></svg>
          <span style={{fontFamily: MONO, fontWeight: 700, fontSize: 25, color: INK.fg, letterSpacing: 1}}>{tc(t)}</span>
          <span style={{marginLeft: 'auto', fontFamily: MONO, fontSize: 19, color: INK.mute, letterSpacing: 1.5}}>1080×1920 · 30 FPS</span>
        </div>
        <div style={{position: 'relative', display: 'flex', padding: `14px ${PAD}px 20px`}}>
          <div style={{width: NAME_W, flexShrink: 0}}>
            {tracks.map((tr, i) => {
              const on = ramp(t, tr.at, 0.2);
              return (
                <div key={i} style={{height: h, display: 'flex', alignItems: 'center', gap: 12}}>
                  <span style={{
                    width: 12, height: 12, borderRadius: 6, flexShrink: 0,
                    background: on > 0 ? accent : 'transparent', border: `2px solid ${on > 0 ? accent : INK.mute}`,
                    boxShadow: on > 0 ? `0 0 ${12 * on}px ${alpha(accent, 0.7)}` : undefined,
                  }} />
                  <span style={{
                    fontFamily: BODY, fontWeight: 600, fontSize: 24, letterSpacing: 1.6, textTransform: 'uppercase',
                    color: on > 0.5 ? INK.fg : INK.mute, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                  }}>{tr.name}</span>
                </div>
              );
            })}
          </div>
          <svg width={LANE_W} height={lanesH} style={{overflow: 'visible'}}>
            {tracks.map((tr, i) => (
              <g key={i} transform={`translate(0 ${i * h})`}>
                <rect y={6} width={LANE_W} height={h - 12} rx={12} fill="rgba(255,255,255,0.035)" />
                <Lane kind={tr.kind} at={tr.at} seed={`${tr.kind}${i}`} h={h} accent={accent} partner={partner} />
              </g>
            ))}
            <g transform={`translate(${head * LANE_W} 0)`}>
              <rect x={-2} y={-8} width={4} height={lanesH + 12} fill={hiOf(accent)} />
              <rect x={-14} y={-26} width={28} height={22} rx={6} fill={hiOf(accent)} />
              <rect x={-24} y={-8} width={48} height={lanesH + 12} fill={alpha(accent, 0.07)} />
            </g>
          </svg>
        </div>
      </div>
    </InsertFrame>
  );
};

export const timelineDefaults: TimelineProps = {
  duration: 4.5,
  step: {n: 4, of: 4, label: 'Render'},
  title: 'Claude builds every layer',
  emph: 'every layer',
  accent: 'marigold',
  tracks: [
    {name: 'Video', kind: 'video', at: 0.4},
    {name: 'Captions', kind: 'captions', at: 1.0},
    {name: 'Zoom', kind: 'zoom', at: 1.6},
    {name: 'Music', kind: 'music', at: 2.2},
    {name: 'Graphics', kind: 'graphics', at: 2.8},
  ],
};
