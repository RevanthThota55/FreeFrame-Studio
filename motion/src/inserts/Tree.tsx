import React from 'react';
import {interpolate} from 'remotion';
import {Folder, HEAD, INK, InsertBase, InsertFrame, MONO, accentOf, alpha, bump, clamp, partnerOf, pop, ramp, useSeconds} from './kit';

export type TreeChild = {label: string; at: number};
export type TreeProps = InsertBase & {root: string; children: TreeChild[]};

// Inner stage (1080 wide incl. the frame's 84 px margins -> 912 here), centred in the content area.
const W = 912, H = 560;
const ROOT_W = 200, ROOT_Y = 20, TRUNK_Y0 = 300, BAR_Y = 360, KID_Y = 400, KID_W = 128;

/** A root folder grows a tree: trunk draws down, branches reach out, child folders pop in at their `at`. */
export const InsertTree: React.FC<TreeProps> = (props) => {
  const {frame, fps, t} = useSeconds();
  const accent = accentOf(props.accent);
  const partner = partnerOf(accent);
  const kids = (props.children ?? []).slice(0, 5);
  const n = Math.max(1, kids.length);
  const first = kids.length ? Math.min(...kids.map((k) => k.at)) : 1;
  const span = Math.min(W - 40, n * 236);
  const xs = kids.map((_, i) => W / 2 - span / 2 + (span * (i + 0.5)) / n);

  const rootP = pop(frame, fps, 0.12);
  const trunk = ramp(t, Math.max(0.4, first - 0.5), 0.22);
  const open = Math.max(0, ...kids.map((k) => bump(t, k.at - 0.3, 0.55)));
  const floatY = Math.sin(t * 1.6) * 4;

  return (
    <InsertFrame base={props}>
      <div style={{position: 'relative', width: W, height: H, alignSelf: 'center', transform: `translateY(${floatY}px)`}}>
        <svg width={W} height={H} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
          <line x1={W / 2} y1={TRUNK_Y0} x2={W / 2} y2={TRUNK_Y0 + (BAR_Y - TRUNK_Y0) * trunk}
            stroke={alpha(accent, 0.9)} strokeWidth={5} strokeLinecap="round" />
          {kids.map((k, i) => {
            const reach = ramp(t, k.at - 0.3, 0.2);
            const drop = ramp(t, k.at - 0.12, 0.14);
            const x = W / 2 + (xs[i] - W / 2) * reach;
            return (
              <g key={i}>
                {reach > 0 && <line x1={W / 2} y1={BAR_Y} x2={x} y2={BAR_Y} stroke={alpha(accent, 0.9)} strokeWidth={5} strokeLinecap="round" />}
                {drop > 0 && <line x1={xs[i]} y1={BAR_Y} x2={xs[i]} y2={BAR_Y + (KID_Y - BAR_Y + 8) * drop}
                  stroke={alpha(accent, 0.9)} strokeWidth={5} strokeLinecap="round" />}
                {drop >= 1 && <circle cx={xs[i]} cy={BAR_Y} r={8} fill={accent} />}
              </g>
            );
          })}
          {trunk > 0 && <circle cx={W / 2} cy={TRUNK_Y0} r={8} fill={accent} />}
        </svg>

        {/* root */}
        <div style={{
          position: 'absolute', left: W / 2 - ROOT_W / 2, top: ROOT_Y, width: ROOT_W, display: 'flex', flexDirection: 'column',
          alignItems: 'center', gap: 16, opacity: Math.min(1, rootP * 1.5),
          transform: `scale(${interpolate(rootP, [0, 1], [0.6, 1])})`,
        }}>
          <div style={{filter: `drop-shadow(0 18px 40px ${alpha(accent, 0.35)})`}}>
            <Folder w={ROOT_W} color={accent} open={open} />
          </div>
          <div style={{
            fontFamily: HEAD, fontWeight: 800, fontSize: 44, color: INK.fg, letterSpacing: -1, whiteSpace: 'nowrap',
            opacity: ramp(t, 0.3, 0.25),
          }}>{props.root}</div>
        </div>

        {/* children */}
        {kids.map((k, i) => {
          const p = pop(frame, fps, k.at);
          const ring = interpolate(t, [k.at, k.at + 0.6], [0, 1], clamp);
          return (
            <div key={i} style={{
              position: 'absolute', left: xs[i] - 110, top: KID_Y, width: 220, display: 'flex', flexDirection: 'column',
              alignItems: 'center', gap: 12, opacity: Math.min(1, p * 1.6),
              transform: `translateY(${(1 - p) * 26}px) scale(${interpolate(p, [0, 1], [0.55, 1])})`,
            }}>
              <div style={{position: 'relative'}}>
                {ring > 0 && ring < 1 && (
                  <div style={{
                    position: 'absolute', left: KID_W / 2 - 70, top: KID_W * 0.4 - 70, width: 140, height: 140, borderRadius: '50%',
                    border: `3px solid ${partner}`, opacity: 1 - ring, transform: `scale(${0.6 + ring * 0.9})`,
                  }} />
                )}
                <Folder w={KID_W} color={partner} open={bump(t, k.at + 0.05, 0.4) * 0.5} />
              </div>
              <div style={{
                fontFamily: MONO, fontWeight: 500, fontSize: 27, color: INK.fg, letterSpacing: 0.5, textAlign: 'center',
                lineHeight: 1.2, maxWidth: Math.max(150, span / n - 12), opacity: ramp(t, k.at + 0.06, 0.25),
              }}>{k.label}</div>
            </div>
          );
        })}
      </div>
    </InsertFrame>
  );
};

export const treeDefaults: TreeProps = {
  duration: 4,
  step: {n: 1, of: 4, label: 'Setup'},
  title: 'One folder runs the whole studio',
  emph: 'One folder',
  accent: 'marigold',
  root: 'FreeFrame',
  children: [
    {label: 'input/', at: 1.0},
    {label: 'reference/', at: 1.6},
    {label: 'output/', at: 2.2},
  ],
};
