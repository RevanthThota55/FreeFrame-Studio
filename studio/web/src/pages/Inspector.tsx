import NumberFlow from "@number-flow/react";
import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, Bot, Captions, Clapperboard, FileText, Megaphone, Search, Sparkles, SquarePen, Terminal, Trash2, Wrench, Zap } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { api, type JobEvent, type Overlay, type Plan } from "../api";
import { keptDuration, tc } from "../lib";
import { useStore } from "../store";
import { Button, Segmented, Spinner, Switch } from "../ui";

type Tab = "edit" | "claude";

export function Inspector({ projectId, plan, setPlan, sourceDuration, onSeek }: {
  projectId: string; plan: Plan; setPlan: (fn: (p: Plan) => Plan) => void; sourceDuration: number; onSeek: (t: number) => void;
}) {
  const [tab, setTab] = useState<Tab>("edit");
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-14 shrink-0 items-center px-4">
        <Segmented
          id="insp" value={tab} onChange={setTab}
          options={[
            { value: "edit", label: <span className="flex items-center gap-1.5"><SquarePen size={14} />Edit</span> },
            { value: "claude", label: <span className="flex items-center gap-1.5"><Sparkles size={14} className="text-peacock" />Claude</span> },
          ]}
        />
      </div>
      <div className="min-h-0 flex-1">
        {tab === "edit" ? <EditPanel plan={plan} setPlan={setPlan} sourceDuration={sourceDuration} onSeek={onSeek} /> : <ClaudePanel projectId={projectId} plan={plan} />}
      </div>
    </div>
  );
}

function Section({ title, icon, children, aside }: { title: string; icon: ReactNode; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="border-t border-line px-4 py-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.14em] text-mute">{icon}{title}</div>
        {aside}
      </div>
      {children}
    </section>
  );
}

const STYLE_SAMPLES: Record<string, { label: string; render: ReactNode }> = {
  bold_pop: { label: "Bold pop", render: <span className="font-display text-[15px] font-extrabold uppercase">Make <span className="text-[#ffd400]">it</span></span> },
  hormozi: { label: "Hormozi", render: <span className="font-display text-[15px] font-extrabold uppercase">Go <span className="text-[#39ff6a]">big</span></span> },
  clean: { label: "Clean", render: <span className="text-[13px] font-semibold">Clean <span className="text-[#ffd400]">subtitle</span></span> },
  minimal: { label: "Minimal", render: <span className="text-[13px] font-medium text-dim">Plain phrase</span> },
};

function EditPanel({ plan, setPlan, sourceDuration, onSeek }: { plan: Plan; setPlan: (fn: (p: Plan) => Plan) => void; sourceDuration: number; onSeek: (t: number) => void }) {
  const kept = keptDuration(plan.segments);
  const removed = Math.max(0, sourceDuration - kept);
  const hook = plan.overlays?.find((o) => o.type === "hook");
  const cta = plan.overlays?.find((o) => o.type === "cta");
  const others = (plan.overlays ?? []).map((o, i) => [o, i] as const).filter(([o]) => o.type !== "hook" && o.type !== "cta");
  const target = plan.format === "reel" ? [15, 60] : null;

  const setOverlay = (type: "hook" | "cta", text: string) => setPlan((p) => {
    const ov = [...(p.overlays ?? [])];
    const i = ov.findIndex((o) => o.type === type);
    if (!text) { if (i >= 0) ov.splice(i, 1); }
    else if (i >= 0) ov[i] = { ...ov[i], text };
    else ov.push(type === "hook" ? { type, text, t: 0, d: 2.5 } : { type, text, t: -2.5, d: 2.5 });
    return { ...p, overlays: ov };
  });

  return (
    <div className="h-full overflow-y-auto pb-10">
      {/* Summary */}
      <div className="px-4 pb-4">
        <div className="card p-4">
          <div className="flex items-baseline justify-between">
            <div>
              <div className="text-[12px] text-mute">Final length</div>
              <div className="font-display text-[34px] leading-tight font-semibold tracking-[-0.02em] tnum">
                <NumberFlow value={Math.round(kept * 10) / 10} format={{ minimumFractionDigits: 1, maximumFractionDigits: 1 }} suffix="s" />
              </div>
            </div>
            <div className="text-right">
              <div className="text-[12px] text-mute">Removed</div>
              <div className="font-mono text-[15px] text-rose tnum">−{removed.toFixed(1)}s</div>
            </div>
          </div>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/[.06]">
            <div className="h-full origin-left rounded-full bg-gradient-to-r from-marigold-hi to-marigold transition-transform duration-500" style={{ transform: `scaleX(${Math.min(kept / Math.max(sourceDuration, 0.01), 1)})`, transitionTimingFunction: "var(--ease-out)" }} />
          </div>
          <div className="mt-2 flex justify-between text-[12px] text-mute">
            <span className="uppercase tracking-[0.1em]">{plan.format} · {plan.format === "reel" ? "1080×1920" : plan.format === "youtube" ? "1920×1080" : "1080×1080"}</span>
            {target && <span className={clsx(kept < target[0] || kept > target[1] ? "text-marigold" : "text-peacock")}>{kept < target[0] ? "short for a reel" : kept > target[1] ? "long for a reel" : "reel length ✓"}</span>}
          </div>
        </div>
      </div>

      <Section title="Captions" icon={<Captions size={13} />} aside={
        <button onClick={() => setPlan((p) => ({ ...p, captions: { style: p.captions?.style ?? "bold_pop", enabled: !(p.captions?.enabled ?? true) } }))} className={clsx("text-[12px] font-medium", plan.captions?.enabled !== false ? "text-peacock" : "text-mute")}>
          {plan.captions?.enabled !== false ? "On" : "Off"}
        </button>
      }>
        <div className={clsx("grid grid-cols-2 gap-2 transition-opacity", plan.captions?.enabled === false && "pointer-events-none opacity-40")}>
          {Object.entries(STYLE_SAMPLES).map(([k, s]) => {
            const on = (plan.captions?.style ?? "bold_pop") === k;
            return (
              <button key={k} onClick={() => setPlan((p) => ({ ...p, captions: { enabled: true, style: k } }))}
                className={clsx("press rounded-xl p-2.5 text-left transition-[box-shadow,background-color] duration-150", on ? "bg-marigold/10 shadow-[0_0_0_1.5px_var(--color-marigold)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.05]")}>
                <div className="grid h-12 place-items-center rounded-lg bg-[linear-gradient(135deg,#2a2a35,#121218)] [text-shadow:0_2px_0_#000,0_0_6px_#000]">{s.render}</div>
                <div className="mt-1.5 text-[12px] font-medium">{s.label}</div>
              </button>
            );
          })}
        </div>
      </Section>

      <Section title="Titles" icon={<Megaphone size={13} />}>
        <label className="mb-1 block text-[12px] text-dim">Hook · first 2.5s <span className="text-mute">(≤ 6 words)</span></label>
        <input value={hook?.text ?? ""} onChange={(e) => setOverlay("hook", e.target.value)} placeholder="Stop editing like this" className="field mb-3 h-10 w-full px-3 text-sm" />
        <label className="mb-1 block text-[12px] text-dim">Call to action · last 2.5s</label>
        <input value={cta?.text ?? ""} onChange={(e) => setOverlay("cta", e.target.value)} placeholder="Follow for part 2" className="field h-10 w-full px-3 text-sm" />
        {others.length > 0 && (
          <div className="mt-3 flex flex-col gap-1.5">
            {others.map(([o, i]) => (
              <OverlayRow key={i} o={o} onSeek={onSeek}
                onText={(t) => setPlan((p) => { const ov = [...(p.overlays ?? [])]; ov[i] = { ...ov[i], [ov[i].type === "lower_third" ? "title" : "text"]: t }; return { ...p, overlays: ov }; })}
                onDelete={() => setPlan((p) => ({ ...p, overlays: (p.overlays ?? []).filter((_, k) => k !== i) }))} />
            ))}
          </div>
        )}
      </Section>

      <Section title="Motion" icon={<Zap size={13} />}>
        <div className="-mx-3">
          <Switch checked={plan.auto_zoom !== false} onChange={(v) => setPlan((p) => ({ ...p, auto_zoom: v }))} label="Jump-cut punch-ins" hint="Alternate 1.0× / 1.15× framing on each cut" />
          <Switch checked={!!plan.progress_bar} onChange={(v) => setPlan((p) => ({ ...p, progress_bar: v }))} label="Progress bar" hint="Keeps viewers to the end on Reels" />
        </div>
      </Section>

      <Section title={`Cuts · ${plan.segments.length}`} icon={<Clapperboard size={13} />}>
        <div className="flex flex-col gap-1">
          {plan.segments.map((s, i) => (
            <div key={`${s.s}-${i}`} className="group flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-white/[.03]">
              <button onClick={() => onSeek(s.s)} className="font-mono text-[12px] text-dim tnum hover:text-marigold">{tc(s.s)} → {tc(s.e)}</button>
              <span className="font-mono text-[11px] text-mute tnum">{(s.e - s.s).toFixed(1)}s</span>
              <button title="Slow push-in (use on the payoff)" onClick={() => setPlan((p) => { const sg = [...p.segments]; sg[i] = { ...sg[i], push: !sg[i].push }; return { ...p, segments: sg }; })}
                className={clsx("ml-auto rounded-md px-1.5 py-0.5 text-[11px] font-medium transition-colors", s.push ? "bg-peacock/20 text-peacock-hi" : "text-mute opacity-0 group-hover:opacity-100 hover:text-dim")}>push</button>
              <button title="Remove" onClick={() => setPlan((p) => ({ ...p, segments: p.segments.filter((_, k) => k !== i) }))} className="text-mute opacity-0 transition-opacity group-hover:opacity-100 hover:text-rose"><Trash2 size={13} /></button>
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}

function OverlayRow({ o, onText, onDelete, onSeek }: { o: Overlay; onText: (t: string) => void; onDelete: () => void; onSeek: (t: number) => void }) {
  return (
    <div className="flex items-center gap-2 rounded-xl bg-white/[.03] px-2.5 py-1.5 shadow-[0_0_0_1px_var(--color-line)]">
      <button onClick={() => o.src !== undefined && onSeek(o.src)} className={clsx("rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase", o.type === "callout" ? "bg-peacock/20 text-peacock-hi" : "bg-white/10 text-dim")}>{o.type.replace("_", " ")}</button>
      <input value={o.text ?? o.title ?? ""} onChange={(e) => onText(e.target.value)} className="min-w-0 flex-1 bg-transparent text-[13px] outline-none" />
      {o.src !== undefined && <span className="font-mono text-[11px] text-mute tnum">{tc(o.src, false)}</span>}
      <button onClick={onDelete} className="text-mute hover:text-rose"><Trash2 size={13} /></button>
    </div>
  );
}

// ------------------------------------------------------------------ Claude
const SUGGESTIONS: Record<string, string[]> = {
  reel: ["Make a punchy 30s reel: strongest line first, hook + callouts + CTA", "Remove every retake and filler, keep it under 45 seconds", "Find 3 separate reel-worthy moments and make a plan for each"],
  youtube: ["Clean YouTube edit: cut dead air & mistakes, add lower third, give me chapters", "Write the YouTube title, description and chapters for this", "Proofread the transcript and fix mis-heard words"],
};

function ToolIcon({ tool }: { tool: string }) {
  const I = tool === "Bash" ? Terminal : tool === "Read" ? FileText : tool === "Grep" || tool === "Glob" ? Search : tool === "Edit" || tool === "Write" ? SquarePen : Wrench;
  return <I size={13} />;
}

function ClaudePanel({ projectId, plan }: { projectId: string; plan: Plan }) {
  const jobs = useStore((s) => s.jobs);
  const events = useStore((s) => s.events);
  const track = useStore((s) => s.track);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const feed = useRef<HTMLDivElement>(null);
  const thread = Object.values(jobs).filter((j) => j.kind === "claude" && j.project === projectId).sort((a, b) => a.created - b.created);
  const running = thread.some((j) => j.status === "running" || j.status === "queued");
  const session = [...thread].reverse().find((j) => j.session_id)?.session_id ?? null;
  const nEvents = thread.reduce((a, j) => a + (events[j.id]?.length ?? 0), 0);

  useEffect(() => { feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" }); }, [nEvents, thread.length]);

  const send = async (prompt: string) => {
    if (!prompt.trim() || running) return;
    setBusy(true);
    try {
      const job = await api.claude(projectId, prompt, session);
      track(job);
      setText("");
    } catch (e) {
      toast.error("Claude could not start", { description: String(e) });
    } finally { setBusy(false); }
  };

  return (
    <div className="flex h-full flex-col">
      <div ref={feed} className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">
        {thread.length === 0 ? (
          <div className="pt-4">
            <div className="relative overflow-hidden rounded-2xl p-4 shadow-[0_0_0_1px_rgb(34_199_181/.25)]" style={{ background: "radial-gradient(120% 120% at 0% 0%, rgb(34 199 181 / .16), transparent 60%), rgb(255 255 255 / .02)" }}>
              <div className="mb-1 flex items-center gap-2 font-display text-[17px] font-semibold"><Bot size={18} className="text-peacock" /> Claude is your editor</div>
              <p className="text-[13px] leading-relaxed text-dim">Describe the edit. Claude reads the transcript, writes the plan and renders it, using <span className="text-fg">your own Claude Code login</span> (Pro / Max or API key). Footage never leaves this PC; only transcript text is sent.</p>
            </div>
            <div className="mt-4 mb-2 text-[11px] font-medium uppercase tracking-[0.14em] text-mute">Try</div>
            <div className="flex flex-col gap-2">
              {(SUGGESTIONS[plan.format] ?? SUGGESTIONS.reel).map((s, i) => (
                <button key={s} onClick={() => send(s)} className="rise press rounded-xl bg-white/[.03] px-3.5 py-2.5 text-left text-[13px] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.05] hover:text-fg" style={{ animationDelay: `${i * 50}ms` }}>{s}</button>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-3 pt-1">
            {thread.map((j) => (
              <div key={j.id} className="flex flex-col gap-2">
                <div className="ml-8 self-end rounded-2xl rounded-br-md bg-white/[.07] px-3.5 py-2.5 text-[13px]">{j.title}</div>
                <AnimatePresence initial={false}>
                  {(events[j.id] ?? []).filter((e) => e.type.startsWith("claude_") && e.type !== "claude_init").map((e) => (
                    <motion.div key={e.i} initial={{ opacity: 0, transform: "translateY(6px)" }} animate={{ opacity: 1, transform: "translateY(0px)" }} transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}>
                      <ClaudeEvent e={e} />
                    </motion.div>
                  ))}
                </AnimatePresence>
                {(j.status === "running" || j.status === "queued") && (
                  <div className="flex items-center gap-2 text-[12px] text-peacock"><Spinner className="h-3 w-3" /> Claude is editing…</div>
                )}
                {j.status === "failed" && !(events[j.id] ?? []).some((e) => e.type === "claude_result") && (
                  <div className="rounded-xl bg-rose/10 px-3 py-2 font-mono text-[12px] text-rose">{[...(events[j.id] ?? [])].reverse().find((e) => e.type === "log")?.["text" as never] ?? "Claude exited with an error"}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="border-t border-line p-3">
        <div className="field flex items-end gap-2 p-2">
          <textarea
            value={text} onChange={(e) => setText(e.target.value)} rows={2}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }}
            placeholder={session ? "Follow up… (e.g. make the hook shorter)" : "Tell Claude how to edit this video…"}
            className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-1.5 py-1 text-[13px] outline-none placeholder:text-mute"
          />
          <Button type="submit" variant="ai" size="sm" disabled={!text.trim() || running || busy} className="h-9 w-9 !px-0"><ArrowUp size={16} /></Button>
        </div>
        <div className="mt-1.5 px-1 text-[11px] text-mute">{session ? "Continuing the same Claude session" : "Enter to send · Shift+Enter for a new line"}</div>
      </form>
    </div>
  );
}

function ClaudeEvent({ e }: { e: JobEvent }) {
  if (e.type === "claude_tool") {
    return (
      <div className="flex items-center gap-2 rounded-lg px-2 py-1 text-[12px] text-mute">
        <span className="grid h-5 w-5 shrink-0 place-items-center rounded-md bg-white/[.05] text-dim"><ToolIcon tool={e.tool} /></span>
        <span className="shrink-0 font-medium text-dim">{e.tool}</span>
        <span className="truncate font-mono text-[11px]">{e.summary}</span>
      </div>
    );
  }
  if (e.type === "claude_text") {
    return <div className="whitespace-pre-wrap rounded-2xl rounded-bl-md bg-peacock/[.07] px-3.5 py-2.5 text-[13px] leading-relaxed text-fg shadow-[0_0_0_1px_rgb(34_199_181/.15)]">{e.text}</div>;
  }
  if (e.type === "claude_result") {
    return (
      <div className="flex items-center gap-3 px-1 text-[11px] text-mute">
        <span className={e.is_error ? "text-rose" : "text-peacock"}>{e.is_error ? "Stopped" : "Done"}</span>
        <span className="tnum">{e.turns} turns</span>
        <span className="tnum">{(e.duration_ms / 1000).toFixed(0)}s</span>
      </div>
    );
  }
  return null;
}
