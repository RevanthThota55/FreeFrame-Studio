import React from 'react';
import {AbsoluteFill, Sequence, interpolate, random, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT} from '../shared/fonts';
import {Background, Ripples, SceneShell, Slam, Theme, Wipe, clamp, easeOut, sec} from '../shared/motion';

// Motion-graphics layer for work/test_en/edit_mg.json (take 2, source 8.55-15.20 s).
// Every time below is OUTPUT seconds = source word time - 8.55 (transcript.json words[23:]).
export const FREE_WF_FRAMES = sec(6.65);

const T: Theme = {
  bg: '#0B0F1E', bg2: '#16123A', accent: '#FFB627', accent2: '#14C8B4', text: '#FFFFFF', muted: '#9AA3C7', card: '#151B33',
};
const RED = '#FF4D5E';

const W = {
  most: 0.06, people: 0.42, edit: 0.68, videos: 0.96, the: 1.26, hard: 1.5, way: 1.64,
  today: 2.02, ill: 2.5, workflow: 3.24, that: 3.48, all: 3.98,
  on: 4.1, own: 4.32, computer: 4.46, completely: 4.92, free: 5.16,
};
const CUT1 = 1.95;
const CUT2 = 4.05;
const CUT3 = 4.85;

const big = (size: number, color = T.text): React.CSSProperties => ({
  fontFamily: FONT, fontWeight: 900, fontSize: size, color, lineHeight: 1, letterSpacing: -2, textAlign: 'center',
});

/** A word that rises in with a short blur when its spoken time arrives (`at` in seconds on the parent timeline). */
const Rise: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties}> = ({at, children, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame: frame - sec(at), fps, config: {damping: 16, stiffness: 240}});
  return (
    <div style={{...style, opacity: frame < sec(at) ? 0 : Math.min(1, p * 1.4),
      transform: `translateY(${(1 - p) * 70}px)`, filter: `blur(${(1 - p) * 8}px)`}}>
      {children}
    </div>
  );
};

/** Bottom decoration (Reels UI zone): an editor timeline whose playhead tracks the whole video. */
const EditorTimeline: React.FC = () => {
  const frame = useCurrentFrame();
  const x0 = 90, x1 = 990;
  const head = interpolate(frame, [0, FREE_WF_FRAMES - 1], [x0, x1], clamp);
  // Chaotic clips during "the hard way", tidy once the workflow arrives.
  const tidy = interpolate(frame, [sec(CUT1), sec(CUT1 + 0.5)], [0, 1], {...clamp, easing: easeOut});
  const clips = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => {
    const messyX = x0 + random(`cx${i}`) * 760, messyW = 60 + random(`cw${i}`) * 140;
    const tidyX = x0 + i * 100, tidyW = 92;
    const jitter = (1 - tidy) * Math.sin(frame / 3 + i) * 6;
    return {x: messyX + (tidyX - messyX) * tidy + jitter, w: messyW + (tidyW - messyW) * tidy, row: i % 3};
  });
  const bars = new Array(56).fill(0).map((_, i) => 8 + Math.abs(Math.sin(i * 0.9 + frame / 4) * Math.cos(i * 0.37)) * 46);
  return (
    <svg width={1080} height={1920} style={{position: 'absolute', left: 0, top: 0, opacity: 0.9}}>
      <rect x={60} y={1380} width={960} height={330} rx={28} fill="#0E1430" stroke="#ffffff14" strokeWidth={2} />
      {[0, 1, 2].map((r) => <rect key={r} x={x0} y={1410 + r * 62} width={x1 - x0} height={48} rx={10} fill="#ffffff08" />)}
      {clips.map((c, i) => (
        <rect key={i} x={c.x} y={1414 + c.row * 62} width={c.w} height={40} rx={9}
          fill={c.row === 0 ? T.accent2 : c.row === 1 ? T.accent : '#7C6CFF'} opacity={0.85 - (1 - tidy) * 0.25} />
      ))}
      {bars.map((h, i) => (
        <rect key={i} x={x0 + i * 16.2} y={1650 - h / 2} width={8} height={h} rx={4} fill={T.accent2} opacity={0.55} />
      ))}
      <rect x={head - 2} y={1396} width={4} height={300} fill={T.accent} />
      <circle cx={head} cy={1396} r={11} fill={T.accent} />
    </svg>
  );
};

// ---------- Scene 1: "Most people edit videos the hard way." ----------
const SceneHardWay: React.FC = () => {
  const frame = useCurrentFrame();
  const strike = interpolate(frame, [sec(W.way + 0.12), sec(W.way + 0.3)], [0, 1], {...clamp, easing: easeOut});
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'flex-start', paddingTop: 360}}>
      <Rise at={W.most} style={big(150)}>MOST</Rise>
      <Rise at={W.people} style={{...big(150), marginTop: 6}}>PEOPLE</Rise>
      <div style={{display: 'flex', gap: 30, marginTop: 6}}>
        <Rise at={W.edit} style={big(112, T.accent2)}>EDIT</Rise>
        <Rise at={W.videos} style={big(112, T.accent2)}>VIDEOS</Rise>
      </div>
      <Rise at={W.the} style={{...big(70, T.muted), marginTop: 46}}>THE</Rise>
      <Slam at={sec(W.hard)} style={{marginTop: 18}}>
        <div style={{position: 'relative', background: RED, padding: '14px 40px 20px', borderRadius: 18, transform: 'rotate(-3deg)',
          boxShadow: `0 20px 60px ${RED}66`}}>
          <span style={big(128)}>HARD WAY</span>
          <div style={{position: 'absolute', left: 24, top: '52%', height: 12, borderRadius: 6, background: '#fff',
            width: `${strike * 92}%`}} />
        </div>
      </Slam>
    </AbsoluteFill>
  );
};

// ---------- Scene 2: "Today, I'll show you a workflow that does it all" ----------
const NodeIcon: React.FC<{kind: 'wave' | 'cut' | 'play'}> = ({kind}) => (
  <svg width={84} height={84} viewBox="0 0 84 84">
    {kind === 'wave' && [14, 28, 42, 56, 70].map((x, i) => (
      <rect key={i} x={x - 4} y={42 - [10, 22, 30, 18, 8][i]} width={8} height={[10, 22, 30, 18, 8][i] * 2} rx={4} fill={T.bg} />
    ))}
    {kind === 'cut' && (
      <g stroke={T.bg} strokeWidth={7} fill="none" strokeLinecap="round">
        <circle cx={24} cy={60} r={11} /><circle cx={60} cy={60} r={11} />
        <path d="M31 51 L64 12 M53 51 L20 12" />
      </g>
    )}
    {kind === 'play' && <path d="M28 16 L68 42 L28 68 Z" fill={T.bg} />}
  </svg>
);

const SceneWorkflow: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const o = CUT1; // this scene's Sequence starts at CUT1 -> local seconds = global - o
  const nodes = [
    {label: 'TRANSCRIBE', kind: 'wave' as const, c: T.accent2, at: W.workflow + 0.08},
    {label: 'CUT', kind: 'cut' as const, c: T.accent, at: W.workflow + 0.2},
    {label: 'RENDER', kind: 'play' as const, c: '#7C6CFF', at: W.workflow + 0.32},
  ];
  const line = interpolate(frame, [sec(W.workflow + 0.05 - o), sec(W.workflow + 0.45 - o)], [0, 1], {...clamp, easing: easeOut});
  const allPulse = frame >= sec(W.all - o) ? spring({frame: frame - sec(W.all - o), fps, config: {damping: 9, stiffness: 200}}) : 0;
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'flex-start', paddingTop: 330}}>
      <Rise at={W.today - o}>
        <div style={{...big(54, T.bg), background: T.accent, borderRadius: 999, padding: '14px 38px', letterSpacing: 4}}>TODAY</div>
      </Rise>
      <Rise at={W.ill - o} style={{...big(92), marginTop: 44}}>I'LL SHOW YOU</Rise>
      <Slam at={sec(W.workflow - o)} style={{marginTop: 16}}>
        <div style={{...big(150, T.accent), textShadow: `0 0 60px ${T.accent}66`}}>A WORKFLOW</div>
      </Slam>
      <div style={{position: 'relative', width: 900, height: 250, marginTop: 64}}>
        <svg width={900} height={250} style={{position: 'absolute'}}>
          <line x1={150} y1={80} x2={150 + 600 * line} y2={80} stroke="#ffffff55" strokeWidth={6} strokeDasharray="14 12"
            strokeDashoffset={-frame * 2} />
        </svg>
        {nodes.map((n, i) => {
          const p = spring({frame: frame - sec(n.at - o), fps, config: {damping: 12, stiffness: 220}});
          const s = interpolate(p, [0, 1], [0.3, 1]) * (1 + allPulse * 0.08 * Math.sin(Math.PI * Math.min(1, allPulse)));
          return (
            <div key={i} style={{position: 'absolute', left: 150 + i * 300 - 80, top: 0, width: 160, display: 'flex', flexDirection: 'column',
              alignItems: 'center', opacity: frame < sec(n.at - o) ? 0 : 1, transform: `scale(${s})`}}>
              <div style={{width: 160, height: 160, borderRadius: 40, background: n.c, display: 'flex', alignItems: 'center',
                justifyContent: 'center', boxShadow: `0 18px 50px ${n.c}55`}}>
                <NodeIcon kind={n.kind} />
              </div>
              <div style={{...big(34, T.text), marginTop: 18, letterSpacing: 2}}>{n.label}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- Scene 3: "on your own computer" ----------
const SceneComputer: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const o = CUT2;
  const lap = spring({frame: frame - sec(W.computer - o), fps, config: {damping: 14, stiffness: 180}});
  const glow = 0.5 + 0.5 * Math.sin(frame / 4);
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'flex-start', paddingTop: 340}}>
      <div style={{display: 'flex', gap: 28}}>
        <Rise at={W.on - o} style={big(96, T.muted)}>ON YOUR</Rise>
        <Rise at={W.own - o} style={big(96, T.accent2)}>OWN</Rise>
      </div>
      <Slam at={sec(W.computer - o)} style={{marginTop: 18}}><div style={big(140)}>COMPUTER</div></Slam>
      <div style={{marginTop: 60, transform: `translateY(${(1 - lap) * 160}px) scale(${0.85 + lap * 0.15})`, opacity: Math.min(1, lap * 1.5)}}>
        <svg width={520} height={330} viewBox="0 0 520 330">
          <rect x={60} y={10} width={400} height={250} rx={22} fill="#1B2347" stroke={T.accent2} strokeWidth={6} />
          <rect x={86} y={36} width={348} height={198} rx={10} fill={T.bg} />
          <rect x={196} y={96} width={128} height={80} rx={12} fill="none" stroke={T.accent} strokeWidth={6} />
          {[0, 1, 2, 3].map((i) => (
            <g key={i} stroke={T.accent} strokeWidth={5}>
              <line x1={214 + i * 30} y1={84} x2={214 + i * 30} y2={96} /><line x1={214 + i * 30} y1={176} x2={214 + i * 30} y2={188} />
            </g>
          ))}
          <text x={260} y={146} textAnchor="middle" fontFamily={FONT} fontWeight={900} fontSize={30} fill={T.accent}>GPU</text>
          <circle cx={260} cy={136} r={90} fill={T.accent} opacity={0.08 + glow * 0.08} />
          <path d="M20 270 H500 L470 310 H50 Z" fill="#2A3463" />
        </svg>
      </div>
      <Rise at={W.computer + 0.12 - o} style={{marginTop: 10}}>
        <div style={{...big(40, T.accent2), border: `4px solid ${T.accent2}`, borderRadius: 999, padding: '12px 30px', letterSpacing: 3}}>
          100% OFFLINE
        </div>
      </Rise>
    </AbsoluteFill>
  );
};

// ---------- Scene 4: "completely free." + CTA ----------
const Confetti: React.FC<{at: number; x: number; y: number}> = ({at, x, y}) => {
  const frame = useCurrentFrame();
  const f = frame - at;
  if (f < 0) return null;
  const cols = [T.accent, T.accent2, '#7C6CFF', RED, '#ffffff'];
  return (
    <svg width={1080} height={1920} style={{position: 'absolute', left: 0, top: 0}}>
      {new Array(70).fill(0).map((_, i) => {
        const a = random(`a${i}`) * Math.PI * 2, v = 14 + random(`v${i}`) * 26;
        const px = x + Math.cos(a) * v * f * 0.9, py = y + Math.sin(a) * v * f * 0.9 + 0.9 * f * f;
        const o = interpolate(f, [0, 30, 45], [1, 1, 0], clamp);
        return <rect key={i} x={px} y={py} width={14} height={24} rx={3} fill={cols[i % 5]} opacity={o}
          transform={`rotate(${f * 18 + i * 40} ${px + 7} ${py + 12})`} />;
      })}
    </svg>
  );
};

const SceneFree: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const o = CUT3;
  const ctaAt = 5.75 - o;
  const cta = spring({frame: frame - sec(ctaAt), fps, config: {damping: 13, stiffness: 200}});
  const breathe = 1 + Math.sin(frame / 5) * 0.025;
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'flex-start', paddingTop: 380}}>
      <Rise at={W.completely - o} style={{...big(96, T.muted), letterSpacing: 6}}>COMPLETELY</Rise>
      <Ripples x={540} y={720} at={sec(W.free - o)} color={T.accent} size={420} />
      <Slam at={sec(W.free - o)} style={{marginTop: 6}}>
        <div style={{...big(290, T.accent), letterSpacing: -8, transform: `scale(${breathe})`,
          textShadow: `0 0 80px ${T.accent}88, 0 14px 0 #B8730A`}}>FREE</div>
      </Slam>
      <div style={{display: 'flex', gap: 18, marginTop: 40}}>
        {['NO SUBSCRIPTION', 'NO API FEES'].map((t, i) => (
          <Rise key={t} at={W.free + 0.25 + i * 0.12 - o}>
            <div style={{...big(36), background: '#ffffff14', border: '3px solid #ffffff30', borderRadius: 16, padding: '14px 24px',
              letterSpacing: 2}}>✓ {t}</div>
          </Rise>
        ))}
      </div>
      <div style={{marginTop: 70, opacity: frame < sec(ctaAt) ? 0 : 1, transform: `translateY(${(1 - cta) * 80}px) scale(${0.8 + cta * 0.2})`}}>
        <div style={{...big(50, T.bg), background: T.accent2, borderRadius: 999, padding: '24px 52px', letterSpacing: 2,
          boxShadow: `0 0 0 ${8 + Math.sin(frame / 4) * 6}px ${T.accent2}44`}}>FOLLOW FOR THE SETUP →</div>
      </div>
      <Confetti at={sec(W.free - o)} x={540} y={700} />
    </AbsoluteFill>
  );
};

export const FreeWorkflowReel: React.FC = () => {
  const scenes: [number, number, React.FC][] = [
    [0, CUT1, SceneHardWay], [CUT1, CUT2, SceneWorkflow], [CUT2, CUT3, SceneComputer], [CUT3, 6.65, SceneFree],
  ];
  return (
    <AbsoluteFill style={{background: T.bg}}>
      <Background theme={T} />
      <EditorTimeline />
      {scenes.map(([a, b, S], i) => (
        <Sequence key={i} from={sec(a)} durationInFrames={sec(b) - sec(a)}>
          <SceneShell dur={sec(b) - sec(a)}><S /></SceneShell>
        </Sequence>
      ))}
      <Wipe at={sec(CUT1)} theme={T} />
      <Wipe at={sec(CUT3)} theme={T} />
    </AbsoluteFill>
  );
};
