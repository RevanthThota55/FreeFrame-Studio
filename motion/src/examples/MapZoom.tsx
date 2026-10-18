import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import '../shared/fonts';
import {FONT} from '../shared/fonts';
import {clamp, easeInOut, sec} from '../shared/motion';
import {GEO, MapView, VIEWS, toScreen, zoomCam} from '../maps/MapView';

// India -> Telangana -> Hyderabad camera zoom. Add cities/points in pipeline/geo_build.py.
export const MAPZOOM_FRAMES = sec(8);

export const MapZoom: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p1 = interpolate(frame, [sec(1.2), sec(3.2)], [0, 1], {...clamp, easing: easeInOut});
  const p2 = interpolate(frame, [sec(4.2), sec(6.2)], [0, 1], {...clamp, easing: easeInOut});
  const cam = p2 > 0 ? zoomCam(VIEWS.telangana, VIEWS.hyderabad, p2) : zoomCam(VIEWS.india, VIEWS.telangana, p1);
  const [hx, hy] = GEO.points.Hyderabad;
  const pin = toScreen(cam, hx, hy);
  const label = spring({frame: frame - sec(6.3), fps, config: {damping: 14, stiffness: 160}});
  const title = p2 > 0.5 ? 'HYDERABAD' : p1 > 0.5 ? 'TELANGANA' : 'INDIA';
  return (
    <AbsoluteFill style={{background: '#EAF1F7', fontFamily: FONT}}>
      <MapView cam={cam} style="day" outline={interpolate(frame, [0, 30], [0, 1], clamp)}
        telangana={interpolate(frame, [sec(2.4), sec(3.2)], [0, 1], clamp)}
        districts={interpolate(frame, [sec(3.2), sec(4)], [0, 1], clamp)}
        roads={interpolate(frame, [sec(5.2), sec(7)], [0, 1], clamp)} />
      <div style={{position: 'absolute', left: pin.x - 18, top: pin.y - 18, width: 36, height: 36, borderRadius: 18,
        background: '#FF8A1F', border: '6px solid white', boxShadow: '0 6px 20px rgba(0,0,0,.3)', transform: `scale(${label})`}} />
      <div style={{position: 'absolute', top: 300, width: 1080, textAlign: 'center', fontSize: 96, fontWeight: 900, color: '#0B1B2B', letterSpacing: -2}}>
        {title}
      </div>
      <div style={{position: 'absolute', bottom: 40, right: 40, fontSize: 22, color: '#5d6b78'}}>© OpenStreetMap contributors</div>
    </AbsoluteFill>
  );
};
