import React from 'react';
import {AbsoluteFill, Easing, interpolate, random, useVideoConfig} from 'remotion';
import {
  HEAD, INK, InsertBase, MONO, SceneBg, StepPill, Title, accentOf, alpha, bump, clamp, glass, hiOf, partnerOf, ramp,
  useSeconds,
} from './kit';

export type StatProps = InsertBase & {
  label: string;
  from: number;
  to: number;
  prefix?: string;
  suffix?: string;
  at?: number;                                  // when the count starts (s)
  graph?: boolean;                              // line graph drawing on under the number
  format?: 'indian' | 'plain' | 'compact';     // 5,97,000 | 597,000 | 597K
  y?: number;                                   // card centre as a fraction of the height (default 0.36)
};

const fmt = (v: number, to: number, format: StatProps['format']) => {
  const decimals = Math.min(2, (String(to).split('.')[1] ?? '').length);
  if (format === 'compact') {
    return new Intl.NumberFormat('en', {notation: 'compact', maximumFractionDigits: v >= 1000 ? 1 : decimals}).format(v);
  }
  return v.toLocaleString(format === 'plain' ? 'en-US' : 'en-IN', {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
};

const GW = 664, GH = 190, PTS = 26;

/** Glass stat card: a rolling counter and (optionally) a line graph whose tip tracks the count. */
export const InsertStat: React.FC<StatProps> = (props) => {
  const {t} = useSeconds();
  const {durationInFrames, fps} = useVideoConfig();
  const accent = accentOf(props.accent);
  const scene = (props.bg ?? 'none') === 'scene';
  const at = props.at ?? 0.25;
  const countD = Math.max(0.8, Math.min(2.2, props.duration - at - 0.6));
  const prog = interpolate(t, [at, at + countD], [0, 1], {...clamp, easing: Easing.bezier(0.16, 1, 0.3, 1)});
  const value = props.from + (props.to - props.from) * prog;
  const landed = bump(t, at + countD - 0.05, 0.3);
  const enter = ramp(t, Math.max(0, at - 0.2), 0.3);
  const out = interpolate(t * fps, [durationInFrames - 7, durationInFrames - 1], [1, 0], clamp);
  const cy = (props.y ?? 0.36) * 1920;

  // Upward-trending walk: base curve rises faster at the end, light deterministic noise.
  const pts = new Array(PTS).fill(0).map((_, i) => {
    const u = i / (PTS - 1);
    const noise = (random(`${props.label}${i}`) - 0.5) * 0.12 * (1 - u * 0.6);
    return {x: u * GW, y: GH - Math.max(0.04, Math.min(1, Math.pow(u, 1.7) * 0.92 + 0.05 + noise)) * GH};
  });
  const shown = Math.max(1, prog * (PTS - 1));
  const k = Math.floor(shown), f = shown - k;
  const tip = k >= PTS - 1 ? pts[PTS - 1] : {x: pts[k].x + (pts[k + 1].x - pts[k].x) * f, y: pts[k].y + (pts[k + 1].y - pts[k].y) * f};
  const drawn = [...pts.slice(0, k + 1), tip];
  const line = drawn.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const area = `${line} L${tip.x.toFixed(1)} ${GH} L0 ${GH} Z`;

  return (
    <AbsoluteFill style={{opacity: out}}>
      {scene && <SceneBg accent={accent} partner={partnerOf(accent)} />}
      {(props.step || props.title) && (
        <div style={{position: 'absolute', left: 84, right: 84, top: 292, display: 'flex', flexDirection: 'column', gap: 26}}>
          {props.step && <StepPill step={props.step} accent={accent} />}
          {props.title && <Title title={props.title} emph={props.emph} accent={accent} shadow={!scene} />}
        </div>
      )}
      <div style={{
        position: 'absolute', left: 540 - 380, width: 760, top: cy, ...glass(accent, landed * 0.6, true), borderRadius: 34,
        padding: '34px 48px 40px', opacity: enter,
        transform: `translateY(-50%) translateY(${(1 - enter) * 36}px) scale(${0.96 + 0.04 * enter})`,
      }}>
        <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
          <span style={{
            width: 12, height: 12, borderRadius: 6, background: accent,
            opacity: 0.55 + 0.45 * Math.abs(Math.sin(t * 3.2)), boxShadow: `0 0 12px ${alpha(accent, 0.8)}`,
          }} />
          <span style={{fontFamily: MONO, fontWeight: 500, fontSize: 24, letterSpacing: 2.6, textTransform: 'uppercase', color: INK.dim}}>
            {props.label}
          </span>
        </div>
        <div style={{
          marginTop: 10, display: 'flex', alignItems: 'baseline', gap: 10, fontFamily: HEAD, fontWeight: 800,
          color: landed > 0.5 ? hiOf(accent) : INK.fg, transform: `scale(${1 + 0.04 * landed})`, transformOrigin: 'left center',
        }}>
          {props.prefix && <span style={{fontSize: 92, color: hiOf(accent)}}>{props.prefix}</span>}
          <span style={{fontSize: 150, letterSpacing: -5, lineHeight: 1, fontVariantNumeric: 'tabular-nums'}}>
            {fmt(value, props.to, props.format ?? 'indian')}
          </span>
          {props.suffix && <span style={{fontSize: 64, color: hiOf(accent), letterSpacing: -1}}>{props.suffix}</span>}
        </div>
        {props.graph !== false && (
          <svg width={GW} height={GH + 10} style={{marginTop: 22, overflow: 'visible'}}>
            <defs>
              <linearGradient id="stat-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={accent} stopOpacity={0.38} />
                <stop offset="100%" stopColor={accent} stopOpacity={0} />
              </linearGradient>
            </defs>
            {[0.25, 0.5, 0.75, 1].map((g) => (
              <line key={g} x1={0} x2={GW} y1={GH * g} y2={GH * g} stroke="rgba(255,255,255,0.07)" strokeWidth={1.5} />
            ))}
            {prog > 0 && <path d={area} fill="url(#stat-fill)" />}
            {prog > 0 && <path d={line} fill="none" stroke={hiOf(accent)} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />}
            {prog > 0 && (
              <>
                <circle cx={tip.x} cy={tip.y} r={18 + 6 * Math.sin(t * 5)} fill={alpha(accent, 0.22)} />
                <circle cx={tip.x} cy={tip.y} r={9} fill={hiOf(accent)} />
              </>
            )}
          </svg>
        )}
      </div>
    </AbsoluteFill>
  );
};

export const statDefaults: StatProps = {
  duration: 3.5,
  bg: 'none',
  accent: 'marigold',
  label: 'Reel views · 30 days',
  from: 1200,
  to: 597000,
  format: 'indian',
  at: 0.3,
  graph: true,
};
