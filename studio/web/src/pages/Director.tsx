import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeftRight, Check, ChevronDown, Clapperboard, Download, Film, FolderOpen, Heart, Images, LoaderCircle, Music2, Pause, Play, Plus, RefreshCw, Search, ShieldCheck, SkipForward, Undo2, Upload, X } from "lucide-react";
import { toast } from "sonner";
import { studio } from "../api";
import { director, type Clip, type Cut, type Handoff, type Index, type Music, type Reel, type Shot } from "../directorApi";
import { useStore, lastLog } from "../store";
import "./Director.css";
import { FinishControls, ResolvePanel } from "./Finishing";
import { SlidersHorizontal, Focus } from "lucide-react";
import { MomentPicker } from "./MomentPicker";

const fmt=(s:number)=>s.toFixed(2)+"s";
const error=(e:unknown)=>e instanceof Error?e.message:"Please try again.";
const pending=["queued","running","cancelling"];

function PremiereFiles({record}:{record:Handoff}){
  const checked=record.verification;
  const copy=async(path:string)=>{
    try{await navigator.clipboard.writeText(path);toast.success("Path copied")}
    catch{toast.error("Select the path and copy it manually.")}
  };
  return <div className="dr-box dr-handoff">
    <b>{record.sequence}</b>
    <p>{record.items} timeline items · {record.markers} markers</p>
    <button className="dr-link" onClick={()=>copy(record.project)}><FolderOpen/>Copy project path</button>
    <code>{record.project}</code>
    <button className="dr-link" onClick={()=>copy(record.latest_backup)}><ShieldCheck/>Copy recovery path</button>
    <code>{record.latest_backup}</code>
    <p>Studio checks for saved changes every 30 seconds while running. Refresh to see the latest copy.</p>
    <div className="dr-row">
      <a className="dr-link" href={record.timeline} download>Timeline</a>
      <a className="dr-link" href={record.sources} download>Camera sources</a>
    </div>
    {checked&&<>
      <b>Checked Premiere export</b>
      <p>{checked.frames} frames · {checked.windows} audio checks · Adobe offset {checked.lag} ms · Delivery offset {checked.packaged_lag} ms</p>
      {checked.beat_sync&&<p>{checked.beat_sync.cuts} picture changes checked · Within {checked.beat_sync.worst_ms} ms of detected beats</p>}
      <p>Premiere picture with the verified Studio mix. This check covers the exported revision.</p>
      <div className="dr-row"><a className="dr-link" download href={checked.file}><Download/>Save Premiere MP4</a>
        <a className="dr-link" href={checked.report} download>Frame checks</a>
        <a className="dr-link" href={checked.native_report} download>Adobe audio</a></div>
    </>}
  </div>;
}

function Dialog({title,close,children}:{title:string;close:()=>void;children:ReactNode}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const d=ref.current!;d.showModal();return()=>d.close()},[]);
  return <dialog ref={ref} aria-label={title} onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===ref.current)close()}}>
    <div className="dr-dialog"><div className="dr-row"><h2>{title}</h2><button className="dr-icon" onClick={close} aria-label="Close"><X/></button></div>{children}</div>
  </dialog>;
}

function MotionPreview({id,cut,index,close}:{id:string;cut:Cut;index:number;close:()=>void}){
  const [url,setUrl]=useState("");
  const [problem,setProblem]=useState("");
  const shot=cut.shots[index];
  useEffect(()=>{
    const controller=new AbortController();
    setUrl("");setProblem("");
    director.preview(id,cut,index,controller.signal).then(r=>setUrl(r.file))
      .catch(e=>{if(!controller.signal.aborted)setProblem(error(e))});
    return ()=>controller.abort()
  },[id,cut.key,cut.revision,index]);
  return <Dialog title={shot.name+" · #"+shot.num} close={close}>
    <div className="dr-motion">
      {problem?<p role="alert">{problem}</p>:url?
        <video src={url} muted autoPlay playsInline loop controls onError={()=>setProblem("Could not play this preview.")}/>:
        <p role="status"><LoaderCircle className="animate-spin"/>Preparing motion preview…</p>}
    </div>
    <p>Muted preview · {fmt((shot.end-shot.start)/30)} · {shot.finish&&shot.finish.motion!=="steady"?"Speed ramp":Math.round((shot.speed||1)*100)+"% speed"} · Source cue {fmt(shot.camera||0)}</p>
  </Dialog>
}

function NewReel({index,done,close,initial}:{index:Index;done:(r:Reel)=>void;close:()=>void;initial?:Reel}){
  const [tracks,setTracks]=useState(index.tracks);
  const [smart,setSmart]=useState(!!initial?.smart&&!!index.visual);
  const [sequence,setSequence]=useState(false);
  const [moments,setMoments]=useState(false);
  const [continuity,setContinuity]=useState(false);
  const [pacing,setPacing]=useState<""|"anticipate"|"linger">("");
  const [soundscape,setSoundscape]=useState(false);
  const [independent,setIndependent]=useState(false);
  const [everyBeat,setEveryBeat]=useState(!!index.beats&&!!initial?.cuts[0]?.grid);
  const [reference,setReference]=useState(index.references?.some(r=>r.key===initial?.reference)?initial?.reference||"":"");
  const [music,setMusic]=useState(initial?.music||tracks[0]?.path||"");
  const [title,setTitle]=useState("");
  const [prompt,setPrompt]=useState(initial?.prompt||"");
  const [field,setField]=useState(index.field&&!!initial?.field);
  const [start,setStart]=useState(String(initial?.offset??0));
  const [length,setLength]=useState(String(initial?initial.frames/30:17.2));
  const [loading,setLoading]=useState("");
  const [message,setMessage]=useState("");
  const [playing,setPlaying]=useState(false);
  const audio=useRef<HTMLAudioElement>(null);
  const chosen=tracks.find(t=>t.path===music);
  const stop=()=>{audio.current?.pause();setPlaying(false)};
  const valid=!!chosen&&start!==""&&+start>=0&&+length>=3&&+length<=30&&+length+(+start)<=chosen.duration+.001;
  function choose(t:Music){
    stop();setMusic(t.path);setStart("0");setLength(String(Math.min(17.2,Math.floor(t.duration*10)/10)));setMessage("");
  }
  async function upload(file:File){
    if(!/\.(mp3|wav|m4a|flac|ogg)$/i.test(file.name)){setMessage("Choose MP3, WAV, M4A, FLAC or OGG audio.");return}
    stop();setLoading("Adding music…");
    try{
      const a=await studio.upload(file,()=>{});
      const next=(await director.index()).tracks;
      const t=next.find(x=>"music/"+x.path===a.path);
      if(!t)throw Error("Could not load this track.");
      setTracks(next);choose(t);
    }catch(e){setMessage(error(e))}finally{setLoading("")}
  }
  async function preview(){
    if(playing){stop();return}
    const a=audio.current!;
    try{a.currentTime=+start;await a.play();setPlaying(true)}catch{setMessage("The browser could not play this track. Try WAV or MP3.")}
  }
  async function plan(){
    stop();setLoading("Picking shots for three cuts…");setMessage("");
    try{done(await director.plan({title,prompt,music,start:+start,duration:+length,field,smart,every_beat:everyBeat,
      pacing:smart&&!everyBeat&&pacing?pacing:undefined,soundscape,independent_cuts:independent,
      sequence:smart&&sequence,moments:smart&&moments,continuity,reference:smart&&reference?reference:undefined}))}
    catch(e){setMessage(error(e));setLoading("")}
  }
  return <Dialog title="New travel reel" close={()=>{if(!loading)close()}}>
    <form onSubmit={e=>{e.preventDefault();if(valid&&!loading)plan()}}>
      <label>Reel name<input placeholder="A morning in Kashi" maxLength={72} value={title} onChange={e=>setTitle(e.target.value)} required pattern=".*\S.*"/></label>
      <label>What should we look for?<textarea maxLength={500} rows={2} placeholder="Mountain roads, a rider in red, then the sea at sunset…" value={prompt} onChange={e=>setPrompt(e.target.value)}/></label>
      {index.visual&&<label className="dr-field"><input type="checkbox" checked={smart} onChange={e=>setSmart(e.target.checked)}/>Find scenes in story order</label>}
      {smart&&<div className="dr-guide">
        <p>Separate scenes with arrows or commas. Use a library number to keep a shot, or add a time in seconds to keep the exact moment. Try “misty peaks → #355@1.29 falling petals → sunset at sea”.</p>
        {!!index.references?.length&&<label>Journey reference
          <select aria-label="Journey reference" value={reference} onChange={e=>setReference(e.target.value)}>
            <option value="">Follow the soundtrack</option>
            {index.references.map(r=><option key={r.key} value={r.key}>{r.name}</option>)}
          </select>
        </label>}
        {reference&&<p>Uses {everyBeat?"movement and light":"timing, movement and light"} from the first minute. All shots come from your library.</p>}
      </div>}
      <fieldset className="dr-assists">
        <legend>Optional editing passes</legend>
        {index.visual&&!smart&&<p>Turn on story order above to compare shots and check camera timing.</p>}
        {smart&&<>
          <label className="dr-field"><input type="checkbox" checked={sequence} onChange={e=>setSequence(e.target.checked)}/>
            <span><b>Shape the story</b>Compare neighbouring views while planning. Keep pinned shots.</span></label>
          <label className="dr-field"><input type="checkbox" checked={moments} onChange={e=>setMoments(e.target.checked)}/>
            <span><b>Check camera timing</b>Use Refine cut to find clear action and avoid repeated frames.</span></label>
          <label>Story pacing
            <select aria-label="Story pacing" value={everyBeat?"":pacing} disabled={everyBeat}
                    onChange={e=>setPacing(e.target.value as typeof pacing)}>
              <option value="">Keep planned cuts</option>
              <option value="anticipate">Anticipate</option>
              <option value="linger">Linger</option>
            </select>
            <span>{everyBeat?"Every beat locks all cut times.":pacing==="anticipate"?
              "Refine cut can show more of the approach to an action. Pinned moments stay on the same frame.":
              pacing==="linger"?"Refine cut can hold a reaction or a quiet view. Pinned moments stay on the same frame.":
              "Choose when to hold a shot longer."}</span>
          </label>
        </>}
        <label className="dr-field"><input type="checkbox" checked={continuity} onChange={e=>setContinuity(e.target.checked)}/>
          <span><b>Balance colour</b>Match compatible shots on export. Keep manual grades.</span></label>
        <label className="dr-field"><input type="checkbox" checked={independent} onChange={e=>setIndependent(e.target.checked)}/>
          <span><b>Prepare for precise revisions</b>Start each shot independently so a later replacement can preserve the rest.</span></label>
      </fieldset>
      <div className="dr-row"><b>Soundtrack</b><label className="dr-link dr-upload"><Upload/>Add local audio<input type="file" aria-label="Add local audio" accept=".mp3,.wav,.m4a,.flac,.ogg" disabled={!!loading} onChange={e=>{if(e.target.files?.[0])upload(e.target.files[0]);e.target.value=""}}/></label></div>
      <select value={music} aria-label="Soundtrack" onChange={e=>choose(tracks.find(x=>x.path===e.target.value)!)}>
        {!chosen&&<option value="">Choose a track</option>}
        {tracks.map(t=><option key={t.path} value={t.path}>{t.name} · {fmt(t.duration)}</option>)}
      </select>
      <div className="dr-pair">
        <label>Start in seconds<input type="number" min="0" step="any" value={start} onChange={e=>{stop();setStart(e.target.value)}}/></label>
        <label>Length in seconds<input type="number" min="3" max="30" step="any" value={length} onChange={e=>{stop();setLength(e.target.value)}}/></label>
      </div>
      <audio ref={audio} preload="metadata" src={chosen?.url} onTimeUpdate={e=>{if(e.currentTarget.currentTime>=+start+(+length))stop()}} onEnded={stop}/>
      {valid?<button type="button" className="dr-link" onClick={preview}>{playing?<Pause/>:<Play/>}{playing?"Pause":"Listen to"} {fmt(+start)} – {fmt(+start+(+length))}</button>:
        <p>Select 3–30 seconds within the track.</p>}
      {index.beats&&<label className="dr-field"><input type="checkbox" checked={everyBeat} onChange={e=>setEveryBeat(e.target.checked)}/>Change shot on every beat</label>}
      {everyBeat&&<p>Start and end snap to nearby beats. All three cuts use the main pulse. You can still choose which moment plays in each shot.</p>}
      {index.field&&<label className="dr-field"><input type="checkbox" checked={field} onChange={e=>{setField(e.target.checked);if(e.target.checked)setSoundscape(false)}}/>Add matching location sounds and accents from my recordings</label>}
      {index.soundscape&&<label className="dr-field"><input type="checkbox" checked={soundscape} onChange={e=>{setSoundscape(e.target.checked);if(e.target.checked)setField(false)}}/>Use only the camera soundscape on export</label>}
      <p>{soundscape?"The track above sets the timing. Export replaces it with reviewed location recordings on separate tracks.":"All three storyboards use the same music. Camera audio stays muted. Optional field sounds are mixed during rendering."}</p>
      {message&&<p role="alert">{message}</p>}
      <button className="dr-primary" disabled={!valid||!!loading||(smart&&!prompt.trim())}>{loading?<LoaderCircle className="animate-spin"/>:<Clapperboard/>}{loading||"Generate three cuts"}</button>
    </form>
  </Dialog>;
}

function Library({close,shot,select,editable,busy,scan,count,visual}:{close:()=>void;shot?:Shot;select:(c:Clip)=>void;editable:boolean;busy:boolean;scan:()=>void;count:number;visual?:boolean}){
  const [useVisual,setVisual]=useState(false);
  const [q,setQ]=useState("");
  const [rows,setRows]=useState<Clip[]|null>(null);
  const [problem,setProblem]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    setProblem("");setRows(null);
    const t=setTimeout(()=>director.search(q,controller.signal,useVisual).then(v=>{if(!controller.signal.aborted)setRows(v)}).catch(e=>{if(!controller.signal.aborted)setProblem(error(e))}),useVisual?360:160);
    return()=>{controller.abort();clearTimeout(t)};
  },[q,useVisual]);
  return <Dialog title="Visual library" close={close}>
    <div className="dr-row"><span>{count} recordings · {q?"Search results":"Editorial picks"}</span>
      <button className="dr-link" disabled={busy||!count} onClick={scan}><RefreshCw/>Refresh index</button></div>
    <label className="dr-search"><Search/><input autoFocus type="search" placeholder="Search a scene, action or #number" maxLength={140} value={q} onChange={e=>setQ(e.target.value)}/></label>
    {visual&&<label className="dr-field"><input type="checkbox" checked={useVisual} onChange={e=>setVisual(e.target.checked)}/>Include visual matches and suggest camera times</label>}
    {shot&&<p>{editable?"Select a replacement for "+shot.name+". Only this draft changes.":"Select a recording to favour it in future edits. This film stays unchanged."}</p>}
    {problem?<p role="alert">{problem}</p>:rows===null?<p>Finding shots…</p>:!rows.length?<p>No matches. Try fewer words.</p>:null}
    <div className="dr-grid">{rows?.map(r=><button title={r.description} key={r.asset} disabled={busy||!shot||r.asset===shot.asset} onClick={()=>select(r)}>
      <img src={r.image} alt="" loading="lazy"/><small>#{r.num} · {r.match?r.match+" "+fmt(r.camera||0):r.seconds+"s"}</small><span>{r.description}</span>
    </button>)}</div>
  </Dialog>;
}

function Player({reel,cut,frame,setFrame,player,playing,setPlaying}:{reel:Reel;cut:Cut;frame:number;setFrame:(v:number)=>void;player:React.RefObject<HTMLMediaElement|null>;playing:boolean;setPlaying:(v:boolean)=>void}){
  const [showBase,setShowBase]=useState(false);
  const finished=cut.premiere?.graded?cut.premiere.verification?.file:undefined;
  const source=(showBase?undefined:finished)||cut.file||reel.music_url, offset=cut.file?0:reel.offset||0;
  const shot=cut.shots.find(s=>frame<s.end)??cut.shots.at(-1)!;
  useEffect(()=>{
    const media=player.current!;
    let raf=0;
    function tick(){
      const n=Math.floor((media.currentTime-offset)*30+.0001);
      if(n>=reel.frames){media.pause();setPlaying(false);setFrame(reel.frames-1);return}
      if(n>=0)setFrame(n);
      if(!media.paused)raf=requestAnimationFrame(tick)
    }
    const start=()=>{cancelAnimationFrame(raf);raf=requestAnimationFrame(tick)};
    const pause=()=>{cancelAnimationFrame(raf);setPlaying(false)};
    media.addEventListener("play",start);media.addEventListener("pause",pause);
    return()=>{cancelAnimationFrame(raf);media.removeEventListener("play",start);media.removeEventListener("pause",pause);media.pause()};
  },[source,offset,reel.frames,player,setFrame,setPlaying]);
  function toggle(){
    const m=player.current!;
    if(!m.paused){m.pause();return}
    const n=frame>=reel.frames-1?0:frame;
    m.currentTime=offset+n/30;setPlaying(true);
    m.play().catch(()=>{setPlaying(false);toast.error("Could not play this media.")});
  }
  const props={src:source,preload:"metadata",onLoadedMetadata:(e:React.SyntheticEvent<HTMLMediaElement>)=>{
    const m=e.currentTarget;
    m.currentTime=offset+frame/30;
    if(playing)m.play().catch(()=>setPlaying(false));
  },onError:()=>{setPlaying(false);toast.error("Media unavailable. Check that the file is still on this PC.")}};
  return <div className="dr-screen">
    <div className="dr-picture">
      {finished&&<div className="dr-ab" aria-label="Color comparison">
        <button aria-pressed={showBase} onClick={()=>setShowBase(true)}>Studio base</button>
        <button aria-pressed={!showBase} onClick={()=>setShowBase(false)}>Lumetri</button>
      </div>}
      {cut.file?<video ref={el=>{player.current=el}} key={source} playsInline poster={cut.poster} {...props}/>:
      <><img alt={shot.description} src={shot.image} style={{objectFit:shot.wide?"contain":"cover"}}/><audio key={source} ref={el=>{player.current=el}} {...props}/><span className="dr-badge">Storyboard</span></>}
      <button aria-label={playing?"Pause":"Play"} onClick={toggle} className={"dr-toggle"+(playing?" is-playing":"")}>
        <span>{playing?<Pause fill="currentColor"/>:<Play fill="currentColor"/>}</span>
      </button>
    </div>
    <div className="dr-transport">
      <button onClick={toggle} aria-label={playing?"Pause film":"Play film"}>{playing?<Pause/>:<Play/>}</button>
      <input type="range" min={0} max={reel.frames-1} value={frame} aria-label="Playhead" onChange={e=>{
        const n=+e.target.value;setFrame(n);if(player.current)player.current.currentTime=offset+n/30
      }}/>
      <small>{(frame/30).toFixed(2)} / {fmt(reel.frames/30)}</small>
      {cut.file&&<button onClick={()=>{const v=player.current as HTMLVideoElement;v.controls=true;v.onfullscreenchange=()=>{if(!document.fullscreenElement)v.controls=false};v.requestFullscreen().catch(()=>{v.controls=false})}} aria-label="Fullscreen"><Film/></button>}
    </div>
  </div>
}

export function Director(){
  const [index,setIndex]=useState<Index>();
  const [reel,setReel]=useState<Reel>();
  const [selected,setSelected]=useState(0);
  const [frame,setFrame]=useState(0);
  const [playing,setPlaying]=useState(false);
  const [busy,setBusy]=useState(false);
  const [problem,setProblem]=useState("");
  const [modal,setModal]=useState("");
  const [details,setDetails]=useState("");
  const player=useRef<HTMLMediaElement|null>(null);
  const strip=useRef<HTMLDivElement>(null);
  const jobs=useStore(s=>s.jobs),events=useStore(s=>s.events),track=useStore(s=>s.track),tick=useStore(s=>s.tick);
  const cut=reel?.cuts[selected];
  const i=cut?.shots.findIndex(s=>frame<s.end)??0,shot=cut?.shots[i];
  const pref=index?.profile;
  const vote=pref&&shot?pref.votes[shot.asset]:0;
  const active=Object.values(jobs).find(j=>j.result?.director===reel?.id&&j.result?.style===cut?.style&&pending.includes(j.status));
  const pause=()=>{player.current?.pause();setPlaying(false)};
  function open(name:string){pause();setModal(name)}
  function load(r:Reel,profile=index?.profile,direction?:string){
    pause();setFrame(0);setReel(r);setDetails("");setModal("");setProblem("");
    const previous=direction||localStorage.getItem("freeframe.cut."+r.id);
    const saved=r.cuts.findIndex(c=>c.key===previous);
    const preferred=r.readonly?0:r.cuts.findIndex(c=>c.style===profile?.style);
    setSelected(saved<0?Math.max(0,preferred):saved);
    localStorage.setItem("freeframe.reel",r.id);
  }
  async function refresh(){
    try{
      const x=await director.index();setIndex(x);
      const [,requested,direction]=location.hash.slice(2).split("/");
      const entry=x.projects.find(p=>p.id===requested)??x.projects.find(p=>p.id===localStorage.getItem("freeframe.reel"))??x.projects.find(p=>p.readonly)??x.projects[0];
      if(entry)load(await director.read(entry.id),x.profile,entry.id===requested?direction:undefined);
    }catch(e){setProblem(error(e))}
  }
  useEffect(()=>{refresh()},[]);
  useEffect(()=>{
    if(!tick)return;
    director.index().then(setIndex).catch(()=>{});
    if(reel&&!reel.readonly)director.read(reel.id).then(r=>setReel(current=>{
      if(current?.id!==r.id||current.cuts.some((c,k)=>c.revision>r.cuts[k].revision))return current;
      return r;
    })).catch(()=>{});
  },[tick]);
  useEffect(()=>{
    const row=strip.current,el=row?.children[i] as HTMLElement|undefined;
    if(!row||!el)return;
    const x=el.getBoundingClientRect(),view=row.getBoundingClientRect();
    if(x.left<view.left||x.right>view.right)row.scrollLeft+=x.left-view.left-(view.width-x.width)/2;
  },[i,cut?.key,reel?.id]);
  async function act(fn:()=>Promise<void>){
    if(busy)return;
    setBusy(true);
    try{await fn()}catch(e){toast.error(error(e))}finally{setBusy(false)}
  }
  function feedback(action:string,subject:string,other?:string){
    pause();
    act(async()=>{
      const profile=await director.vote(action,subject,other);setIndex(x=>x&&({...x,profile}));
      setModal("");toast.success(action==="undo"?"Last choice undone":"Saved for future travel edits");
    });
  }
  function change(c:Clip,camera?:number){
    if(!cut||!reel||!shot)return;
    if(reel.readonly){feedback("keep",c.asset);return}
    pause();
    act(async()=>{
      const next=await director.change(reel.id,cut,i,c.asset,camera??c.camera);
      setReel(next);setModal("");setFrame(shot.cue);
      if(player.current&&!cut.file)player.current.currentTime=(reel.offset||0)+shot.cue/30;
      toast.success(c.asset===shot.asset?"Action timing saved":"Shot changed in this draft");
    });
  }
  function roll(end:number){
    if(!reel||!cut||!shot)return;
    pause();
    act(async()=>{
      const r=await director.trim(reel.id,cut,i,end);
      setReel(r);setDetails("");seek(shot);
      toast.success("Cut moved. Both action cues stayed in sync.");
    });
  }
  function restore(source:number){
    if(!reel||!cut)return;
    pause();
    act(async()=>{
      const r=await director.restore(reel.id,cut,source);
      setReel(r);setDetails("");setFrame(0);
      if(player.current&&!cut.file)player.current.currentTime=reel.offset||0;
      toast.success("Revision "+(source+1)+" restored as a new draft");
    });
  }
  function switchCut(j:number){
    if(busy||j===selected||!reel||!reel.cuts[j])return;
    localStorage.setItem("freeframe.cut."+reel.id,reel.cuts[j].key);
    setSelected(j);setDetails("");
  }
  function seek(s:Shot,position=s.cue){
    pause();setFrame(position);
    // Seek just inside the frame. Browser timestamp truncation can otherwise show the outgoing picture.
    if(player.current)player.current.currentTime=(cut?.file?0:reel?.offset||0)+position/30+(cut?.file&&cut.grid?.times?0.002:0);
  }
  useEffect(()=>{
    const key=(e:KeyboardEvent)=>{
      if(modal||e.altKey||e.ctrlKey||e.metaKey||(e.target as HTMLElement)?.closest("input,textarea,select,dialog"))return;
      if(/^[1-4]$/.test(e.key))switchCut(+e.key-1);
    };
    window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key)
  },[selected,modal,reel,busy]);
  const panel=(key:string)=>{pause();setDetails(details===key?"":key)};
  return <div className="dr"><div className="dr-content">
    <div className="dr-row dr-heading"><div className="dr-row"><Clapperboard/><h1>Director</h1>
      {index&&index.projects.length>0&&<label className="dr-pick"><FolderOpen/><select aria-label="Reel" value={reel?.id||""} disabled={busy}
        onChange={e=>{const id=e.target.value;pause();act(async()=>load(await director.read(id)))}}>
        {index.projects.map(p=><option key={p.id} value={p.id}>{p.title}{p.readonly?" · Review":""}</option>)}
      </select><ChevronDown/></label>}</div>
      <div className="dr-row">
        <button className="dr-minor" onClick={()=>open("library")} disabled={!index}><Images/>Library {index?.count}</button>
        <button className="dr-primary" onClick={()=>open("new")} disabled={!index?.ready||busy}><Plus/>New reel</button>
      </div>
    </div>
    {problem?<div className="dr-empty">{problem}<button onClick={refresh}>Retry</button></div>:!index?<div className="dr-empty"><LoaderCircle className="animate-spin"/>Opening Studio…</div>:
    reel&&cut&&shot?<div className="dr-layout">
      <Player key={reel.id} {...{reel,cut,frame,setFrame,player,playing,setPlaying}}/>
      <div className="dr-desk">
        <div className="dr-row dr-meta"><span>{reel.readonly?"Screening room":cut.file?"Rendered cut":"Draft storyboard"}</span><small>9∶16 · 30 fps · {fmt(reel.frames/30)}</small></div>
        <h2>{reel.title}</h2>
        <div className="dr-versions">{reel.cuts.map((c,j)=><button className="press" key={c.key} onClick={()=>switchCut(j)} aria-pressed={selected===j} disabled={busy}>
          <img alt="" src={c.shots[0].image}/><span>{reel.readonly?c.key:c.title}<small>{c.shots.length===1?"1 shot":c.shots.length+" shots"}</small></span>
        </button>)}</div>
        <div className="dr-caption"><h3>{cut.title}</h3><p>{cut.idea}</p></div>
        {cut.creative&&<div className="dr-run" aria-label="Editing passes">
          {cut.sequence_report&&<p><b>Story</b> {cut.sequence_report.summary}</p>}
          {cut.creative.moments&&<p><b>Timing</b> {cut.moment_report?.summary||"Use Refine cut to check the current draft."}</p>}
          {!!cut.moment_report?.unavailable&&<p role="alert">Inspect unchecked shots before export.</p>}
          {cut.creative.pacing&&<p><b>Pacing</b> {cut.pacing_report?.summary||"Use Refine cut to review motion and adjust shot lengths."}</p>}
          {!!cut.pacing_report?.unavailable&&<p role="alert">Some camera movements could not be checked. Inspect those shots before export.</p>}
          {cut.creative.continuity&&<p><b>Colour</b> {cut.qa?.continuity_report?.summary||"Checked on export. Previews keep the original colour."}</p>}
          {cut.creative.soundscape&&<p><b>Soundscape</b> {cut.qa?.soundscape_report?
            cut.qa.soundscape_report.stems.join(" · ")+" · "+cut.qa.soundscape_report.lufs+" LUFS":
            "The preview track guides timing. Reviewed camera sound replaces it on export."}</p>}
          {cut.creative.independent_cuts&&<p><b>Revisions</b> {cut.qa?.independent_cuts?"Independent shot starts verified.":"Each shot will have an independent start."}</p>}
        </div>}
        {cut.grid&&<div className="dr-beats">
          <b>{cut.shots.length} beats · {cut.grid.bpm} BPM</b>
          <span>{cut.qa?.beat_sync?cut.qa.beat_sync.cuts+" cuts verified within "+cut.qa.beat_sync.worst_ms+" ms":"One shot per beat"}</span>
          <button className="dr-link" onClick={()=>seek(shot,shot.start)}>Beat {i+1} · Frame {shot.start}</button>
        </div>}
        {!reel.readonly&&<p className="dr-music"><Music2/>{reel.music?.split("/").at(-1)} · {fmt(reel.offset||0)} · Revision {cut.revision+1}{reel.field?" · Field sounds on":""}</p>}
        <div className="dr-row dr-actions">
          {cut.file?<a className="dr-primary" href={cut.premiere?.graded&&cut.premiere.verification?cut.premiere.verification.file:cut.file} download><Download/>{cut.premiere?.graded&&cut.premiere.verification?"Save graded MP4":"Save MP4"}</a>:<button className="dr-primary" disabled={busy||!!active} onClick={()=>act(async()=>{track(await director.render(reel.id,cut))})}><Film/>{active?"Working…":"Render & check"}</button>}
          {!reel.readonly&&!cut.premiere&&<button className="dr-minor" disabled={busy||!!active} onClick={()=>{pause();act(async()=>{track(await director.premiere(reel.id,cut,"premiere"))})}}>
            <Clapperboard/>Send to Premiere</button>}
          {cut.premiere&&<button className="dr-minor" onClick={()=>panel("premiere")}><ShieldCheck/>Premiere files<ChevronDown/></button>}
          {reel.smart&&!reel.readonly&&<button className="dr-minor" disabled={busy||!!active} onClick={()=>panel("refine")}><Focus/>Refine cut<ChevronDown/></button>}
          {!reel.readonly&&(cut.resolve?<button className="dr-minor" onClick={()=>panel("resolve")}><FolderOpen/>Resolve files<ChevronDown/></button>:
            <button className="dr-link" disabled={busy||!!active} onClick={()=>panel("resolve")}><FolderOpen/>Resolve</button>)}
          {cut.style&&<button className="dr-minor" onClick={()=>feedback("style",cut.style!)} disabled={busy||pref?.style===cut.style}>
            {pref?.style===cut.style?<><Check/>Default direction</>:<><Heart/>Make default</>}</button>}
          {cut.qa&&<button className="dr-link" onClick={()=>panel("qa")}><ShieldCheck/>Checks<ChevronDown/></button>}
          {!!cut.exports.length&&<button className="dr-link" onClick={()=>panel("exports")}>Exports ({cut.exports.length})</button>}
          {!!cut.history?.length&&<button className="dr-link" onClick={()=>panel("history")}><Undo2/>History</button>}
        </div>
        {active&&<p role="status">{lastLog(events[active.id])||active.title}</p>}
        {details==="refine"&&<div className="dr-box dr-guide">
          <b>{cut.shots.length===1?"Check this shot in motion":"Check all "+cut.shots.length+" shots in motion"}</b>
          {cut.creative?.moments&&<p>Check automatic cues against the camera timestamps. Reviewed and pinned moments stay in place.</p>}
          {cut.creative?.pacing&&<p>{cut.pacing_report?"This draft has already been checked. Restore an earlier draft or edit a shot before checking again.":cut.creative.pacing==="anticipate"?"Look for an approach before an action and give it more time.":"Stay on a turn, a movement settling or a quiet view."}</p>}
          <p>Search around each camera cue and suggest new timing. Shots without finishing settings also get a first color and motion pass. Saves a new revision and keeps the current cut in History.</p>
          <button className="dr-primary" disabled={busy||!!active||!!cut.pacing_report} onClick={()=>{pause();act(async()=>{
            const updated=await director.refine(reel.id,cut); setReel(updated);setDetails("");toast.success("Motion review saved as a new draft");
          })}}>{busy?"Checking camera footage…":"Analyze and save a new draft"}</button>
        </div>}
        {!reel.readonly&&!cut.premiere&&!active&&<p className="dr-foot">Open Premiere with its bridge connected. Sending creates a separate project for this revision.</p>}
        {cut.premiere&&<div className="dr-row dr-delivery">
          {cut.premiere.verification?<a className="dr-link" href={cut.premiere.graded?cut.file:cut.premiere.verification.file} download><Download/>{cut.premiere.graded?"Save Studio base":"Save Premiere MP4"}</a>:<span>Timeline and recovery copy saved</span>}
          <button className="dr-link" disabled={busy||!!active} title="Open this sequence in Premiere before exporting" onClick={()=>{pause();act(async()=>{track(await director.premiere(reel.id,cut,"verify"))})}}><Film/>{cut.premiere.verification?"Recheck Adobe export":"Export & verify in Premiere"}</button>
        </div>}
        {details==="premiere"&&cut.premiere&&<PremiereFiles record={cut.premiere}/>}
        {details==="resolve"&&(cut.resolve?<ResolvePanel files={cut.resolve}/>:<div className="dr-box">
          <b>Grade separately in DaVinci Resolve</b>
          <p>Create 10-bit ProRes 422 HQ camera selects, a local XML timeline and separate stereo audio. The original color profiles are preserved. Allow extra disk space for grading media.</p>
          {cut.shots.some(s=>s.interpolated)?<p>Replace interpolated shots with 48 fps or faster originals first.</p>:
            <button className="dr-minor" disabled={busy||!!active} onClick={()=>{pause();act(async()=>{track(await director.resolve(reel.id,cut))})}}>Build Resolve package</button>}
        </div>)}
        {details==="history"&&!!cut.history?.length&&<div className="dr-box">
          <b>Earlier drafts</b>
          <p>Restoring makes a new revision. Your current edit and every Premiere project stay available.</p>
          <div className="dr-row dr-actions">{cut.history.map(v=><button key={v} disabled={busy} className="dr-minor" onClick={()=>restore(v)}>Restore revision {v+1}</button>)}</div>
        </div>}
        {details==="qa"&&cut.qa&&<div className="dr-box"><b>{cut.qa.frames} frames · {cut.qa.windows} audio checks · {cut.qa.lag} ms max lag</b>
          {cut.qa.checks?.filter(x=>x.check==="loudness").map(x=><p key={x.check}>{x.msg}</p>)}
          {cut.qa.notes.map((n,k)=><p key={k}>{n}</p>)}<a className="dr-link" href={cut.qa.report} download>Save report</a></div>}
        {details==="exports"&&<div className="dr-box">{cut.exports.map(x=><div key={x.key}><a href={x.file} download className="dr-link"><Download/>Revision {x.revision+1} · {new Date(x.created*1000).toLocaleString()}</a>
          {x.premiere&&<details><summary>Premiere files</summary><PremiereFiles record={x.premiere}/></details>}
          {x.resolve&&<details><summary>Resolve files</summary><ResolvePanel files={x.resolve}/></details>}</div>)}</div>}
        <div className="dr-row dr-line"><b>Timeline</b><small>Shot {i+1} of {cut.shots.length} · {fmt(shot.start/30)} – {fmt(shot.end/30)}</small></div>
        <div className="dr-strip" ref={strip}>{cut.shots.map((s,j)=><button key={j} title={s.name} aria-label={"Jump to "+s.name} aria-pressed={i===j}
          style={{flexGrow:Math.sqrt(s.end-s.start)}} onClick={()=>seek(s,cut.grid?s.start:s.cue)}><img alt="" src={s.image}/>{cut.grid&&<span>{j+1}</span>}</button>)}</div>
        <div className="dr-row dr-shot"><h3>{shot.name} <small>#{shot.num}</small></h3>
          <button className="dr-link" onClick={()=>seek(shot)}><SkipForward/>Cue {fmt(shot.cue/30)}</button></div>
        <p>{shot.description}</p>
        {cut.sequence_report?.shots[i]&&<p className="dr-foot">{cut.sequence_report.shots[i].reason}</p>}
        {cut.moment_report?.shots[i]&&<p className="dr-foot">{cut.moment_report.shots[i].reason}</p>}
        {cut.pacing_report?.shots[i]&&<p className="dr-foot">{cut.pacing_report.shots[i].reason}</p>}
        {cut.qa?.continuity_report?.shots[i]?.reason&&<p className="dr-foot">{cut.qa.continuity_report.shots[i].reason}</p>}
        {shot.evidence&&<div className="dr-proof"><Focus size={15}/><span>{shot.evidence.method} · {fmt(shot.evidence.checked_at)}
          {shot.evidence.terms?.length?" · "+shot.evidence.terms.slice(0,4).join(", "):shot.evidence.method==="Reviewed in motion"?"":" · Scene similarity"}
          {shot.evidence.motion?.tracked?" · Movement tracked":""}</span></div>}
        {!reel.readonly&&<div className="dr-timing" key={cut.key+":"+i+":"+cut.revision}>
          <small>{shot.framing?.panels?"Three views":shot.wide&&!shot.framing?.center?"Wide frame":"Full height"} · {shot.finish&&shot.finish.motion!=="steady"?"Speed ramp":Math.round((shot.speed||1)*100)+"% speed"}{shot.interpolated?" · Interpolated":""}{shot.finish?" · "+shot.finish.color:""}</small>
          {!cut.grid&&i<cut.shots.length-1&&<label>End frame <input aria-label="End frame" type="number" step="1" disabled={busy}
            min={Math.max(shot.start+12,shot.cue+1)} max={Math.min(cut.shots[i+1].end-12,cut.shots[i+1].cue)} defaultValue={shot.end}
            onBlur={e=>{const input=e.currentTarget,n=+input.value;input.value=String(shot.end);if(n!==shot.end&&Number.isInteger(n)&&n>=+input.min&&n<=+input.max)roll(n);else if(n!==shot.end)toast.error("Keep both action cues inside their shots.")}}
            onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur()}}/></label>}
          <label>Source cue <input aria-label="Source cue in seconds" type="number" step="any" min={shot.minimum} max={shot.maximum} defaultValue={shot.camera}
            onBlur={e=>{if(e.target.value&&e.target.validity.valid&&+e.target.value!==shot.camera)change(shot,+e.target.value);else e.target.value=String(shot.camera)}} onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur()}}/>s</label>
        </div>}
        <div className="dr-row dr-tools">
          {!reel.readonly&&<button className="dr-link" disabled={busy} onClick={()=>open("motion")}><Play/>Preview shot</button>}
          {!reel.readonly&&<button className="dr-minor" disabled={busy} onClick={()=>open("moments")}><Focus/>Find moment</button>}
          {!reel.readonly&&<button className="dr-minor" disabled={busy} onClick={()=>open("finish")}><SlidersHorizontal/>Finish shot</button>}
          <button className="dr-minor" onClick={()=>panel("alts")}><ArrowLeftRight/>{reel.readonly?"Alternatives":"Swap shot"}</button>
          <button className="dr-link" aria-pressed={vote===1} disabled={busy} onClick={()=>feedback("keep",shot.asset)}><Heart/>Favour</button>
          <button className="dr-link" aria-pressed={vote===-1} disabled={busy} onClick={()=>feedback("avoid",shot.asset)}><X/>Avoid</button>
          {pref?.last&&<button className="dr-link" disabled={busy} onClick={()=>feedback("undo",String(pref.last))}><Undo2/>Undo preference</button>}
        </div>
        {details==="alts"&&<div className="dr-box"><p>{reel.readonly?"Choose a preview to favour it and avoid this recording in future plans. Your film stays unchanged.":"Choose another recording for this shot. Your other cuts and preferences stay unchanged."}</p>
          <div className="dr-grid">{shot.alternatives?.map(a=><button key={a.asset} title={a.description} disabled={busy}
            onClick={()=>reel.readonly?feedback("replace",shot.asset,a.asset):change(a,a.camera)}>
            <img alt="" src={a.image}/><small>#{a.num}</small><span>{a.description}</span>
          </button>)}</div>
          <button className="dr-link" onClick={()=>open("library")}><Search/>Search all recordings</button>
        </div>}
        <p className="dr-foot">Favour and Avoid guide future plans. {reel.readonly?"Switch versions with 1–4.":"Preview a shot to check movement and framing. Render to watch the full film."}</p>
      </div>
    </div>:<div className="dr-empty"><Clapperboard/><h2>Start with a soundtrack</h2>
      <p>{index.ready?"Choose New reel to plan three edits from your library.":"Refresh the visual index in Library before creating a reel."}</p></div>}
    {modal==="motion"&&reel&&cut&&shot&&<MotionPreview id={reel.id} cut={cut} index={i} close={()=>setModal("")}/>}
    {modal==="moments"&&reel&&cut&&shot&&<Dialog title="Find a moment" close={()=>setModal("")}>
      <MomentPicker id={reel.id} cut={cut} index={i} busy={busy} apply={at=>change(shot,at)}/>
    </Dialog>}
    {modal==="finish"&&reel&&cut&&shot&&<Dialog title="Finish shot" close={()=>setModal("")}>
      <FinishControls shot={shot} busy={busy} first={i===0} field={!!reel.field} apply={(v,whole)=>act(async()=>{
        const updated=await director.finish(reel.id,cut,i,v,whole);
        setReel(updated);setModal("");setDetails("");setFrame(shot.cue);
        if(player.current&&!cut.file)player.current.currentTime=(reel.offset||0)+shot.cue/30;
        toast.success("Finishing settings saved");
      })}/>
    </Dialog>}
    {modal==="new"&&index&&<NewReel index={index} initial={reel?.readonly?undefined:reel} close={()=>setModal("")} done={r=>{load(r);director.index().then(setIndex).catch(()=>{})}}/>}
    {modal==="library"&&index&&<Library close={()=>setModal("")} shot={shot} select={change} editable={!reel?.readonly} count={index.count} busy={busy} visual={index.visual}
      scan={()=>act(async()=>{track(await director.scan());setModal("")})}/>}
  </div></div>
}
