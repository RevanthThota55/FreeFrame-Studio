import { useState } from "react";
import { Check, Download, FolderOpen } from "lucide-react";
import { toast } from "sonner";
import type { Finish, ResolveFiles, Shot } from "../directorApi";

const defaults:Finish={color:"classic",strength:75,motion:"steady",transition:"cut",sound:"straight"};
const looks=[
  ["classic","Original","V10 base"],
  ["neutral","Natural","Clean light"],
  ["honey","Honey","Warm glow"],
  ["slate","Slate","Cool air"]
] as const;
const motions={steady:"Steady",arrive:"Slow into cue",leave:"Accelerate out",pulse:"Slow, then rise"};

export function FinishControls({shot,busy,apply,field,first}:{shot:Shot;busy:boolean;field:boolean;first:boolean;apply:(f:Finish,whole:boolean)=>void}){
  const [v,set]=useState<Finish>(shot.finish||defaults);
  const [whole,setWhole]=useState(false);
  return <form className="dr-finish" onSubmit={e=>{e.preventDefault();apply(v,whole)}}>
    <div className="dr-finish-head"><img src={shot.image} alt=""/><div><b>{shot.name} · #{shot.num}</b>
      <p>Action at {(shot.cue/30).toFixed(2)}s · {(shot.camera||0).toFixed(2)}s in camera</p></div></div>
    <b>Color in Premiere</b>
    <div className="dr-looks">{looks.map(([key,label,desc])=>
      <button type="button" key={key} aria-pressed={v.color===key} onClick={()=>set({...v,color:key})}>
        <i className={"dr-sample dr-"+key}/><b>{label}</b><small>{desc}</small>
      </button>)}</div>
    {v.color!=="classic"&&<label className="dr-strength">Intensity <input aria-label="Look intensity" type="range" min={0} max={100} value={v.strength}
      onChange={e=>set({...v,strength:+e.target.value})}/><small>{v.strength}%</small></label>}
    <p>{v.color==="classic"?"Keep the original Studio conversion.":"Studio prepares an SDR base. The creative grade stays editable in Lumetri. Export in Premiere to compare both versions."}</p>
    <div className="dr-pair">
      <label>Camera speed<select value={v.motion} aria-label="Camera speed" onChange={e=>set({...v,motion:e.target.value as Finish["motion"]})}>
        {Object.entries(motions).map(([key,label])=><option key={key} value={key} disabled={!whole&&shot.interpolated&&key!=="steady"}>{label}</option>)}
      </select></label>
      <label>Transition into shot<select aria-label="Transition into shot" value={v.transition} disabled={shot.music_beat!==undefined||(first&&!whole)}
        onChange={e=>set({...v,transition:e.target.value as Finish["transition"]})}>
        <option value="cut">Straight cut</option><option value="auto">Follow the light</option><option value="dip">Dip to black</option>
      </select></label>
    </div>
    <p>{v.motion!=="steady"?"Speed ramps use original camera frames and hold the action on its cue. Interpolated shots stay steady. ":""}{v.transition==="auto"?"A short dip can mark a large drop in brightness. Other edits stay clean.":"Speed and transition choices are rendered into the selects."}</p>
    {field&&<label className="dr-field"><input type="checkbox" checked={v.sound==="bridge"} onChange={e=>set({...v,sound:e.target.checked?"bridge":"straight"})}/>Carry location sound across cuts and soften music under accents</label>}
    <label className="dr-field"><input type="checkbox" checked={whole} onChange={e=>setWhole(e.target.checked)}/>Apply these settings to the entire cut</label>
    <button className="dr-primary" disabled={busy}><Check/>{whole?"Apply to entire cut":"Apply to this shot"}</button>
  </form>
}

export function ResolvePanel({files}:{files:ResolveFiles}){
  return <div className="dr-box dr-handoff">
    <b>Resolve grading package</b>
    <p>{files.count} ProRes 422 HQ selects · {files.hlg} HLG · {files.count-files.hlg} Rec.709 · {files.stems} stereo stems</p>
    <p>In a new Resolve project at 30 fps, import the timeline below. Check the camera color spaces against the grading sheet. Speed and framing are prepared. Recreate any marked dips after grading.</p>
    <code>{files.xml}</code>
    <div className="dr-row"><button className="dr-link" onClick={()=>navigator.clipboard.writeText(files.xml).then(()=>toast.success("Timeline path copied")).catch(()=>toast.error("Select the timeline path to copy it."))}><FolderOpen/>Copy XML path</button>
      <a className="dr-link" download href={files.notes}><Download/>Grading sheet</a>
    </div>
    <p>Media and timeline checked locally. Import in Resolve still needs confirmation.</p>
  </div>
}
