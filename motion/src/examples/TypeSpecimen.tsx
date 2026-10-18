import React from 'react';
import {AbsoluteFill} from 'remotion';
import {FACE} from '../shared/typefaces';

// One-frame specimen of the offline type library (render with `remotion still ... TypeSpecimen`).
export const TypeSpecimen: React.FC = () => (
  <AbsoluteFill style={{background: '#F4F1EA', padding: 60, display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 22, alignContent: 'start'}}>
    {Object.entries(FACE).map(([k, f]) => (
      <div key={k} style={{borderTop: '2px solid #111', paddingTop: 10}}>
        <div style={{fontFamily: FACE.plexMono, fontSize: 16, color: '#666'}}>{k}</div>
        <div style={{fontFamily: f, fontSize: 64, lineHeight: 1.05, color: '#111', fontWeight: 700}}>Motion 42</div>
      </div>
    ))}
  </AbsoluteFill>
);
