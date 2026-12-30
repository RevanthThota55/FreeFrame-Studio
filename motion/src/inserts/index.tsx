import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import {InsertChecklist, ChecklistProps, checklistDefaults} from './Checklist';
import {InsertStat, StatProps, statDefaults} from './Stat';
import {InsertTerminal, TerminalProps, terminalDefaults} from './Terminal';
import {InsertTimeline, TimelineProps, timelineDefaults} from './Timeline';
import {InsertTree, TreeProps, treeDefaults} from './Tree';
import {InsertWindow, WindowProps, windowDefaults} from './Window';

// Explainer inserts, rendered per plan by pipeline/render.py with --props (duration in seconds -> frames).
const meta = <P extends {duration: number}>(): CalculateMetadataFunction<P> => ({props}) => ({
  durationInFrames: Math.max(1, Math.round((props.duration || 4) * 30)),
});
const common = {fps: 30, width: 1080, height: 1920, durationInFrames: 150} as const;

export const Inserts: React.FC = () => (
  <>
    <Composition id="InsertChecklist" component={InsertChecklist} defaultProps={checklistDefaults} calculateMetadata={meta<ChecklistProps>()} {...common} />
    <Composition id="InsertTree" component={InsertTree} defaultProps={treeDefaults} calculateMetadata={meta<TreeProps>()} {...common} />
    <Composition id="InsertTerminal" component={InsertTerminal} defaultProps={terminalDefaults} calculateMetadata={meta<TerminalProps>()} {...common} />
    <Composition id="InsertTimeline" component={InsertTimeline} defaultProps={timelineDefaults} calculateMetadata={meta<TimelineProps>()} {...common} />
    <Composition id="InsertStat" component={InsertStat} defaultProps={statDefaults} calculateMetadata={meta<StatProps>()} {...common} />
    <Composition id="InsertWindow" component={InsertWindow} defaultProps={windowDefaults} calculateMetadata={meta<WindowProps>()} {...common} />
  </>
);
