import React from 'react';
import {INK, InsertBase, InsertFrame, MONO, PALETTE, accentOf, alpha, glass, hiOf, partnerOf, pop, ramp, useSeconds} from './kit';

export type TerminalLine = {text: string; at: number; kind?: 'prompt' | 'output' | 'success'};
export type TerminalProps = InsertBase & {window?: string; lines: TerminalLine[]};

const CPS = 28; // typing speed, characters per second

/** Window chrome; prompt lines type out with a caret, output fades in, success lines get a check pill. */
export const InsertTerminal: React.FC<TerminalProps> = (props) => {
  const {frame, fps, t} = useSeconds();
  const accent = accentOf(props.accent);
  const ok = partnerOf(accent);
  const enter = ramp(t, 0.12, 0.3);
  const shown = props.lines.filter((l) => t >= l.at);
  const last = shown[shown.length - 1];

  return (
    <InsertFrame base={props} contentJustify="flex-start">
      <div style={{
        ...glass(accent, 0, true), borderRadius: 26, overflow: 'hidden', marginTop: 8,
        opacity: enter, transform: `translateY(${(1 - enter) * 40}px)`,
      }}>
        <div style={{
          height: 66, display: 'flex', alignItems: 'center', gap: 12, padding: '0 26px',
          background: 'rgba(255,255,255,0.04)', borderBottom: `1.5px solid ${INK.line}`,
        }}>
          {[PALETTE.rose, PALETTE.gold, PALETTE.peacock].map((c) => (
            <span key={c} style={{width: 18, height: 18, borderRadius: 9, background: c, opacity: 0.9}} />
          ))}
          <span style={{flex: 1, textAlign: 'center', marginRight: 78, fontFamily: MONO, fontWeight: 500, fontSize: 22, color: INK.mute}}>
            {props.window ?? 'terminal'}
          </span>
        </div>
        <div style={{
          maxHeight: 640, padding: '30px 34px 36px', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end',
          gap: 20, overflow: 'hidden',
        }}>
          {shown.map((l, i) => {
            const kind = l.kind ?? 'prompt';
            const isLast = l === last;
            if (kind === 'prompt') {
              const n = Math.min(l.text.length, Math.floor((t - l.at) * CPS));
              const typing = n < l.text.length;
              const caretOn = isLast && (typing || Math.floor((t - l.at - l.text.length / CPS) * 2) % 2 === 0);
              return (
                <div key={i} style={{display: 'flex', gap: 16, fontFamily: MONO, fontSize: 32, lineHeight: 1.38, color: INK.fg}}>
                  <span style={{color: accent, fontWeight: 700}}>&gt;</span>
                  <span style={{whiteSpace: 'pre-wrap', wordBreak: 'break-word', flex: 1}}>
                    {l.text.slice(0, n)}
                    <span style={{
                      display: 'inline-block', width: 16, height: 36, marginLeft: 3, verticalAlign: -6,
                      background: hiOf(accent), opacity: caretOn ? 1 : 0,
                    }} />
                  </span>
                </div>
              );
            }
            if (kind === 'success') {
              const p = pop(frame, fps, l.at, 300);
              return (
                <div key={i} style={{
                  alignSelf: 'flex-start', display: 'flex', alignItems: 'center', gap: 14, padding: '12px 22px 12px 14px',
                  borderRadius: 999, background: alpha(ok, 0.14), border: `1.5px solid ${alpha(ok, 0.55)}`,
                  opacity: Math.min(1, p * 1.5), transform: `scale(${0.8 + 0.2 * p})`, transformOrigin: 'left center',
                }}>
                  <svg width={34} height={34} viewBox="0 0 34 34">
                    <circle cx={17} cy={17} r={16} fill={ok} />
                    <path d="M10 17.5 L15 22.5 L24.5 12" fill="none" stroke={INK.dark} strokeWidth={3.6} strokeLinecap="round"
                      strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - ramp(t, l.at + 0.08, 0.25)} />
                  </svg>
                  <span style={{fontFamily: MONO, fontWeight: 500, fontSize: 28, color: hiOf(ok)}}>{l.text}</span>
                </div>
              );
            }
            const p = ramp(t, l.at, 0.24);
            return (
              <div key={i} style={{
                fontFamily: MONO, fontSize: 27, lineHeight: 1.4, color: INK.dim, whiteSpace: 'pre-wrap', wordBreak: 'break-word',
                opacity: p, transform: `translateY(${(1 - p) * 12}px)`, paddingLeft: 38,
              }}>{l.text}</div>
            );
          })}
        </div>
      </div>
    </InsertFrame>
  );
};

export const terminalDefaults: TerminalProps = {
  duration: 5,
  step: {n: 3, of: 4, label: 'Edit'},
  title: 'Then you just ask',
  emph: 'ask',
  accent: 'marigold',
  window: 'claude · freeframe',
  lines: [
    {text: 'Turn my talk into a 30 s reel. Open on the strongest line.', at: 0.45, kind: 'prompt'},
    {text: 'reading work/talk/transcript.md  (412 words)', at: 2.75, kind: 'output'},
    {text: 'plan saved: edit_reel.json  (9 cuts, 3 callouts)', at: 3.15, kind: 'output'},
    {text: 'output/talk_reel.mp4', at: 3.75, kind: 'success'},
  ],
};
