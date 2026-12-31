import type { JobInfo } from "./api";

export interface Clip {
  asset:string; num:number; image:string; description:string; role?:string;
  camera?:number; minimum?:number; maximum?:number; speed?:number; wide?:boolean;
  interpolated?:boolean; seconds?:number;
  match?:string;
}
export interface Peak { at:number; stability:number; motion:number; clipped:number; image:string; tracked:boolean; kind:string }
export interface Peaks { choices:Peak[]; samples:number; start:number; end:number }
export interface Finish {
  color:"classic"|"neutral"|"honey"|"slate"; strength:number;
  motion:"steady"|"arrive"|"leave"|"pulse"; transition:"cut"|"auto"|"dip"; sound:"straight"|"bridge";
}
export interface ResolveFiles {
  folder:string; xml:string; notes:string; frames:number; count:number; stems:number; hlg:number;
}
export interface Shot extends Clip {
  music_beat?:number; downbeat?:boolean; framing?:{center?:number[];panels?:unknown[]};
  evidence?:{method:string;terms:string[];visual:number;checked_at:number;motion?:Peak};
  finish?:Finish;
  name:string; start:number; end:number; cue:number; alternatives?:Clip[];
}
export interface BeatSync { beats:number; cuts:number; worst_ms:number; median_ms:number }
export interface CreativeOptions {
  sequence?:boolean; moments?:boolean; continuity?:boolean;
  pacing?:"anticipate"|"linger"; soundscape?:boolean; independent_cuts?:boolean;
}
export interface CreativeReport {
  summary:string; changed:number; unavailable?:number;
  shots:{reason?:string; status?:string; purpose?:string; before?:number; after?:number}[];
}
export interface Report {
  continuity_report?:CreativeReport;
  soundscape_report?:{stems:string[];lufs:number;true_peak_dbtp:number};
  independent_cuts?:boolean;
  beat_sync?:BeatSync;
  notes:string[]; windows:number; lag:number; frames:number; report:string;
  checks?:{check:string;level:string;msg:string}[];
}
export interface Handoff {
  graded?:number;
  project:string; sequence:string; items:number; markers:number; latest_backup:string; backup_time:number;
  sources:string; timeline:string;
  verification?:{file:string;lag:number;packaged_lag:number;frames:number;windows:number;report:string;native_report:string;beat_sync?:BeatSync};
}
export interface Cut {
  creative?:CreativeOptions; sequence_report?:CreativeReport; moment_report?:CreativeReport; pacing_report?:CreativeReport;
  grid?:{bpm:number;offset:number;times:number[]};
  key:string; style?:string; title:string; idea:string; revision:number; shots:Shot[];
  file?:string; poster?:string; qa?:Report;
  premiere?:Handoff;
  resolve?:ResolveFiles;
  history?:number[];
  exports:{key:string;file:string;created:number;revision:number;premiere?:Handoff;resolve?:ResolveFiles}[];
}
export interface Entry { id:string; title:string; readonly?:boolean }
export interface Reel extends Entry {
  smart?:boolean; reference?:string;
  frames:number; cuts:Cut[]; music?:string; music_url?:string; offset?:number; character?:string; prompt?:string; field?:boolean;
}
export interface Preferences { style:string|null; votes:Record<string,number>; last:number|null; count:number }
export interface Music { name:string; path:string; duration:number; url:string }
export interface Index { projects:Entry[]; profile:Preferences; tracks:Music[]; count:number; ready:boolean; field:boolean; visual?:boolean; beats?:boolean; soundscape?:boolean; references?:{key:string;name:string}[] }
export interface Brief extends CreativeOptions { title:string; music:string; start:number; duration:number; prompt:string; field:boolean; smart?:boolean;reference?:string;every_beat?:boolean }

async function call<T>(path:string, data?:unknown, signal?:AbortSignal):Promise<T>{
  const res=await fetch("/api/director"+path,{signal,cache:"no-store",...(data!==undefined ?
    {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}:{})});
  if(!res.ok){
    const err=await res.json().catch(()=>({}));
    throw Error(typeof err.detail==="string"?err.detail:err.detail?.[0]?.msg??"Studio could not finish that action.");
  }
  return res.json();
}

const version=(c:Cut)=>({style:c.style,revision:c.revision});
export const director={
  index:()=>call<Index>(""),
  read:(id:string)=>call<Reel>("/project/"+id),
  search:(q:string,signal:AbortSignal,visual=false)=>call<Clip[]>("/library?q="+encodeURIComponent(q)+"&visual="+visual,undefined,signal),
  moments:(id:string,c:Cut,index:number,signal:AbortSignal)=>
    call<Peaks>("/project/"+id+"/moments",{...version(c),index},signal),
  plan:(brief:Brief)=>call<Reel>("/plan",brief),
  refine:(id:string,c:Cut)=>call<Reel>("/project/"+id+"/refine",version(c)),
  preview:(id:string,c:Cut,index:number,signal:AbortSignal)=>
    call<{file:string}>("/project/"+id+"/preview",{...version(c),index},signal),
  change:(id:string,c:Cut,index:number,asset:string,camera?:number)=>
    call<Reel>("/project/"+id+"/shot",{...version(c),index,asset,camera}),
  trim:(id:string,c:Cut,index:number,end:number)=>
    call<Reel>("/project/"+id+"/trim",{...version(c),index,end}),
  restore:(id:string,c:Cut,source:number)=>
    call<Reel>("/project/"+id+"/restore",{...version(c),source}),
  finish:(id:string,c:Cut,index:number,options:Finish,whole:boolean)=>
    call<Reel>("/project/"+id+"/finish",{...version(c),index,...options,whole}),
  premiere:(id:string,c:Cut,operation:"premiere"|"verify")=>
    call<JobInfo>("/project/"+id+"/"+operation,version(c)),
  resolve:(id:string,c:Cut)=>call<JobInfo>("/project/"+id+"/resolve",version(c)),
  render:(id:string,c:Cut)=>call<JobInfo>("/project/"+id+"/export",version(c)),
  scan:()=>call<JobInfo>("/scan",{}),
  vote:(action:string,subject:string,other?:string)=>call<Preferences>("/feedback",{action,subject,other}),
};
