import React from 'react';
import {BODY, HEAD, INK, InsertBase, InsertFrame, MONO, Tick, accentOf, alpha, bump, glass, hiOf, ramp, useSeconds} from './kit';

export type ChecklistItem = {label: string; sub?: string; at: number};
export type ChecklistProps = InsertBase & {items: ChecklistItem[]};

/** Rows of glass cards, dimmed until their `at`, then lit: accent border glow, tick draws, small bump. */
export const InsertChecklist: React.FC<ChecklistProps> = (props) => {
  const {t} = useSeconds();
  const accent = accentOf(props.accent);
  const items = props.items.slice(0, 6);
  const n = items.length;
  const h = n <= 3 ? 136 : n === 4 ? 124 : n === 5 ? 104 : 84;
  return (
    <InsertFrame base={props}>
      <div style={{display: 'flex', flexDirection: 'column', gap: n > 4 ? 14 : 18}}>
        {items.map((it, i) => {
          const enter = ramp(t, 0.18 + i * 0.06, 0.3);
          const lit = ramp(t, it.at, 0.22);
          const scale = 1 + 0.035 * bump(t, it.at, 0.34);
          const sweep = ramp(t, it.at, 0.7);
          return (
            <div key={i} style={{
              ...glass(accent, lit), height: h, borderRadius: h * 0.24, position: 'relative', overflow: 'hidden',
              display: 'flex', alignItems: 'center', gap: h * 0.2, padding: `0 ${h * 0.22}px 0 ${h * 0.16}px`,
              opacity: enter * (0.4 + 0.6 * lit), transform: `translateY(${(1 - enter) * 30}px) scale(${scale})`,
            }}>
              <div style={{
                width: h * 0.62, height: h * 0.62, borderRadius: h * 0.17, flexShrink: 0, display: 'grid', placeItems: 'center',
                background: lit > 0 ? alpha(accent, 0.16 * lit) : 'rgba(255,255,255,0.05)',
                border: `1.5px solid ${lit > 0 ? alpha(accent, 0.5 * lit) : INK.line}`,
                fontFamily: MONO, fontWeight: 700, fontSize: h * 0.22, color: lit > 0.5 ? hiOf(accent) : INK.mute,
              }}>{String(i + 1).padStart(2, '0')}</div>
              <div style={{flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: h * 0.04}}>
                <div style={{
                  fontFamily: HEAD, fontWeight: 800, fontSize: h * 0.38, letterSpacing: -0.8, lineHeight: 1.05,
                  color: lit > 0.5 ? INK.fg : INK.dim, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                }}>{it.label}</div>
                {it.sub && (
                  <div style={{
                    fontFamily: BODY, fontWeight: 500, fontSize: h * 0.225, color: INK.dim, lineHeight: 1.15,
                    whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                  }}>{it.sub}</div>
                )}
              </div>
              <Tick p={ramp(t, it.at + 0.04, 0.3)} color={accent} size={h * 0.46} />
              {sweep > 0 && sweep < 1 && (
                <div style={{
                  position: 'absolute', top: 0, bottom: 0, width: '40%', left: `${-40 + sweep * 150}%`, pointerEvents: 'none',
                  background: `linear-gradient(100deg, transparent, ${alpha('#FFFFFF', 0.09)}, transparent)`,
                }} />
              )}
            </div>
          );
        })}
      </div>
    </InsertFrame>
  );
};

export const checklistDefaults: ChecklistProps = {
  duration: 5,
  step: {n: 2, of: 4, label: 'Tools'},
  title: 'Five tools, every one free',
  emph: 'free',
  accent: 'marigold',
  items: [
    {label: 'FFmpeg', sub: 'cuts, joins and encodes', at: 0.7},
    {label: 'Whisper', sub: 'every word, with timestamps', at: 1.35},
    {label: 'YuNet', sub: 'keeps your face in frame', at: 2.0},
    {label: 'libass', sub: 'animated captions', at: 2.65},
    {label: 'Remotion', sub: 'motion graphics in code', at: 3.3},
  ],
};
