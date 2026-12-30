import React from 'react';
import {Composition} from 'remotion';
import {DEMO_FRAMES, DemoPromo} from './examples/DemoPromo';
import {MAPZOOM_FRAMES, MapZoom} from './examples/MapZoom';
import {TypeSpecimen} from './examples/TypeSpecimen';
import {FREE_WF_FRAMES, FreeWorkflowReel} from './examples/FreeWorkflowReel';
import {Inserts} from './inserts';

// Your own brand/client compositions go in src/private/ (gitignored). If src/private/registry.tsx
// exports `PrivateCompositions`, it is registered here automatically.
const priv = (require as unknown as {context: (d: string, r: boolean, re: RegExp) => {keys: () => string[]; (k: string): any}})
  .context('./private', false, /registry\.tsx$/);
const Private: React.FC = priv.keys().length ? priv(priv.keys()[0]).PrivateCompositions : () => null;

export const Root: React.FC = () => (
  <>
    <Composition id="DemoPromo" component={DemoPromo} durationInFrames={DEMO_FRAMES} fps={30} width={1080} height={1920} />
    <Composition id="MapZoom" component={MapZoom} durationInFrames={MAPZOOM_FRAMES} fps={30} width={1080} height={1920} />
    <Composition id="FreeWorkflowReel" component={FreeWorkflowReel} durationInFrames={FREE_WF_FRAMES} fps={30} width={1080} height={1920} />
    <Composition id="TypeSpecimen" component={TypeSpecimen} durationInFrames={1} fps={30} width={1920} height={1080} />
    <Inserts />
    <Private />
  </>
);
