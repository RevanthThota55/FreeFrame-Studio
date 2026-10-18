import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Check, ChevronRight, Download, FileText, FolderOpen, Search, Sparkles, SquarePen, Terminal, Wrench } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { api, studio, type JobEvent, type Output, type Session as S, type Turn } from "../api";
import { Composer, EFFORT_LABEL, MODES, useModels, type ComposerValue } from "../Composer";
import { useStore } from "../store";
import { Spinner } from "../ui";
import { Markdown } from "../Markdown";

export function Session({ id }: { id: string }) {
  const go = useStore((s) => s.go);
  const track = useStore((s) => s.track);
  const jobs = useStore((s) => s.jobs);
  const events = useStore((s) => s.events);
  const tick = useStore((s) => s.tick);
  const m = useModels();
  const [sess, setSess] = useState<S | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const feed = useRef<HTMLDivElement>(null);

  const load = useCallback(() => studio.session(id).then((s) => {
    setSess(s);
    const st = useStore.getState();
    s.turns.forEach((t) => { if ((t.status === "running" || t.status === "queued") && !st.jobs[t.job_id]) st.track({ id: t.job_id, kind: "claude", project: s.project ?? "studio", title: t.prompt.slice(0, 80), status: t.status, created: t.created, started: null, ended: null, result: null, session_id: null }); });
  }).catch(() => toast.error("Session not found")), [id]);
  useEffect(() => { load(); }, [load, tick]);

  const outputs = useMemo(() => (sess?.turns ?? []).flatMap((t) => t.outputs).reverse(), [sess]);
  useEffect(() => { if (outputs.length && (!sel || !outputs.some((o) => o.url === sel))) setSel(outputs[0].url); }, [outputs, sel]);
  const running = sess?.turns.some((t) => { const j = jobs[t.job_id]; return j ? j.status === "running" || j.status === "queued" : t.status === "running"; });
  const nEv = sess?.turns.reduce((a, t) => a + (events[t.job_id]?.length ?? 0), 0) ?? 0;
  useEffect(() => { feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" }); }, [nEv, sess?.turns.length]);

  const send = async (v: ComposerValue) => {
    setBusy(true);
    try {
      const r = await studio.send(id, { prompt: v.prompt, model: v.model, effort: v.effort });
      track(r.job, () => load());
      setSess(r.session);
    } catch (e) { toast.error("Couldn't send", { description: String(e) }); }
    finally { setBusy(false); }
  };

  if (!sess) return <div className="grid h-full place-items-center text-mute"><Spinner /></div>;
  const mode = MODES.find((x) => x.id === sess.mode);
  const current = outputs.find((o) => o.url === sel);
  const liveSteps = sess.turns.length ? (events[sess.turns[sess.turns.length - 1].job_id] ?? []).filter((e) => e.type === "claude_tool") : [];

  return (
    <div className="grid h-full grid-cols-[minmax(380px,460px)_1fr]">
      {/* Conversation */}
      <div className="flex min-h-0 flex-col border-r border-line bg-base/70">
        <div className="flex h-14 shrink-0 items-center gap-3 border-b border-line px-4">
          <button onClick={() => go({ page: "create" })} className="press grid h-8 w-8 place-items-center rounded-lg text-dim hover:bg-white/5 hover:text-fg"><ArrowLeft size={17} /></button>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[14px] font-semibold">{sess.title}</div>
            <div className="flex items-center gap-1.5 text-[11px] text-mute">{mode && <mode.icon size={11} />}{mode?.label}{sess.lang ? ` · ${sess.lang}` : ""}</div>
          </div>
          {sess.project && <button onClick={() => go({ page: "project", id: sess.project! })} className="press rounded-lg px-2.5 py-1.5 text-[12px] text-dim hover:bg-white/5 hover:text-fg">Open editor</button>}
        </div>
        <div ref={feed} className="min-h-0 flex-1 overflow-y-auto px-4 py-5">
          <div className="flex flex-col gap-5">
            {sess.turns.map((t) => <TurnView key={t.job_id} t={t} live={events[t.job_id]} status={jobs[t.job_id]?.status ?? t.status} modelName={m?.models.find((x) => x.id === t.model)?.name} onPick={setSel} />)}
          </div>
        </div>
        <div className="border-t border-line p-3">
          <Composer compact fixedMode onSubmit={send} busy={busy || running} placeholder={running ? "Claude is working… you can queue your next idea" : "Ask for changes… “shorter hook”, “use hormozi captions”, “add music”"} />
        </div>
      </div>

      {/* Stage */}
      <div className="relative flex min-h-0 flex-col overflow-hidden">
        <div className="pointer-events-none absolute inset-0 -z-0 bg-[radial-gradient(60%_50%_at_50%_0%,rgb(255_138_31/.10),transparent),radial-gradient(50%_40%_at_80%_100%,rgb(34_199_181/.08),transparent)]" />
        <div className="relative flex min-h-0 flex-1 items-center justify-center p-8">
          <AnimatePresence mode="wait">
            {current ? (
              <motion.div key={current.url} className="flex h-full w-full items-center justify-center"
                initial={{ opacity: 0, filter: "blur(6px)" }} animate={{ opacity: 1, filter: "blur(0px)" }} exit={{ opacity: 0, transition: { duration: 0.12 } }}
                transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}>
                <video src={current.url} controls autoPlay loop playsInline className="max-h-full max-w-full rounded-[22px] bg-black shadow-[0_0_0_1px_var(--color-line),0_40px_120px_-30px_rgb(0_0_0/.9)]" />
              </motion.div>
            ) : (
              <motion.div key="wait" className="w-full max-w-[420px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                <Generating running={!!running} steps={liveSteps} />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        {outputs.length > 0 && (
          <div className="relative flex shrink-0 items-center gap-3 border-t border-line px-6 py-3">
            <div className="flex min-w-0 flex-1 gap-2 overflow-x-auto [scrollbar-width:none]">
              {outputs.map((o) => (
                <button key={o.url} onClick={() => setSel(o.url)} title={o.name}
                  className={clsx("press relative h-16 w-28 shrink-0 overflow-hidden rounded-xl bg-black transition-shadow", o.url === sel ? "shadow-[0_0_0_2px_var(--color-marigold)]" : "shadow-[0_0_0_1px_var(--color-line)] opacity-70 hover:opacity-100")}>
                  <video src={`${o.url}#t=0.8`} muted preload="metadata" className="h-full w-full object-cover" />
                </button>
              ))}
            </div>
            {current && (
              <div className="flex shrink-0 items-center gap-1">
                <span className="mr-2 max-w-[220px] truncate text-[12px] text-dim">{current.name}</span>
                <a href={current.url} download className="press grid h-9 w-9 place-items-center rounded-xl text-dim hover:bg-white/5 hover:text-fg" title="Download"><Download size={16} /></a>
                <button onClick={() => api.reveal(current.url)} className="press grid h-9 w-9 place-items-center rounded-xl text-dim hover:bg-white/5 hover:text-fg" title="Show in folder"><FolderOpen size={16} /></button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/** Empty stage while Claude works: an animated frame + the latest steps, so it never looks frozen. */
function Generating({ running, steps }: { running: boolean; steps: JobEvent[] }) {
  const last = steps.slice(-4);
  return (
    <div className="text-center">
      <div className="relative mx-auto aspect-[9/16] w-[220px] overflow-hidden rounded-[24px] bg-[#0d0d13] shadow-[0_0_0_1px_var(--color-line)]">
        <div className="gen-shimmer absolute inset-0" />
        <div className="absolute inset-0 grid place-items-center">
          {running ? <Sparkles className="pulse-dot text-marigold" size={28} /> : <Check className="text-peacock" size={28} />}
        </div>
        <div className="absolute inset-x-4 bottom-4 flex flex-col gap-1.5">
          {[0.9, 0.7, 0.8].map((w, i) => <div key={i} className="h-1.5 rounded-full bg-white/[.07]" style={{ width: `${w * 100}%` }} />)}
        </div>
      </div>
      <div className="mt-6 font-display text-xl font-semibold">{running ? "Directing your video…" : "No video in this session yet"}</div>
      <div className="mt-1 text-[13px] text-mute">{running ? "Claude plans the cut, your GPU renders it." : "Ask Claude for a change below to generate one."}</div>
      <div className="mt-5 flex flex-col gap-1.5 text-left">
        <AnimatePresence initial={false}>
          {last.map((e) => e.type === "claude_tool" && (
            <motion.div key={e.i} layout initial={{ opacity: 0, transform: "translateY(6px)" }} animate={{ opacity: 1, transform: "translateY(0px)" }} exit={{ opacity: 0 }}
              className="flex items-center gap-2 rounded-xl bg-white/[.03] px-3 py-2 text-[12px] text-dim shadow-[0_0_0_1px_var(--color-line)]">
              <ToolIcon tool={e.tool} /><span className="font-medium text-fg">{e.tool}</span><span className="truncate font-mono text-[11px] text-mute">{e.summary}</span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}

function ToolIcon({ tool }: { tool: string }) {
  const I = tool === "Bash" ? Terminal : tool === "Read" ? FileText : tool === "Grep" || tool === "Glob" ? Search : tool === "Edit" || tool === "Write" ? SquarePen : Wrench;
  return <I size={13} className="shrink-0 text-mute" />;
}

function TurnView({ t, live, status, modelName, onPick }: { t: Turn; live?: JobEvent[]; status: string; modelName?: string; onPick: (u: string) => void }) {
  const [open, setOpen] = useState(false);
  const evs = (live && live.length ? live : t.events).filter((e) => e.type === "claude_text" || e.type === "claude_tool");
  const tools = evs.filter((e) => e.type === "claude_tool");
  const texts = evs.filter((e) => e.type === "claude_text") as Extract<JobEvent, { type: "claude_text" }>[];
  const working = status === "running" || status === "queued";
  const result = t.result ?? (live?.find((e) => e.type === "claude_result") as any);
  const finalText = result?.text ?? texts[texts.length - 1]?.text;
  return (
    <div className="flex flex-col gap-2.5">
      <div className="ml-10 self-end rounded-[18px] rounded-br-md bg-white/[.08] px-4 py-2.5 text-[14px] leading-relaxed">{t.prompt}</div>
      <div className="flex gap-3">
        <div className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-gradient-to-br from-peacock to-indigo text-ink"><Sparkles size={14} /></div>
        <div className="min-w-0 flex-1">
          <div className="mb-1.5 flex items-center gap-2 text-[12px] text-mute">
            <span className="font-medium text-dim">Claude</span>{modelName && <span>· {modelName}</span>}{t.effort && <span>· {EFFORT_LABEL[t.effort] ?? t.effort}</span>}
          </div>
          {tools.length > 0 && (
            <button onClick={() => setOpen(!open)} className="mb-2 flex items-center gap-1.5 text-[12px] text-mute hover:text-dim">
              <ChevronRight size={13} className="transition-transform duration-200" style={{ transform: open ? "rotate(90deg)" : "none" }} />
              {working ? <><Spinner className="h-3 w-3 text-peacock" /> Working · {tools.length} steps</> : <>{tools.length} steps</>}
            </button>
          )}
          {open && (
            <div className="mb-2 flex flex-col gap-0.5 border-l border-line pl-3">
              {tools.map((e) => e.type === "claude_tool" && (
                <div key={e.i} className="flex items-center gap-2 py-0.5 text-[12px]"><ToolIcon tool={e.tool} /><span className="text-dim">{e.tool}</span><span className="truncate font-mono text-[11px] text-mute">{e.summary}</span></div>
              ))}
            </div>
          )}
          {working && !tools.length && <div className="flex items-center gap-2 text-[13px] text-peacock"><Spinner className="h-3 w-3" /> Thinking…</div>}
          {working && texts.length > 0 && <div className="text-[13px] leading-relaxed whitespace-pre-wrap text-dim">{texts[texts.length - 1].text}</div>}
          {!working && finalText && <Markdown text={finalText} />}
          {status === "failed" && !finalText && <div className="rounded-xl bg-rose/10 px-3 py-2 text-[13px] text-rose">Claude stopped with an error. Check that Claude Code is signed in (run <span className="font-mono">claude</span> in a terminal).</div>}
          {t.outputs.length > 0 && (
            <div className="mt-3 grid grid-cols-3 gap-2">
              {t.outputs.map((o: Output) => (
                <button key={o.url} onClick={() => onPick(o.url)} className="press group relative aspect-[9/12] overflow-hidden rounded-xl bg-black shadow-[0_0_0_1px_var(--color-line)]">
                  <video src={`${o.url}#t=0.8`} muted preload="metadata" className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.04]" />
                  <span className="absolute inset-x-1.5 bottom-1.5 truncate rounded-md bg-black/60 px-1.5 py-0.5 text-left text-[10px] backdrop-blur-md">{o.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
