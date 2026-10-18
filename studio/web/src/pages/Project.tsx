import clsx from "clsx";
import { ArrowLeft, Check, Eye, Film, Megaphone, Pause, Play, Rocket, Scissors, Type, Undo2, Wand2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { api, type Plan, type Project as P, type Transcript } from "../api";
import { cutRange, inSegs, keepRange, outToSrc, tc } from "../lib";
import { useStore } from "../store";
import { Button, Empty, LangChip, Segmented, Spinner } from "../ui";
import { Inspector } from "./Inspector";
import { PrepDialog } from "./Home";

type Mode = "source" | "render";

export function Project({ id }: { id: string }) {
  const go = useStore((s) => s.go);
  const tick = useStore((s) => s.tick);
  const track = useStore((s) => s.track);
  const jobs = useStore((s) => s.jobs);

  const [project, setProject] = useState<P | null>(null);
  const [tr, setTr] = useState<Transcript | null>(null);
  const [planName, setPlanName] = useState<string>("");
  const [plan, setPlanState] = useState<Plan | null>(null);
  const [output, setOutput] = useState<{ url: string; v: number } | null>(null);
  const [saveState, setSaveState] = useState<"saved" | "dirty" | "saving">("saved");
  const [mode, setMode] = useState<Mode>("source");
  const [prepOpen, setPrepOpen] = useState(false);
  const history = useRef<Plan[]>([]);
  const dirty = useRef(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [skipCuts, setSkipCuts] = useState(true);

  // ---- loading
  const loadPlan = useCallback(async (name: string) => {
    const r = await api.plan(id, name);
    setPlanState(r.plan);
    setOutput(r.output ? { url: r.output, v: r.output_mtime ?? 0 } : null);
    dirty.current = false;
    setSaveState("saved");
  }, [id]);

  useEffect(() => {
    api.project(id).then((p) => {
      setProject(p);
      if (!p.prepped) return;
      api.transcript(id).then(setTr);
      const name = p.plans.includes(planName) ? planName : (p.plans.find((x) => x === "edit_reel") ?? p.plans[0]);
      if (name) { setPlanName(name); if (!dirty.current) loadPlan(name); }
    }).catch(() => toast.error("Project not found"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, tick]);

  // ---- editing with undo + autosave
  const setPlan = useCallback((fn: (p: Plan) => Plan) => {
    setPlanState((p) => {
      if (!p) return p;
      history.current = [...history.current.slice(-49), p];
      dirty.current = true;
      setSaveState("dirty");
      return fn(structuredClone(p));
    });
  }, []);
  const undo = useCallback(() => {
    const prev = history.current.pop();
    if (prev) { dirty.current = true; setSaveState("dirty"); setPlanState(prev); }
  }, []);
  useEffect(() => {
    if (!plan || saveState !== "dirty") return;
    const t = setTimeout(async () => {
      setSaveState("saving");
      try { await api.savePlan(id, planName, plan); dirty.current = false; setSaveState("saved"); }
      catch (e) { toast.error("Save failed", { description: String(e) }); setSaveState("dirty"); }
    }, 500);
    return () => clearTimeout(t);
  }, [plan, saveState, id, planName]);

  // ---- playback loop: playhead + "play the edit" (skip what's cut)
  useEffect(() => {
    let raf = 0;
    const loop = () => {
      const v = videoRef.current;
      if (v) {
        if (mode === "source" && skipCuts && plan && !v.paused && plan.segments.length) {
          const t = v.currentTime;
          if (!inSegs(t, plan.segments)) {
            const next = plan.segments.find((s) => s.s > t);
            if (next) v.currentTime = next.s; else v.pause();
          }
        }
        setTime(v.currentTime);
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [mode, skipCuts, plan]);

  const seek = (t: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, t);
    setTime(v.currentTime);
  };
  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      if (mode === "source" && skipCuts && plan && !inSegs(v.currentTime, plan.segments)) {
        const next = plan.segments.find((s) => s.s > v.currentTime) ?? plan.segments[0];
        if (next) v.currentTime = next.s;
      }
      v.play();
    } else v.pause();
  }, [mode, skipCuts, plan]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.code === "Space") { e.preventDefault(); togglePlay(); }
      if ((e.ctrlKey || e.metaKey) && e.key === "z") { e.preventDefault(); undo(); }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [togglePlay, undo]);

  // ---- render
  const renderJob = Object.values(jobs).find((j) => j.project === id && j.kind === "render" && (j.status === "queued" || j.status === "running"));
  const doRender = async () => {
    if (!plan) return;
    try {
      if (dirty.current) { await api.savePlan(id, planName, plan); dirty.current = false; setSaveState("saved"); }
      const job = await api.render(id, planName);
      track(job, async (j) => {
        if (j.status === "done") { await loadPlan(planName); setMode("render"); }
      });
    } catch (e) { toast.error("Render failed to start", { description: String(e) }); }
  };

  if (!project) return <div className="grid h-full place-items-center text-mute"><Spinner /></div>;

  const header = (
    <header className="flex h-16 shrink-0 items-center gap-4 border-b border-line px-5">
      <button onClick={() => go({ page: "home" })} className="press grid h-9 w-9 place-items-center rounded-xl text-dim hover:bg-white/5 hover:text-fg"><ArrowLeft size={18} /></button>
      <div className="min-w-0">
        <div className="flex items-center gap-2.5">
          <h1 className="truncate font-display text-lg font-semibold tracking-[-0.01em]">{project.id}</h1>
          <LangChip lang={project.lang} />
        </div>
        <div className="font-mono text-[11px] text-mute tnum">{project.width}×{project.height} · {tc(project.duration)}</div>
      </div>
      {project.plans.length > 0 && (
        <div className="ml-4">
          <Segmented
            id="plan"
            value={planName}
            onChange={(n) => { setPlanName(n); history.current = []; loadPlan(n); }}
            options={project.plans.map((n) => ({ value: n, label: n.replace("edit_", "").replace(/_/g, " ") }))}
          />
        </div>
      )}
      <div className="ml-auto flex items-center gap-3">
        <SaveBadge state={saveState} />
        <Button size="sm" variant="ghost" onClick={undo} disabled={!history.current.length} title="Undo (Ctrl+Z)"><Undo2 size={15} /></Button>
        <Button variant="primary" onClick={doRender} disabled={!plan || !!renderJob}>
          {renderJob ? <><Spinner /> Rendering…</> : <><Rocket size={16} /> Render</>}
        </Button>
      </div>
    </header>
  );

  if (!project.prepped) {
    return (
      <div className="flex h-full flex-col">
        {header}
        <Empty icon={<Wand2 size={20} />} title="This video hasn’t been prepped yet">
          Transcribe it and get a first cut in a minute or two.
          <div className="mt-4"><Button variant="primary" onClick={() => setPrepOpen(true)}><Wand2 size={16} /> Prep video</Button></div>
        </Empty>
        <PrepDialog project={prepOpen ? project : null} onClose={() => setPrepOpen(false)} />
      </div>
    );
  }

  const reel = plan?.format === "reel";
  return (
    <div className="flex h-full flex-col">
      {header}
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(320px,1fr)_minmax(420px,1.25fr)_380px]">
        {/* Transcript */}
        <div className="min-h-0 border-r border-line">
          {tr && plan ? <TranscriptView tr={tr} plan={plan} time={mode === "source" ? time : -1} onSeek={(t) => { setMode("source"); seek(t); }} setPlan={setPlan} projectId={id} onWordsFixed={() => api.transcript(id).then(setTr)} /> : <div className="grid h-full place-items-center"><Spinner className="text-mute" /></div>}
        </div>

        {/* Preview */}
        <div className="flex min-h-0 flex-col bg-[radial-gradient(ellipse_at_top,rgb(255_255_255/.035),transparent_60%)]">
          <div className="flex items-center justify-between px-5 pt-4">
            <Segmented
              id="mode" size="sm" value={mode} onChange={setMode}
              options={[
                { value: "source", label: <span className="flex items-center gap-1.5"><Scissors size={13} />Edit preview</span> },
                { value: "render", label: <span className="flex items-center gap-1.5"><Film size={13} />Rendered</span> },
              ]}
            />
            {mode === "source" && (
              <button onClick={() => setSkipCuts(!skipCuts)} className={clsx("press flex h-7 items-center gap-1.5 rounded-lg px-2.5 text-[12px] font-medium", skipCuts ? "bg-marigold/15 text-marigold-hi" : "text-mute hover:text-dim")}>
                <Eye size={13} /> {skipCuts ? "Skipping cuts" : "Showing all"}
              </button>
            )}
          </div>
          <div className="relative flex min-h-0 flex-1 items-center justify-center p-5">
            {mode === "render" && !output ? (
              <Empty icon={<Film size={20} />} title="Not rendered yet">Hit Render, it takes seconds on your GPU.</Empty>
            ) : (
              <div className={clsx("relative max-h-full overflow-hidden rounded-2xl bg-black shadow-[0_0_0_1px_var(--color-line),0_30px_80px_-30px_rgb(0_0_0/.9)]", mode === "render" && reel ? "aspect-[9/16] h-full" : "aspect-video w-full")}>
                <video
                  key={mode === "render" ? `${output?.url}?v=${output?.v}` : project.source}
                  ref={videoRef}
                  src={mode === "render" ? `${output?.url}?v=${output?.v}` : project.source}
                  className="absolute inset-0 h-full w-full object-contain"
                  onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
                  onClick={togglePlay}
                  playsInline
                />
                {mode === "source" && reel && <ReelGuide />}
                {mode === "source" && plan && <OverlayPreview plan={plan} time={time} />}
              </div>
            )}
          </div>
          <div className="flex items-center gap-3 px-5 pb-3">
            <button onClick={togglePlay} className="press grid h-10 w-10 place-items-center rounded-full bg-fg text-ink">
              {playing ? <Pause size={17} fill="currentColor" /> : <Play size={17} fill="currentColor" className="translate-x-px" />}
            </button>
            <div className="font-mono text-[13px] text-dim tnum">{tc(time)} <span className="text-mute">/ {tc(mode === "render" ? (videoRef.current?.duration ?? 0) : project.duration)}</span></div>
            <div className="ml-auto text-[12px] text-mute">Space to play · click a word to jump</div>
          </div>
          {mode === "source" && plan && tr && <Timeline duration={project.duration} plan={plan} tr={tr} time={time} onSeek={seek} />}
        </div>

        {/* Inspector */}
        <div className="min-h-0 border-l border-line bg-base/60">
          {plan ? <Inspector projectId={id} plan={plan} setPlan={setPlan} sourceDuration={project.duration} onSeek={(t) => { setMode("source"); seek(t); }} /> : null}
        </div>
      </div>
    </div>
  );
}

function SaveBadge({ state }: { state: "saved" | "dirty" | "saving" }) {
  return (
    <span className="flex items-center gap-1.5 text-[12px] text-mute">
      {state === "saved" ? <><Check size={13} className="text-peacock" /> Saved</> : state === "saving" ? <><Spinner className="h-3 w-3" /> Saving</> : <span className="pulse-dot">Unsaved</span>}
    </span>
  );
}

/** 9:16 safe-frame guide over the 16:9 source when cutting a reel. */
function ReelGuide() {
  // 9:16 window inside a 16:9 frame is 31.64% of its width.
  return (
    <div className="pointer-events-none absolute inset-0">
      <div className="absolute inset-y-0 left-0 w-[34.18%] bg-black/60" />
      <div className="absolute inset-y-0 right-0 w-[34.18%] bg-black/60" />
      <div className="absolute inset-y-0 left-[34.18%] w-[31.64%] shadow-[0_0_0_1.5px_rgb(255_193_69/.8)]">
        <span className="absolute top-2 left-2 rounded bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-marigold-hi">9:16</span>
      </div>
    </div>
  );
}

/** Approximate on-video preview of hook / callout overlays while scrubbing the source. */
function OverlayPreview({ plan, time }: { plan: Plan; time: number }) {
  const total = plan.segments.reduce((a, s) => a + s.e - s.s, 0);
  const active = (plan.overlays ?? []).filter((o) => {
    const start = o.src ?? (o.t !== undefined ? outToSrc(o.t, plan.segments, total) : -1);
    return start >= 0 && time >= start && time <= start + (o.d ?? 1.5);
  });
  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2">
      {active.map((o, i) => (
        <div key={i} className={clsx("rise rounded-xl px-4 py-2 font-display font-extrabold uppercase", o.type === "hook" ? "bg-fg text-[22px] text-ink" : o.type === "cta" ? "bg-marigold text-[18px] text-[#1a0d02]" : "bg-peacock text-[20px] text-ink")}>
          {o.text ?? o.title}
        </div>
      ))}
    </div>
  );
}

function Timeline({ duration, plan, tr, time, onSeek }: { duration: number; plan: Plan; tr: Transcript; time: number; onSeek: (t: number) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);
  const pct = (t: number) => `${(t / duration) * 100}%`;
  const total = plan.segments.reduce((a, s) => a + s.e - s.s, 0);
  const ticks = useMemo(() => {
    const step = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find((x) => duration / x <= 12) ?? 900;
    return Array.from({ length: Math.floor(duration / step) + 1 }, (_, i) => i * step);
  }, [duration]);
  const seekAt = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect();
    onSeek(Math.min(Math.max((clientX - r.left) / r.width, 0), 1) * duration);
  };
  return (
    <div className="border-t border-line px-5 pt-3 pb-4">
      <div className="mb-2 flex items-center justify-between text-[11px] font-medium uppercase tracking-[0.14em] text-mute">
        <span>Timeline</span>
        <span className="font-mono normal-case tracking-normal tnum">{plan.segments.length} cuts · {tc(total)} kept</span>
      </div>
      <div
        ref={ref}
        className="relative h-[68px] cursor-pointer touch-none select-none rounded-xl bg-white/[.025] shadow-[0_0_0_1px_var(--color-line)]"
        onPointerDown={(e) => { dragging.current = true; e.currentTarget.setPointerCapture(e.pointerId); seekAt(e.clientX); }}
        onPointerMove={(e) => dragging.current && seekAt(e.clientX)}
        onPointerUp={() => (dragging.current = false)}
      >
        {ticks.map((t) => (
          <div key={t} className="absolute top-0 h-2 w-px bg-white/15" style={{ left: pct(t) }}>
            <span className="absolute top-2 left-1 font-mono text-[9px] text-mute">{tc(t, false)}</span>
          </div>
        ))}
        {/* speech */}
        {tr.segments.map((s) => (
          <div key={s.id} className="absolute top-[26px] h-[6px] rounded-full bg-white/10" style={{ left: pct(s.s), width: pct(s.e - s.s) }} />
        ))}
        {/* kept */}
        {plan.segments.map((s, i) => (
          <div key={i} className={clsx("absolute top-[36px] h-[22px] rounded-md", s.push ? "bg-gradient-to-r from-marigold to-peacock" : "bg-marigold/85")} style={{ left: pct(s.s), width: pct(s.e - s.s) }}>
            <div className="absolute inset-0 rounded-md shadow-[inset_0_1px_0_rgb(255_255_255/.35)]" />
          </div>
        ))}
        {/* overlays */}
        {(plan.overlays ?? []).map((o, i) => {
          const t = o.src ?? (o.t !== undefined ? outToSrc(o.t, plan.segments, total) : null);
          if (t === null) return null;
          return <div key={i} title={`${o.type}: ${o.text ?? o.title ?? ""}`} className={clsx("absolute top-[14px] h-2.5 w-2.5 -translate-x-1/2 rotate-45 rounded-[3px]", o.type === "callout" ? "bg-peacock" : o.type === "cta" ? "bg-rose" : "bg-fg")} style={{ left: pct(t) }} />;
        })}
        {/* playhead: transform only */}
        <div className="pointer-events-none absolute inset-y-[-4px] left-0 w-full">
          <div className="absolute inset-y-0 w-[2px] rounded-full bg-fg shadow-[0_0_12px_rgb(255_255_255/.6)]" style={{ transform: `translateX(${(time / duration) * (ref.current?.clientWidth ?? 0)}px)` }} />
        </div>
      </div>
    </div>
  );
}

function TranscriptView({ tr, plan, time, onSeek, setPlan, projectId, onWordsFixed }: {
  tr: Transcript; plan: Plan; time: number; onSeek: (t: number) => void;
  setPlan: (fn: (p: Plan) => Plan) => void; projectId: string; onWordsFixed: () => void;
}) {
  const [sel, setSel] = useState<[number, number] | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const anchor = useRef<number | null>(null);
  const activeRef = useRef<HTMLSpanElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const active = useMemo(() => {
    if (time < 0) return -1;
    let lo = 0, hi = tr.words.length - 1, ans = -1;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (tr.words[m].s <= time) { ans = m; lo = m + 1; } else hi = m - 1; }
    return ans >= 0 && time <= tr.words[ans].e + 0.25 ? ans : -1;
  }, [time, tr.words]);

  useEffect(() => {
    const el = activeRef.current, sc = scroller.current;
    if (!el || !sc) return;
    const r = el.getBoundingClientRect(), s = sc.getBoundingClientRect();
    if (r.top < s.top + 60 || r.bottom > s.bottom - 120) sc.scrollTo({ top: sc.scrollTop + (r.top - s.top) - s.height / 3, behavior: "smooth" });
  }, [active]);

  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && setSel(null);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);

  const range = sel ? [Math.min(...sel), Math.max(...sel)] as const : null;
  const selWords = range ? tr.words.slice(range[0], range[1] + 1) : [];
  const selText = selWords.map((w) => w.w).join(" ");
  const kept = (i: number) => { const w = tr.words[i]; return inSegs((w.s + w.e) / 2, plan.segments); };

  const act = (kind: "cut" | "keep" | "hook" | "callout") => {
    if (!range) return;
    const a = tr.words[range[0]].s, b = tr.words[range[1]].e;
    if (kind === "cut") setPlan((p) => ({ ...p, segments: cutRange(p.segments, a, b) }));
    if (kind === "keep") setPlan((p) => ({ ...p, segments: keepRange(p.segments, a, b) }));
    if (kind === "hook") setPlan((p) => {
      const ov = (p.overlays ?? []).filter((o) => o.type !== "hook");
      return { ...p, overlays: [{ type: "hook", text: selText.split(" ").slice(0, 6).join(" "), t: 0, d: 2.5 }, ...ov] };
    });
    if (kind === "callout") setPlan((p) => ({ ...p, overlays: [...(p.overlays ?? []), { type: "callout", text: selWords[0].w.replace(/[.,!?]/g, "").toUpperCase(), src: selWords[0].s, d: 1.0, color: "green" }] }));
    setSel(null);
  };

  const saveWord = async (i: number, w: string) => {
    setEditing(null);
    if (!w.trim() || w === tr.words[i].w) return;
    await api.fixWords(projectId, [{ i, w }]);
    toast.success("Transcript fixed", { description: `${tr.words[i].w} → ${w}` });
    onWordsFixed();
  };

  return (
    <div className="relative flex h-full flex-col">
      <div className="flex h-12 shrink-0 items-center justify-between px-5">
        <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-mute">Transcript</span>
        <span className="text-[11px] text-mute">Shift-click to select · double-click to fix a word</span>
      </div>
      <div ref={scroller} className={clsx("min-h-0 flex-1 overflow-y-auto px-5 pb-28", tr.lang !== "en" && "leading-[2.1]")}>
        {tr.segments.map((sg) => (
          <div key={sg.id} className="group mb-4 grid grid-cols-[48px_1fr] gap-2">
            <button onClick={() => onSeek(sg.s)} className="pt-1 text-left font-mono text-[11px] text-mute tnum hover:text-marigold">{tc(sg.s, false)}</button>
            <p className="text-[15px] leading-[1.75]">
              {Array.from({ length: sg.w1 - sg.w0 }, (_, k) => sg.w0 + k).map((i) => {
                const w = tr.words[i];
                const isSel = range && i >= range[0] && i <= range[1];
                const k = kept(i);
                if (editing === i) {
                  return <input key={i} autoFocus defaultValue={w.w} onBlur={(e) => saveWord(i, e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") setEditing(null); }} className="field mx-0.5 inline-block w-[9ch] px-1.5 py-0 text-[15px]" />;
                }
                return (
                  <span
                    key={i}
                    ref={i === active ? activeRef : undefined}
                    onClick={(e) => {
                      if (e.shiftKey && anchor.current !== null) setSel([anchor.current, i]);
                      else { anchor.current = i; setSel([i, i]); onSeek(w.s); }
                    }}
                    onDoubleClick={() => setEditing(i)}
                    className={clsx(
                      "cursor-pointer rounded-[5px] px-[2px] py-[1px] transition-colors duration-100",
                      k ? "text-fg" : "text-mute/70 line-through decoration-rose/60",
                      i === active && "bg-marigold text-[#1a0d02] no-underline",
                      isSel && i !== active && "bg-indigo/35 text-fg",
                      (w.p ?? 1) < 0.5 && k && i !== active && "underline decoration-dotted decoration-marigold/70 underline-offset-4",
                    )}
                    title={(w.p ?? 1) < 0.5 ? "Low confidence — double-click to fix" : undefined}
                  >
                    {w.w}{" "}
                  </span>
                );
              })}
            </p>
          </div>
        ))}
      </div>

      {/* Selection toolbar */}
      <div className={clsx("pointer-events-none absolute inset-x-0 bottom-5 flex justify-center transition-[opacity,transform] duration-200", range ? "opacity-100" : "translate-y-2 opacity-0")} style={{ transitionTimingFunction: "var(--ease-out)" }}>
        <div className="glass pointer-events-auto flex items-center gap-1 rounded-2xl p-1.5">
          <Button size="sm" variant="soft" onClick={() => act("cut")}><Scissors size={14} /> Cut</Button>
          <Button size="sm" variant="soft" onClick={() => act("keep")}><Check size={14} /> Keep</Button>
          <Button size="sm" variant="soft" onClick={() => act("hook")} title="Use as hook title"><Type size={14} /> Hook</Button>
          <Button size="sm" variant="soft" onClick={() => act("callout")} title="Pop this word on screen"><Megaphone size={14} /> Callout</Button>
        </div>
      </div>
    </div>
  );
}

