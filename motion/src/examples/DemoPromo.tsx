import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame} from 'remotion';
import '../shared/fonts';
import {FONT} from '../shared/fonts';
import {Background, Captions, CapWord, Ripples, Slam, Theme, Wipe, clamp, sec} from '../shared/motion';
import {CheckBadge, PinIcon} from '../shared/icons';

// A 7-second example built only from src/shared — copy it as a starting point for your own ads.
export const DEMO_FRAMES = sec(7);

const THEME: Theme = {bg: '#07070A', bg2: '#16121F', accent: '#FF8A1F', accent2: '#22C7B5', text: '#F5F2EC', muted: '#A19FA9', card: '#16161F'};

// Word timings (seconds). For a real voiceover, take these from pipeline/transcribe.py output.
const LINES: CapWord[][] = [
  [{w: 'Edit', s: 2.2, e: 2.5}, {w: 'videos', s: 2.5, e: 2.9}],
  [{w: 'on', s: 2.9, e: 3.05}, {w: 'your', s: 3.05, e: 3.3}, {w: 'own', s: 3.3, e: 3.6}, {w: 'GPU', s: 3.6, e: 4.1}],
  [{w: 'తెలుగు', s: 4.3, e: 4.9}, {w: 'हिन्दी', s: 4.9, e: 5.5}],
];

export const DemoPromo: React.FC = () => {
  const frame = useCurrentFrame();
  const fade = interpolate(frame, [DEMO_FRAMES - 12, DEMO_FRAMES], [1, 0], clamp);
  return (
    <AbsoluteFill style={{fontFamily: FONT, opacity: fade}}>
      <Background theme={THEME} />
      <Ripples x={540} y={760} at={6} color={THEME.accent} />
      <Sequence from={0} durationInFrames={sec(2.1)}>
        <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', paddingBottom: 300}}>
          <Slam at={6}><PinIcon size={220} color={THEME.accent} color2={THEME.bg} /></Slam>
          <Slam at={16} style={{marginTop: 50, fontSize: 112, fontWeight: 900, color: THEME.text, letterSpacing: -3}}>FREEFRAME</Slam>
          <Slam at={24} style={{fontSize: 52, fontWeight: 800, color: THEME.accent}}>STUDIO</Slam>
        </AbsoluteFill>
      </Sequence>
      <Wipe at={sec(2)} theme={THEME} />
      <Sequence from={sec(2.1)}>
        <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', paddingBottom: 380}}>
          <Slam at={sec(5.6) - sec(2.1)}><CheckBadge size={200} color={THEME.accent2} color2={THEME.bg} /></Slam>
        </AbsoluteFill>
      </Sequence>
      <Captions groups={LINES} theme={THEME} y={1050} />
    </AbsoluteFill>
  );
};
