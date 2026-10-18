import React from 'react';
import {interpolate} from 'remotion';
import geoData from './geo.json';

type Geo = {
  india: string; states: string[]; telangana: string; tsDistricts: string[]; hydDistrict: string;
  roads: {orr: string; major: string; primary: string; secondary: string};
  lakes: string[]; points: Record<string, [number, number]>;
  bbox: Record<string, [number, number, number, number]>;
};
export const GEO = geoData as unknown as Geo;

export type Cam = {cx: number; cy: number; s: number};
export const VIEWS: Record<string, Cam> = {
  india: {cx: 86.5, cy: 3, s: 0.98},
  telangana: {cx: -22.7, cy: 138, s: 6.3},
  hyderabad: {cx: -47.7, cy: 156.2, s: 62},
};

/** Zoom between two cameras the way a map app does: log-scale zoom, centre moves so the target stays put. */
export const zoomCam = (a: Cam, b: Cam, p: number): Cam => {
  const s = Math.exp(interpolate(p, [0, 1], [Math.log(a.s), Math.log(b.s)]));
  const k = a.s === b.s ? p : (1 / a.s - 1 / s) / (1 / a.s - 1 / b.s);
  return {s, cx: a.cx + (b.cx - a.cx) * k, cy: a.cy + (b.cy - a.cy) * k};
};

export const toScreen = (cam: Cam, x: number, y: number, ox = 540, oy = 760) => ({
  x: ox + (x - cam.cx) * cam.s,
  y: oy + (y - cam.cy) * cam.s,
});

type Style = 'day' | 'night';
const PAL = {
  day: {sea: 'transparent', land: '#FFFFFF', coast: '#071A2B', states: '#C9D3E1', ts: '#E3711A', tsLine: '#FFFFFF',
        sec: '#D3DAE5', pri: '#AEBACB', major: '#334A66', orr: '#E3711A', lake: '#8FC6F2'},
  night: {sea: 'transparent', land: '#0E2338', coast: '#E3711A', states: '#1F3D5C', ts: '#E3711A', tsLine: '#0E2338',
          sec: '#1A3350', pri: '#25486C', major: '#5E7FA3', orr: '#E3711A', lake: '#1E4E7A'},
};

export const MapView: React.FC<{
  cam: Cam; style?: Style; width?: number; height?: number; ox?: number; oy?: number;
  outline?: number;        // 0..1 draw-on of the India coastline/border
  statesOpacity?: number;
  telangana?: number;      // 0..1 Telangana fill
  districts?: number;      // 0..1 Telangana district lines
  roads?: number;          // 0..1 radial reveal of Hyderabad roads
  roadsFade?: number;      // overall road opacity
  children?: React.ReactNode; // extra SVG in world coordinates
}> = ({cam, style = 'day', width = 1080, height = 1920, ox = 540, oy = 760, outline = 1, statesOpacity = 1,
  telangana = 0, districts = 0, roads = 0, roadsFade = 1, children}) => {
  const P = PAL[style];
  const hyd = GEO.points.Hyderabad;
  const ns = {vectorEffect: 'non-scaling-stroke' as const};
  const clipId = `roads-${style}`;
  return (
    <svg width={width} height={height} style={{position: 'absolute', left: 0, top: 0}}>
      <defs>
        <clipPath id={clipId}><circle cx={hyd[0]} cy={hyd[1]} r={0.01 + roads * 16} /></clipPath>
        <filter id={`glow-${style}`} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <g transform={`translate(${ox} ${oy}) scale(${cam.s}) translate(${-cam.cx} ${-cam.cy})`}>
        <path d={GEO.india} fill={P.land} />
        <g opacity={statesOpacity}>
          {GEO.states.map((d, i) => <path key={i} d={d} fill="none" stroke={P.states} strokeWidth={1.4} {...ns} />)}
        </g>
        <path d={GEO.telangana} fill={P.ts} fillOpacity={telangana * (1 - roads * 0.86)} stroke={P.ts}
          strokeWidth={interpolate(telangana, [0, 1], [0, 3.5])} {...ns} />
        <g opacity={districts * (1 - roads)}>
          {GEO.tsDistricts.map((d, i) => <path key={i} d={d} fill="none" stroke={P.tsLine} strokeWidth={1.2} strokeOpacity={0.8} {...ns} />)}
        </g>
        {roads > 0 && (
          <g clipPath={`url(#${clipId})`} opacity={roadsFade}>
            {GEO.lakes.map((d, i) => <path key={i} d={d} fill={P.lake} />)}
            <path d={GEO.roads.secondary} fill="none" stroke={P.sec} strokeWidth={1.3} strokeLinecap="round" {...ns} />
            <path d={GEO.roads.primary} fill="none" stroke={P.pri} strokeWidth={2} strokeLinecap="round" {...ns} />
            <path d={GEO.roads.major} fill="none" stroke={P.major} strokeWidth={3} strokeLinecap="round" {...ns} />
            <path d={GEO.roads.orr} fill="none" stroke={P.orr} strokeWidth={5} strokeLinecap="round" filter={`url(#glow-${style})`} {...ns} />
          </g>
        )}
        <path d={GEO.india} fill="none" stroke={P.coast} strokeWidth={style === 'night' ? 3 : 2.4} pathLength={1}
          strokeDasharray={1} strokeDashoffset={1 - outline} strokeLinejoin="round" {...ns}
          filter={style === 'night' ? `url(#glow-${style})` : undefined} />
        {children}
      </g>
    </svg>
  );
};
