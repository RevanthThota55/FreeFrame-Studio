import { useEffect, useState } from "react";
import { LoaderCircle, Check } from "lucide-react";
import { director, type Cut, type Peaks } from "../directorApi";

export function MomentPicker({id,cut,index,busy,apply}:{id:string;cut:Cut;index:number;busy:boolean;apply:(time:number)=>void}) {
  const shot=cut.shots[index];
  const [data,setData]=useState<Peaks>();
  const [selected,setSelected]=useState(0);
  const [problem,setProblem]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    director.moments(id,cut,index,controller.signal).then(v=>{
      if(!controller.signal.aborted)setData(v);
    }).catch(e=>{if(!controller.signal.aborted)setProblem(e.message)});
    return ()=>controller.abort();
  },[id,cut,index]);
  const choice=data?.choices[selected];
  return <div className="dr-moments">
    <div><b>{shot.name} · #{shot.num}</b><p>Current camera time {shot.camera?.toFixed(3)}s · Music cue {(shot.cue/30).toFixed(2)}s</p></div>
    {problem?<p role="alert">{problem}</p>:!data||!choice?<p role="status"><LoaderCircle className="animate-spin"/>Checking movement in the camera original…</p>:<>
      <div className="dr-peaks">
        {data.choices.map((v,i)=><button key={v.at} onClick={()=>setSelected(i)} aria-pressed={selected===i}>
          <img src={v.image} alt={"Camera frame at "+v.at.toFixed(3)+" seconds"}/>
          <b>{v.at.toFixed(3)}s</b><small>{!v.tracked?"Check motion":i===0?"Suggested":"Alternate"}</small>
        </button>)}
      </div>
      <div><b>{choice.kind}</b><p>{choice.tracked?Math.round(choice.stability*100)+" / 100 steadiness":"Too few tracking points to judge steadiness"} · {choice.clipped.toFixed(1)}% near white</p></div>
      <p>Reviewed {data.samples} frames from {data.start.toFixed(2)}s to {data.end.toFixed(2)}s. Choosing a frame keeps your cut and music cue in place. Preview the motion after applying.</p>
      <button className="dr-primary" disabled={busy||Math.abs(choice.at-(shot.camera||0))<.00001} onClick={()=>apply(choice.at)}><Check/>Use {choice.at.toFixed(3)}s</button>
    </>}
  </div>
}
