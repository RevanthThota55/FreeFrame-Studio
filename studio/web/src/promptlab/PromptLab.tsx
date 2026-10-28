import NumberFlow from "@number-flow/react";
import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import {
  Check, ChevronDown, Copy, Download, ExternalLink, Gauge, Languages, Library, Minus, Palette, PenLine, Plus, Search,
  Clapperboard, Send, Shuffle, Sparkles, Square, Star, Trash2, Type, Wand2, X, Zap,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { api, lab, type JobEvent, type JobInfo, type LabMeta, type LabRef, type LabThread, type LabThreadSummary } from "../api";
import { EFFORT_LABEL, PillMenu, useModels } from "../Composer";
import { ago } from "../lib";
import { useStore } from "../store";
import { Segmented, Spinner, Switch } from "../ui";
import { PromptText } from "./PromptText";
import { MovePreview } from "./motion/Preview";
import { MovesPane, catColor } from "./motion/MovesPane";
import {
  ASSETS, DEFAULT_SETTINGS, PM_TAGS, SIZES, TARGETS, TEMPLATES, draft, guessTemplate, strip,
  type Creativity, type LabLang, type LabSettings, type Pace, type Polish, type TargetId,
} from "./templates";

type Pane = "brief" | "moves" | "prompt" | "library";
type Ctx = Record<"director" | "motion" | "craft" | "sound" | "history" | "refs" | "brand" | "past" | "deep", boolean>;
interface Run { jobId: string; op: string; text: string; phase: string; tools: string[]; started: number; think: number; effort?: string; log?: string; error?: string }
interface Saved { need: string; template: string; target: TargetId; settings: LabSettings; context: Ctx; model: string; effort: string }

const DEFAULT_CTX: Ctx = { director: true, motion: true, craft: true, sound: true, history: true, refs: true, brand: true, past: true, deep: true };
const EXAMPLES = [
  "A 20 s Telugu launch film for Rydon, our ride app going live in Hyderabad",
  "Explain how UPI payments move money in 30 seconds",
  "A showreel that proves my studio can do motion design",
  "Logo reveal for a chai brand called Kulhad",
  "A data story: India passed 500 million UPI users",
];
const REFINES: { label: string; say: string }[] = [
  { label: "Stronger hook", say: "Make the first second a much stronger hook." },
  { label: "Shorter", say: "Make the prompt tighter and shorter without losing any decision that changes the output." },
  { label: "More cinematic", say: "Make it more cinematic: film camera language, depth, light and a more dramatic signature shot." },
  { label: "Wilder concept", say: "Replace the concept with a much bolder, less expected one." },
  { label: "Calmer", say: "Make the pacing calmer and more premium, with longer eased moves and fewer cuts." },
  { label: "Add a 3D moment", say: "Add one 2D-to-3D moment that becomes the signature shot." },
  { label: "Add voiceover", say: "Add a voiceover: write the lines (12 words max each) and key the beats to them." },
  { label: "Make it 9:16", say: "Re-plan it for 1080x1920 vertical with the Reels safe zone (text between y=270 and y=1248)." },
];

const pref = {
  get(): Partial<Saved> { try { return JSON.parse(localStorage.getItem("ff.lab") ?? "{}"); } catch { return {}; } },
  set(v: Saved) { try { localStorage.setItem("ff.lab", JSON.stringify(v)); } catch { /* private mode */ } },
};

/** Parse the prompt out of Claude's streamed answer (between <<<PROMPT and PROMPT>>>). */
function streamed(text: string) {
  const i = text.indexOf("<<<PROMPT");
  if (i < 0) return "";
  let s = text.slice(i + 9).replace(/^[ \t]*\n/, "");
  const j = s.indexOf("PROMPT>>>");
  if (j >= 0) return s.slice(0, j).trimEnd();
  for (let k = 8; k > 0; k--) if (s.endsWith("PROMPT>>>".slice(0, k))) { s = s.slice(0, -k); break; }
  return s;
}
/** What each effort costs in time when crafting a prompt (measured on this setup, 15 KB brief). */
const EFFORT_TIME: Record<string, string> = { low: "20–40 s", medium: "40–70 s", high: "1–2 min" };
const LAB_EFFORTS = ["low", "medium", "high"];
const kTok = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}K` : `${n}`);
const words = (s: string) => (strip(s).match(/\S+/g) ?? []).length;
const hexes = (s: string) => s.match(/#[0-9a-f]{6}\b|#[0-9a-f]{3}\b/gi) ?? [];

export function PromptLab() {
  const open = useStore((s) => s.labOpen);
  const setLab = useStore((s) => s.setLab);
  const go = useStore((s) => s.go);
  const seedComposer = useStore((s) => s.seedComposer);
  const models = useModels();
  const saved = useMemo(() => pref.get(), []);

  const [pane, setPane] = useState<Pane>("brief");
  const [meta, setMeta] = useState<LabMeta | null>(null);
  const [need, setNeed] = useState(saved.need ?? "");
  const [tplId, setTplId] = useState(saved.template ?? "freeform");
  const [target, setTarget] = useState<TargetId>(saved.target ?? "html");
  const [settings, setSettings] = useState<LabSettings>({ ...DEFAULT_SETTINGS, ...saved.settings });
  const [context, setContext] = useState<Ctx>({ ...DEFAULT_CTX, ...saved.context });
  const [model, setModel] = useState(saved.model ?? "");
  // Writing a prompt needs a good concept, not 10 minutes of thinking: Prompt Lab stops at "high".
  const [effort, setEffort] = useState(() => (LAB_EFFORTS.includes(saved.effort ?? "") ? saved.effort! : saved.effort ? "high" : "medium"));
  const [more, setMore] = useState(false);
  const [preview, setPreview] = useState(false);

  const [thread, setThread] = useState<LabThread | null>(null);
  const [activeN, setActiveN] = useState(0);
  const [localDraft, setLocalDraft] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [library, setLibrary] = useState<LabThreadSummary[]>([]);
  const esRef = useRef<EventSource | null>(null);

  const tpl = TEMPLATES.find((t) => t.id === tplId) ?? TEMPLATES[0];
  const set = <K extends keyof LabSettings>(k: K, v: LabSettings[K]) => setSettings((s) => ({ ...s, [k]: v }));

  useEffect(() => { if (models && !models.models.some((x) => x.id === model)) setModel((models.models.find((x) => x.default) ?? models.models[0]).id); }, [models, model]);
  useEffect(() => { pref.set({ need, template: tplId, target, settings, context, model, effort }); }, [need, tplId, target, settings, context, model, effort]);
  const refreshLibrary = useCallback(() => lab.library().then(setLibrary).catch(() => {}), []);
  useEffect(() => {
    if (!open) return;
    lab.meta().then(setMeta).catch(() => {});
    refreshLibrary();
  }, [open, refreshLibrary]);
  useEffect(() => () => esRef.current?.close(), []);
  // A craft keeps running on the server if the page reloads: re-attach to it (events replay from the start).
  useEffect(() => {
    api.jobs().then((js) => {
      const j = js.find((x) => x.kind === "prompt" && (x.status === "running" || x.status === "queued"));
      if (!j) return;
      startRun(j.id, j.title.startsWith("Refine") ? "refine" : j.title.startsWith("New") ? "variation" : "new", undefined, (j.started ?? j.created) * 1000);
      setPane("prompt");
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Alt+P toggles the lab from anywhere; Esc closes it.
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.altKey && e.code === "KeyP") { e.preventDefault(); setLab(!useStore.getState().labOpen); }
      else if (e.key === "Escape" && useStore.getState().labOpen && !document.querySelector("[data-menu-open]")) setLab(false);
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [setLab]);

  const draftCtx = useMemo(() => {
    const card = meta?.styles.find((x) => x.id === settings.style);
    const brand = meta?.brands.find((b) => b.id === settings.brand);
    const faceKey = settings.typeface !== "auto" ? settings.typeface : card?.faces?.display;
    const face = meta?.typefaces.find((f) => f.key === faceKey);
    return {
      faceFamily: face ? (target === "freeframe" ? `FACE.${face.key}` : face.family) : undefined,
      palette: brand && Object.keys(brand.colors).length ? Object.values(brand.colors).join(", ") : card ? card.palettes[0].join(" ") : undefined,
      brandName: brand?.name ?? (settings.brand || undefined),
      styleName: card?.name,
      concept: meta?.motion?.concepts.find((x) => x.id === settings.concept),
      moves: settings.moves.map((id) => meta?.motion?.moves.find((m) => m.id === id)).filter((m): m is NonNullable<typeof m> => !!m),
      doctrine: meta?.motion?.doctrine,
    };
  }, [meta, settings.style, settings.brand, settings.typeface, settings.concept, settings.moves, target]);
  const draftText = useMemo(() => draft(tpl, target, need, settings, draftCtx), [tpl, target, need, settings, draftCtx]);
  const guess = guessTemplate(need);

  const pickTemplate = (id: string) => {
    const t = TEMPLATES.find((x) => x.id === id)!;
    setTplId(id);
    setSettings((s) => ({ ...s, ...DEFAULT_SETTINGS, ...pickKeep(s), ...t.defaults, tags: t.tags }));
    if (t.target) setTarget(t.target);
  };

  const active = thread?.versions.find((v) => v.n === activeN) ?? thread?.versions.at(-1);
  const shownText = run ? streamed(run.text) : localDraft ?? active?.prompt ?? "";
  const shownMeta = localDraft !== null && !run ? { title: `${tpl.name} template`, what_it_does: tpl.does, run_on: { model: "Opus 5.5", effort: "max" } } : active?.meta;

  const startRun = (jobId: string, op: string, runEffort?: string, started = Date.now()) => {
    esRef.current?.close();
    setRun({ jobId, op, text: "", phase: "starting", tools: [], started, think: 0, effort: runEffort });
    const es = new EventSource(`/api/jobs/${jobId}/events`);
    esRef.current = es;
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data) as JobEvent;
      setRun((cur) => {
        if (!cur || cur.jobId !== jobId) return cur;
        if (ev.type === "delta") return { ...cur, text: cur.text + ev.text, phase: "writing" };
        if (ev.type === "phase") return { ...cur, phase: ev.phase };
        if (ev.type === "thinking") return { ...cur, phase: "thinking", think: ev.tokens };
        if (ev.type === "claude_tool") return { ...cur, phase: "tool", tools: [...cur.tools, ev.summary.split(/[\\/]/).slice(-2).join("/") || ev.tool] };
        if (ev.type === "log") return { ...cur, log: ev.text };
        return cur;
      });
    };
    es.addEventListener("end", async (m) => {
      es.close();
      const job = JSON.parse((m as MessageEvent).data) as JobInfo;
      const res = job.result as { is_error?: boolean; error?: string; thread?: string } | null;
      if (job.status !== "done" || !res || res.is_error || !res.thread) {
        const error = job.status === "cancelled" ? "Stopped." : res?.error || "Claude stopped without a prompt.";
        setRun((cur) => cur && { ...cur, error: error === "Claude stopped without a prompt." && cur.log ? cur.log : error });
        if (!useStore.getState().labOpen && job.status !== "cancelled") toast.error("Prompt Lab: Claude didn't finish", { description: error });
        return;
      }
      const t = await lab.thread(res.thread);
      setThread(t);
      setActiveN(t.versions[t.versions.length - 1].n);
      setLocalDraft(null);
      setRun(null);
      refreshLibrary();
      if (!useStore.getState().labOpen) toast.success("Your prompt is ready", { action: { label: "Open", onClick: () => setLab(true) } });
    });
  };

  const craft = async (op: "new" | "refine" | "variation", instruction?: string) => {
    if (run && !run.error) return;
    if (op === "new" && !need.trim()) { toast.error("Tell Claude what you need first"); setPane("brief"); return; }
    const fromDraft = op === "new" && localDraft !== null;
    try {
      const r = await lab.craft({
        op, need, template: tpl.id, template_name: tpl.name, target, context, model, effort, instruction,
        thread: op === "new" ? undefined : thread?.id,
        settings: { ...settings, template: tpl.id, size_label: SIZES.find((s) => s.id === settings.size)?.hint },
        draft: op === "new" ? (fromDraft ? localDraft : draftText) : undefined,
        base: op === "new" ? undefined : active?.prompt, base_concept: active?.meta?.concept,
      });
      if (op === "new") { setThread(null); setLocalDraft(null); }
      setPane("prompt");
      startRun(r.job.id, op, effort);
    } catch (e) { toast.error("Couldn't start Claude", { description: String(e) }); }
  };

  const instant = () => { esRef.current?.close(); setRun(null); setThread(null); setLocalDraft(draftText); setPane("prompt"); };

  const copy = async (text = shownText) => {
    try { await navigator.clipboard.writeText(strip(text)); toast.success("Prompt copied", { description: `${words(text)} words · paste it into Claude, Cursor or anywhere` }); }
    catch { toast.error("Clipboard blocked by the browser"); }
  };
  const download = () => {
    const title = shownMeta?.title || tpl.name;
    const blob = new Blob([`# ${title}\n\n${strip(shownText)}\n`], { type: "text/markdown" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "prompt"}.md` });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  const sendToCreate = () => {
    seedComposer({ prompt: strip(shownText), mode: target === "freeframe" || tpl.id !== "freeform" ? "ad" : undefined });
    go({ page: "create" });
    setLab(false);
    toast.success("Loaded into Create", { description: "Pick a mode and press Generate" });
  };
  const saveEdit = async (text: string) => {
    const r = await lab.save({ thread: thread?.id, need, template: tpl.id, target, settings, prompt: text, source: localDraft !== null ? "template" : "edited", op: "edit", meta: shownMeta ?? {} });
    const t = await lab.thread(r.thread);
    setThread(t); setActiveN(r.version.n); setLocalDraft(null); refreshLibrary();
    toast.success("Saved to your prompt library");
  };
  const openThread = async (id: string) => {
    const t = await lab.thread(id);
    setThread(t); setActiveN(t.versions[t.versions.length - 1].n); setLocalDraft(null); setRun(null);
    setNeed(t.need);
    if (TEMPLATES.some((x) => x.id === t.template)) setTplId(t.template);
    if (TARGETS.some((x) => x.id === t.target)) setTarget(t.target as TargetId);
    if (t.settings) setSettings((s) => ({ ...s, ...(t.settings as Partial<LabSettings>) }));
    setPane("prompt");
  };

  const hasPrompt = !!(run || localDraft !== null || thread);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div key="lab-scrim" className="fixed inset-x-0 top-[60px] bottom-0 z-30 bg-black/40"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.18 } }} transition={{ duration: 0.24 }}
            onClick={() => setLab(false)} />
          <motion.aside key="lab" role="dialog" aria-label="Prompt Lab"
            className="lab-panel fixed top-[60px] right-0 bottom-0 z-30 flex w-[min(640px,100vw)] flex-col border-l border-line"
            initial={{ transform: "translateX(100%)" }} animate={{ transform: "translateX(0%)" }}
            exit={{ transform: "translateX(100%)", transition: { duration: 0.2, ease: [0.32, 0.72, 0, 1] } }}
            transition={{ duration: 0.3, ease: [0.32, 0.72, 0, 1] }}>
            {/* Header */}
            <div className="flex shrink-0 items-center gap-3 border-b border-line px-5 py-3.5">
              <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-marigold/25 to-peacock/20 text-marigold-hi shadow-[0_0_0_1px_var(--color-line-strong)]"><Wand2 size={17} /></div>
              <div className="min-w-0 flex-1">
                <div className="font-display text-[17px] leading-tight font-semibold tracking-[-0.01em]">Prompt Lab</div>
                <div className="truncate text-[12px] text-mute">Prompt Motion–style prompts, crafted by Claude with your studio's skills</div>
              </div>
              <Segmented id="lab-pane" size="sm" value={pane} onChange={(p) => (p !== "prompt" || hasPrompt) && setPane(p)}
                options={[{ value: "brief", label: "Brief" }, { value: "moves", label: <span className="flex items-center gap-1">Moves{settings.moves.length > 0 && <span className="text-marigold-hi tnum">{settings.moves.length}</span>}</span> }, { value: "prompt", label: <span className={clsx(!hasPrompt && "opacity-40")}>Prompt</span> },
                  { value: "library", label: <span className="flex items-center gap-1">Library{library.length > 0 && <span className="text-mute tnum">{library.length}</span>}</span> }]} />
              <button onClick={() => setLab(false)} title="Close (Esc)" className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg"><X size={16} /></button>
            </div>

            <div className="relative min-h-0 flex-1">
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.div key={pane} className="absolute inset-0 overflow-y-auto"
                  initial={{ opacity: 0, transform: "translateY(6px)" }} animate={{ opacity: 1, transform: "translateY(0px)" }}
                  exit={{ opacity: 0, transition: { duration: 0.1 } }} transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}>
                  {pane === "brief" && (
                    <BriefPane {...{ meta, need, setNeed, tpl, pickTemplate, guess, target, setTarget, settings, set, context, setContext, more, setMore, preview, setPreview, draftText, craft, openMoves: () => setPane("moves") }} />
                  )}
                  {pane === "moves" && (
                    <MovesPane lib={meta?.motion} picked={settings.moves} setPicked={(ids) => set("moves", ids)} concept={settings.concept} setConcept={(id) => set("concept", id)}
                      template={tpl.id} length={settings.length} bpm={settings.bpm} accent={hexes(settings.palette).length >= 2 ? hexes(settings.palette) : undefined}
                      recentMoves={new Set((meta?.history ?? []).flatMap((h) => (h.transitions ?? "").split(",").map((x) => x.trim())))} />
                  )}
                  {pane === "prompt" && (
                    <PromptPane {...{ run, thread, active, activeN, setActiveN, localDraft, shownText, shownMeta, need, tags: settings.tags.length ? settings.tags : tpl.tags,
                      craft, copy, download, sendToCreate, saveEdit, models: models?.models ?? [], target, onBack: () => setPane("brief"),
                      onCancel: () => run && api.cancel(run.jobId).catch(() => {}), onDismissError: () => setRun(null) }} />
                  )}
                  {pane === "library" && <LibraryPane items={library} onOpen={openThread} onChanged={refreshLibrary} />}
                </motion.div>
              </AnimatePresence>
            </div>

            {/* Footer: model, effort, generate */}
            {(pane === "brief" || pane === "moves") && (
              <div className="flex shrink-0 flex-wrap items-center gap-1.5 border-t border-line bg-ink/60 px-4 py-3">
                <PillMenu title="Claude model" icon={<Sparkles size={14} className="text-peacock" />} label={models?.models.find((x) => x.id === model)?.name ?? "Model"} value={model} onChange={setModel}
                  options={(models?.models ?? []).map((x) => ({ value: x.id, label: x.name, hint: x.tag }))} />
                <PillMenu title="Effort" icon={<Gauge size={14} />} label={EFFORT_LABEL[effort] ?? effort} value={effort} onChange={setEffort}
                  options={LAB_EFFORTS.map((x) => ({ value: x, label: EFFORT_LABEL[x] ?? x, hint: `${EFFORT_TIME[x]}${x === "medium" ? " · best balance" : x === "high" ? " · deeper concept work" : " · quick drafts"}` }))} />
                <button onClick={instant} title="Fill the template instantly, offline (no Claude)"
                  className="press ml-auto flex h-10 items-center gap-1.5 rounded-full bg-white/[.06] px-3.5 text-[13px] font-medium text-dim hover:bg-white/[.1] hover:text-fg">
                  <Zap size={14} /> Instant
                </button>
                <button onClick={() => craft("new")} disabled={!need.trim() || (!!run && !run.error)}
                  className="press btn-primary flex h-10 items-center gap-2 rounded-full px-4 text-[14px] font-semibold disabled:opacity-40">
                  {run && !run.error ? <Spinner /> : <Wand2 size={16} />} {run && !run.error ? "Crafting" : "Craft prompt"}
                </button>
              </div>
            )}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

/** Settings that survive switching templates (the person's own choices, not the template's format). */
function pickKeep(s: LabSettings): Partial<LabSettings> {
  const { palette, typeface, style, lang, brand, must, avoid, creativity, pace, polish, soundtrack, storyboard, banTells, moves, concept, prompt_style, url, promise, moments, assets, reference } = s;
  return { palette, typeface, style, lang, brand, must, avoid, creativity, pace, polish, soundtrack, storyboard, banTells, moves, concept, prompt_style, url, promise, moments, assets, reference };
}

// ---------------------------------------------------------------- Brief
function Label({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-3">
      <div className="text-[11px] font-semibold tracking-[0.14em] text-mute uppercase">{children}</div>
      {hint && <div className="truncate text-[11px] text-mute">{hint}</div>}
    </div>
  );
}

function Stepper({ value, onChange, min, max, step, unit }: { value: number; onChange: (v: number) => void; min: number; max: number; step: number; unit: string }) {
  const clamp = (v: number) => Math.min(max, Math.max(min, v));
  return (
    <div className="flex h-9 items-center rounded-[11px] bg-white/[.04] shadow-[0_0_0_1px_var(--color-line)]">
      <button type="button" onClick={() => onChange(clamp(value - step))} className="press grid h-9 w-8 place-items-center text-mute hover:text-fg"><Minus size={13} /></button>
      <span className="min-w-[54px] text-center font-mono text-[13px] text-fg tnum"><NumberFlow value={value} /><span className="ml-0.5 text-mute">{unit}</span></span>
      <button type="button" onClick={() => onChange(clamp(value + step))} className="press grid h-9 w-8 place-items-center text-mute hover:text-fg"><Plus size={13} /></button>
    </div>
  );
}

function Chip({ on, onClick, children, title }: { on: boolean; onClick: () => void; children: ReactNode; title?: string }) {
  return (
    <button type="button" title={title} onClick={onClick}
      className={clsx("press flex h-8 items-center gap-1.5 rounded-full px-3 text-[12px] font-medium transition-colors",
        on ? "bg-peacock/15 text-peacock-hi shadow-[0_0_0_1px_rgb(34_199_181/.4)]" : "bg-white/[.04] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.07] hover:text-fg")}>
      {on && <Check size={12} />}{children}
    </button>
  );
}

function Swatches({ colors, size = 14 }: { colors: string[]; size?: number }) {
  return (
    <span className="flex -space-x-1">
      {colors.slice(0, 5).map((c, i) => <span key={i} className="rounded-full shadow-[0_0_0_1.5px_#101017]" style={{ width: size, height: size, background: c }} />)}
    </span>
  );
}

function BriefPane(p: {
  meta: LabMeta | null; need: string; setNeed: (v: string) => void; tpl: (typeof TEMPLATES)[number]; pickTemplate: (id: string) => void;
  guess?: (typeof TEMPLATES)[number]; target: TargetId; setTarget: (t: TargetId) => void; settings: LabSettings;
  set: <K extends keyof LabSettings>(k: K, v: LabSettings[K]) => void; context: Ctx; setContext: (f: (c: Ctx) => Ctx) => void;
  more: boolean; setMore: (v: boolean) => void; preview: boolean; setPreview: (v: boolean) => void; draftText: string;
  craft: (op: "new") => void; openMoves: () => void;
}) {
  const { meta, settings: s, set } = p;
  const ta = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = ta.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 84), 200)}px`;
  }, [p.need]);
  const brand = meta?.brands.find((b) => b.id === s.brand);
  const recent = new Set(meta?.history.slice(0, 5).map((h) => h.style));
  const palettes: { label: string; value: string; colors: string[] }[] = [
    ...(meta?.brands ?? []).filter((b) => Object.keys(b.colors).length).map((b) => ({ label: b.name, value: Object.values(b.colors).join(", "), colors: Object.values(b.colors) })),
    ...(meta?.styles ?? []).filter((x) => !recent.has(x.id)).slice(0, 6).map((x) => ({ label: x.name, value: x.palettes[0].join(" "), colors: x.palettes[0] })),
  ];
  // Choices that change the prompt, shown on the collapsed header so nothing applies invisibly.
  const active = [
    brand?.name,
    s.palette && !palettes.some((x) => x.value === s.palette && x.label === brand?.name) ? "custom palette" : "",
    s.typeface !== "auto" ? meta?.typefaces.find((f) => f.key === s.typeface)?.family : "",
    s.style !== "auto" ? meta?.styles.find((x) => x.id === s.style)?.name : "",
    s.lang !== "en" ? { hi: "हिन्दी", te: "తెలుగు" }[s.lang] : "",
    s.must.trim() ? "must-include" : "", s.avoid.trim() ? "avoid list" : "",
  ].filter(Boolean) as string[];
  const ctxItems: { id: keyof Ctx; label: string; hint: string; show?: boolean }[] = [
    { id: "director", label: "Motion director", hint: "Skill: big idea, beat map, the AI-giveaway ban list" },
    { id: "history", label: `Style history · ${meta?.history.length ?? 0}`, hint: "Your past videos and 24 style cards, so the look is new" },
    { id: "motion", label: `Motion library · ${meta?.motion?.moves.length ?? 0}`, hint: "AE-grade element animations, seams, concept archetypes and the motion doctrine" },
    { id: "craft", label: "Craft vocabulary", hint: "techniques.md: transitions, type moves, camera, easing" },
    { id: "sound", label: "Sound standards", hint: "audio.md: music, SFX, voice polish" },
    { id: "refs", label: `Prompt Motion refs · ${meta?.refs.count ?? 0}`, hint: "Similar pieces from prompt-motion.com, used for inspiration only" },
    { id: "past", label: `Past prompts · ${meta?.library ?? 0}`, hint: "So a new prompt never repeats an old concept" },
    { id: "brand", label: "Brand kit", hint: "Colours, pronunciation and notes from brand/<name>/brand.json", show: !!s.brand },
    { id: "deep", label: "Deep skills", hint: "Claude may read animation-vocabulary, emil-design-eng, apple-design" },
  ];

  return (
    <div className="flex flex-col gap-6 px-5 pt-5 pb-8">
      {/* Need */}
      <section>
        <Label hint={<span className="font-mono">Ctrl+Enter to craft</span>}>What do you need?</Label>
        <div className="rounded-[18px] bg-[#0c0c12] p-3 shadow-[0_0_0_1px_var(--color-line-strong)] focus-within:shadow-[0_0_0_1px_rgb(255_138_31/.6),0_0_0_4px_rgb(255_138_31/.12)]">
          <textarea ref={ta} value={p.need} onChange={(e) => p.setNeed(e.target.value)} autoFocus
            onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); p.craft("new"); } }}
            placeholder="Say it the way you'd brief a designer: what it's for, who it's for, anything it must show…"
            className="w-full resize-none bg-transparent text-[15px] leading-relaxed outline-none placeholder:text-mute" />
          <div className="flex flex-wrap items-center gap-1.5">
            {p.guess && p.guess.id !== p.tpl.id ? (
              <button onClick={() => p.pickTemplate(p.guess!.id)} className="press flex items-center gap-1.5 rounded-full bg-marigold/10 px-2.5 py-1 text-[11.5px] text-marigold-hi shadow-[0_0_0_1px_rgb(255_138_31/.3)] hover:bg-marigold/15">
                <p.guess.icon size={12} /> Looks like a {p.guess.name}: use that template
              </button>
            ) : !p.need.trim() && EXAMPLES.slice(0, 3).map((ex) => (
              <button key={ex} onClick={() => p.setNeed(ex)} className="press max-w-full truncate rounded-full bg-white/[.04] px-2.5 py-1 text-[11.5px] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:text-fg">{ex}</button>
            ))}
          </div>
        </div>
      </section>

      {/* Real material: the biggest lever on quality (what is actually on screen) */}
      <section className="rounded-[16px] bg-white/[.02] p-3.5 shadow-[0_0_0_1px_var(--color-line)]">
        <div className="mb-3 flex items-center gap-2">
          <div className="text-[11px] font-semibold tracking-[0.14em] text-mute uppercase">Real material</div>
          <span className="text-[11px] text-mute">what's on screen decides how good it looks</span>
          <div className="ml-auto">
            <Segmented id="lab-style" size="sm" value={s.prompt_style} onChange={(v: "directed" | "freedom") => set("prompt_style", v)}
              options={[{ value: "directed", label: "Directed" }, { value: "freedom", label: "Freedom" }]} />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input value={s.url} onChange={(e) => set("url", e.target.value)} placeholder="URL to study first (site, app, repo)" className="field h-9 w-full px-3 text-[13px] placeholder:text-mute" />
          <input value={s.promise} onChange={(e) => set("promise", e.target.value)} placeholder="One-line promise (what it does for people)" className="field h-9 w-full px-3 text-[13px] placeholder:text-mute" />
        </div>
        {s.prompt_style === "directed" && (
          <>
            <textarea value={s.moments} onChange={(e) => set("moments", e.target.value)} rows={2}
              placeholder="3 to 5 real moments to show, in order: e.g. player joins → custom menu opens → car spawns with our handling script → scoreboard"
              className="field mt-2 w-full resize-none px-3 py-2 text-[13px] leading-snug placeholder:text-mute" />
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11.5px] text-mute">I can supply</span>
              {ASSETS.map((a) => (
                <Chip key={a.id} on={s.assets.includes(a.id)} title={a.ask.replace("{bpm}", String(s.bpm))}
                  onClick={() => set("assets", s.assets.includes(a.id) ? s.assets.filter((x) => x !== a.id) : [...s.assets, a.id])}>{a.label}</Chip>
              ))}
            </div>
          </>
        )}
        <details className="group mt-2.5">
          <summary className="cursor-pointer list-none text-[11.5px] text-mute hover:text-dim">
            <span className="text-marigold-hi">{s.reference.trim() ? "✓ Reference prompt added" : "+ Paste a prompt you love"}</span> · Claude matches its level of direction, never copies it
          </summary>
          <textarea value={s.reference} onChange={(e) => set("reference", e.target.value)} rows={5} placeholder="Paste a prompt whose video you loved…"
            className="field mt-2 w-full resize-y px-3 py-2 font-mono text-[11.5px] leading-snug placeholder:text-mute" />
        </details>
      </section>

      {/* Template */}
      <section>
        <Label hint={p.tpl.sub}>Template</Label>
        <div className="grid grid-cols-4 gap-1.5">
          {TEMPLATES.map((t) => (
            <button key={t.id} onClick={() => p.pickTemplate(t.id)}
              className={clsx("press group relative flex flex-col items-start gap-1.5 overflow-hidden rounded-[14px] p-2.5 text-left transition-colors",
                p.tpl.id === t.id ? "bg-marigold/10 shadow-[0_0_0_1px_rgb(255_138_31/.55)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.06]")}>
              <t.icon size={15} className={p.tpl.id === t.id ? "text-marigold-hi" : "text-mute group-hover:text-dim"} />
              <span className={clsx("text-[12px] leading-tight font-medium", p.tpl.id === t.id ? "text-fg" : "text-dim")}>{t.name}</span>
            </button>
          ))}
        </div>
      </section>

      {/* Target */}
      <section>
        <Label hint="Where you'll paste the prompt">Runs on</Label>
        <div className="grid grid-cols-5 gap-1.5">
          {TARGETS.map((t) => (
            <button key={t.id} onClick={() => p.setTarget(t.id)}
              className={clsx("press rounded-[12px] px-2 py-2 text-left transition-colors",
                p.target === t.id ? "bg-peacock/12 shadow-[0_0_0_1px_rgb(34_199_181/.5)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.06]")}>
              <div className={clsx("text-[12px] font-semibold", p.target === t.id ? "text-peacock-hi" : "text-fg")}>{t.name}</div>
              <div className="truncate text-[10.5px] text-mute">{t.sub}</div>
            </button>
          ))}
        </div>
      </section>

      {/* Format */}
      <section>
        <Label hint={SIZES.find((x) => x.id === s.size)?.hint}>Format</Label>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented id="lab-size" size="sm" value={s.size} onChange={(v) => set("size", v)} options={SIZES.map((x) => ({ value: x.id, label: x.label }))} />
          <Stepper value={s.length} onChange={(v) => set("length", v)} min={5} max={120} step={5} unit="s" />
          <Stepper value={s.bpm} onChange={(v) => set("bpm", v)} min={60} max={180} step={2} unit="bpm" />
        </div>
      </section>

      {/* Feel */}
      <section>
        <Label hint="Balanced = the template as written">Feel</Label>
        <div className="grid grid-cols-[72px_1fr] items-center gap-x-3 gap-y-2 text-[12px] text-dim">
          <span>Creativity</span>
          <Segmented id="lab-cr" size="sm" value={s.creativity} onChange={(v: Creativity) => set("creativity", v)} options={[{ value: "safe", label: "Safe" }, { value: "balanced", label: "Balanced" }, { value: "wild", label: "Wild" }]} />
          <span>Pace</span>
          <Segmented id="lab-pace" size="sm" value={s.pace} onChange={(v: Pace) => set("pace", v)} options={[{ value: "calm", label: "Calm" }, { value: "balanced", label: "Balanced" }, { value: "frantic", label: "Frantic" }]} />
          <span>Polish</span>
          <Segmented id="lab-pol" size="sm" value={s.polish} onChange={(v: Polish) => set("polish", v)} options={[{ value: "quick", label: "Quick" }, { value: "standard", label: "Standard" }, { value: "obsessive", label: "Obsessive" }]} />
        </div>
      </section>

      {/* Motion: concept archetype + picked moves (live previews) */}
      <section>
        <Label hint={<button onClick={p.openMoves} className="text-marigold-hi hover:underline">Open motion library →</button>}>Motion</Label>
        <button onClick={p.openMoves} className="press w-full rounded-[16px] bg-white/[.02] p-2.5 text-left shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.04]">
          <div className="mb-2 flex items-center gap-2 px-1 text-[12px]">
            <Clapperboard size={14} className="text-marigold" />
            <span className="font-semibold">{s.concept !== "auto" ? meta?.motion?.concepts.find((c) => c.id === s.concept)?.name ?? "Concept" : "Claude invents the concept"}</span>
            <span className="ml-auto text-mute">{s.moves.length ? `${s.moves.length} signature moves` : "moves: Claude picks from the library"}</span>
          </div>
          {s.moves.length > 0 ? (
            <div className="grid grid-cols-6 gap-1.5">
              {s.moves.map((id) => { const m = meta?.motion?.moves.find((x) => x.id === id); return m && (
                <div key={id} className="overflow-hidden rounded-[8px] shadow-[0_0_0_1px_var(--color-line)]" title={`${m.name}: ${m.look}`}>
                  <MovePreview id={m.id} cat={m.cat} className="block aspect-[16/10] w-full" />
                  <div className="flex items-center gap-1 px-1 py-0.5"><span className="h-1 w-1 shrink-0 rounded-full" style={{ background: catColor(m.cat) }} /><span className="truncate text-[9.5px] text-dim">{m.name}</span></div>
                </div>); })}
            </div>
          ) : (
            <div className="px-1 pb-0.5 text-[11.5px] text-mute">Pick After Effects-grade moves and seams with live previews, or roll a concept.</div>
          )}
        </button>
      </section>

      {/* Make it yours */}
      <section className="rounded-[16px] bg-white/[.02] shadow-[0_0_0_1px_var(--color-line)]">
        <button onClick={() => p.setMore(!p.more)} className="flex w-full items-center gap-2 px-4 py-3 text-left">
          <Palette size={15} className="text-marigold" />
          <span className="flex-1 text-[13px] font-semibold">Make it yours</span>
          {active.length > 0
            ? <span className="truncate text-[11px] text-marigold-hi">{active.join(" · ")}</span>
            : <span className="text-[11px] text-mute">palette · type · style · brand · language · tags · switches</span>}
          <ChevronDown size={15} className={clsx("text-mute transition-transform duration-200", p.more && "rotate-180")} />
        </button>
        <AnimatePresence initial={false}>
          {p.more && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.24, ease: [0.23, 1, 0.32, 1] }} className="overflow-hidden">
              <div className="flex flex-col gap-5 px-4 pt-1 pb-4">
                <div>
                  <Label hint="Hex codes or names, e.g. #FF4F1F, cobalt, cream">Palette</Label>
                  <div className="mb-2 flex flex-wrap gap-1.5">
                    <Chip on={!s.palette} onClick={() => set("palette", "")}>Auto</Chip>
                    {palettes.map((x) => (
                      <button key={x.label} onClick={() => set("palette", x.value)} title={x.value}
                        className={clsx("press flex h-8 items-center gap-2 rounded-full pr-3 pl-1.5 text-[12px] transition-colors",
                          s.palette === x.value ? "bg-peacock/15 text-peacock-hi shadow-[0_0_0_1px_rgb(34_199_181/.4)]" : "bg-white/[.04] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:text-fg")}>
                        <Swatches colors={x.colors} />{x.label}
                      </button>
                    ))}
                  </div>
                  <div className="field flex h-9 items-center gap-2 px-3">
                    {hexes(s.palette).length > 0 && <Swatches colors={hexes(s.palette)} />}
                    <input value={s.palette} onChange={(e) => set("palette", e.target.value)} placeholder="Custom palette…" className="min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-mute" />
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <PillMenu side="bottom" title="Typeface" icon={<Type size={14} />} value={s.typeface} onChange={(v) => set("typeface", v)}
                      label={s.typeface === "auto" ? "Type: auto" : meta?.typefaces.find((f) => f.key === s.typeface)?.family ?? s.typeface}
                      options={[{ value: "auto", label: "Auto", hint: "From the style card, or Claude's pick" }, ...(meta?.typefaces ?? []).map((f) => ({ value: f.key, label: f.family, hint: f.note }))]} />
                  <PillMenu side="bottom" title="Style card" icon={<Sparkles size={14} />} value={s.style} onChange={(v) => set("style", v)}
                    label={s.style === "auto" ? "Style: fresh" : meta?.styles.find((x) => x.id === s.style)?.name ?? s.style}
                    options={[{ value: "auto", label: "Fresh pick", hint: "Far from your last videos (motion-director)" },
                      ...(meta?.styles ?? []).map((x) => ({ value: x.id, label: <span className="flex items-center gap-2"><Swatches colors={x.palettes[0]} size={11} />{x.name}{recent.has(x.id) && <span className="text-[10px] text-rose">used recently</span>}</span>, hint: x.best_for }))]} />
                  <PillMenu side="bottom" title="Brand kit" icon={<Star size={14} />} value={s.brand} onChange={(v) => set("brand", v)}
                    label={brand ? brand.name : "No brand"}
                    options={[{ value: "", label: "No brand" }, ...(meta?.brands ?? []).map((b) => ({ value: b.id, label: <span className="flex items-center gap-2"><Swatches colors={Object.values(b.colors)} size={11} />{b.name}</span>, hint: b.notes?.slice(0, 70) }))]} />
                  <PillMenu side="bottom" title="On-screen language" icon={<Languages size={14} />} value={s.lang} onChange={(v: LabLang) => set("lang", v)}
                    label={{ en: "English", hi: "हिन्दी", te: "తెలుగు" }[s.lang]}
                    options={[{ value: "en", label: "English" }, { value: "hi", label: "हिन्दी", hint: "Hindi · Noto Sans Devanagari" }, { value: "te", label: "తెలుగు", hint: "Telugu · Noto Sans Telugu" }]} />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label>Must include</Label>
                    <input value={s.must} onChange={(e) => set("must", e.target.value)} placeholder="Real names, features, numbers, lines" className="field h-9 w-full px-3 text-[13px] placeholder:text-mute" />
                  </div>
                  <div>
                    <Label>Avoid</Label>
                    <input value={s.avoid} onChange={(e) => set("avoid", e.target.value)} placeholder="Anything you never want to see" className="field h-9 w-full px-3 text-[13px] placeholder:text-mute" />
                  </div>
                </div>

                <div>
                  <Label hint="What the piece should feature">Prompt Motion tags</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {PM_TAGS.map((t) => (
                      <Chip key={t} on={s.tags.includes(t)} onClick={() => set("tags", s.tags.includes(t) ? s.tags.filter((x) => x !== t) : [...s.tags, t])}>
                        {t}<span className="text-mute tnum">{meta?.refs.tags[t] ?? ""}</span>
                      </Chip>
                    ))}
                  </div>
                </div>

                <div className="-mx-3 grid grid-cols-2">
                  <Switch checked={s.soundtrack} onChange={(v) => set("soundtrack", v)} label="Soundtrack" hint="Scored to the beat, SFX on hits" />
                  <Switch checked={s.voiceover} onChange={(v) => set("voiceover", v)} label="Voiceover" hint="Writes the VO lines" />
                  <Switch checked={s.loop} onChange={(v) => set("loop", v)} label="Seamless loop" hint="Last frame = first frame" />
                  <Switch checked={s.storyboard} onChange={(v) => set("storyboard", v)} label="Storyboard first" hint="Then builds without asking" />
                  <Switch checked={s.banTells} onChange={(v) => set("banTells", v)} label="Ban AI giveaways" hint="HUD corners, glows, crossfades…" />
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {/* Context */}
      <section>
        <Label hint="Toggle what goes into Claude's brief">Claude will use</Label>
        <div className="flex flex-wrap gap-1.5">
          {ctxItems.filter((c) => c.show !== false).map((c) => (
            <Chip key={c.id} title={c.hint} on={p.context[c.id]} onClick={() => p.setContext((x) => ({ ...x, [c.id]: !x[c.id] }))}>{c.label}</Chip>
          ))}
        </div>
      </section>

      {/* Live template */}
      <section className="rounded-[16px] bg-white/[.02] shadow-[0_0_0_1px_var(--color-line)]">
        <button onClick={() => p.setPreview(!p.preview)} className="flex w-full items-center gap-2 px-4 py-3 text-left">
          <Zap size={15} className="text-peacock" />
          <span className="flex-1 text-[13px] font-semibold">Live template</span>
          <span className="text-[11px] text-mute">updates as you change fields · {words(p.draftText)} words</span>
          <ChevronDown size={15} className={clsx("text-mute transition-transform duration-200", p.preview && "rotate-180")} />
        </button>
        {p.preview && <div className="border-t border-line px-4 py-3"><PromptText text={p.draftText} /></div>}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- Prompt
function PromptPane(p: {
  run: Run | null; thread: LabThread | null; active?: LabThread["versions"][number]; activeN: number; setActiveN: (n: number) => void;
  localDraft: string | null; shownText: string; shownMeta?: LabThread["versions"][number]["meta"]; need: string; tags: string[];
  craft: (op: "new" | "refine" | "variation", instruction?: string) => void; copy: (t?: string) => void; download: () => void;
  sendToCreate: () => void; saveEdit: (t: string) => Promise<void>; models: { id: string; name: string }[]; target: TargetId;
  onBack: () => void; onCancel: () => void; onDismissError: () => void;
}) {
  const { run, thread, active, shownMeta } = p;
  const [editing, setEditing] = useState<string | null>(null);
  const [ask, setAsk] = useState("");
  const [refs, setRefs] = useState<LabRef[]>([]);
  const [now, setNow] = useState(Date.now());
  useEffect(() => { lab.refs(p.need, p.tags).then((r) => setRefs(r.slice(0, 4))).catch(() => {}); }, [p.need, p.tags]);
  useEffect(() => { if (!run || run.error) return; const t = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(t); }, [run]);
  useEffect(() => setEditing(null), [p.activeN, p.localDraft, run?.jobId]);

  const live = !!run && !run.error;
  const secs = run ? Math.max(0, Math.round((now - run.started) / 1000)) : 0;
  const status = !run ? null : run.phase === "thinking" ? `Thinking through the concept${run.think ? ` · ${kTok(run.think)} tokens` : ""}` : run.phase === "tool" ? `Reading ${run.tools[run.tools.length - 1] ?? "references"}`
    : run.phase === "writing" && run.text.includes("<<<PROMPT") ? "Writing the prompt" : "Gathering your studio's context";
  const slow = live && !run!.text.includes("<<<PROMPT") && secs > 75;
  const modelName = (id?: string | null) => p.models.find((m) => m.id === id)?.name ?? id ?? "";

  if (!run && !p.shownText) {
    return (
      <div className="flex flex-col items-center gap-3 px-8 py-24 text-center">
        <div className="grid h-12 w-12 place-items-center rounded-2xl bg-white/[.04] text-mute shadow-[0_0_0_1px_var(--color-line)]"><Wand2 size={20} /></div>
        <div className="font-display text-lg font-semibold">No prompt yet</div>
        <div className="max-w-sm text-sm text-dim">Write a brief, then press Craft prompt, or Instant for an offline template fill.</div>
        <button onClick={p.onBack} className="press mt-2 rounded-full bg-white/[.06] px-4 py-2 text-[13px] text-fg hover:bg-white/[.1]">Write a brief</button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4 px-5 pt-5 pb-8">
      {/* Title + versions */}
      <div>
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <div className="font-display text-[22px] leading-tight font-semibold tracking-[-0.02em]">
              {live ? (run!.op === "refine" ? "Refining…" : run!.op === "variation" ? "New variation…" : "Crafting your prompt…") : shownMeta?.title || thread?.title || "Prompt"}
            </div>
            {!live && shownMeta?.concept && <div className="mt-1 text-[13px] text-dim italic">“{shownMeta.concept}”</div>}
          </div>
          {thread && thread.versions.length > 1 && !live && (
            <div className="flex shrink-0 flex-wrap justify-end gap-1">
              {thread.versions.map((v) => (
                <button key={v.n} onClick={() => p.setActiveN(v.n)} title={`${v.op}${v.instruction ? `: ${v.instruction}` : ""}`}
                  className={clsx("press h-7 rounded-full px-2.5 font-mono text-[11px]", (active?.n === v.n) ? "bg-white/[.1] text-fg shadow-[0_0_0_1px_var(--color-line-strong)]" : "text-mute hover:text-dim")}>
                  v{v.n}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
          {live ? (
            <span className="flex items-center gap-2 rounded-full bg-peacock/10 px-2.5 py-1 text-peacock-hi shadow-[0_0_0_1px_rgb(34_199_181/.3)]">
              <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-peacock" />{status}<span className="font-mono text-mute tnum">{secs}s</span>
            </span>
          ) : p.localDraft !== null ? (
            <span className="rounded-full bg-white/[.06] px-2.5 py-1 text-dim">Instant template · offline · not saved</span>
          ) : active && (
            <>
              <span className="rounded-full bg-white/[.06] px-2.5 py-1 text-dim">{active.source === "claude" ? `Crafted by ${modelName(active.model)}${active.effort ? ` · ${active.effort}` : ""}` : active.source === "edited" ? "Edited by you" : "Template"}</span>
              {active.duration_ms ? <span className="rounded-full bg-white/[.04] px-2.5 py-1 font-mono text-mute tnum">{(active.duration_ms / 1000).toFixed(0)}s</span> : null}
              {shownMeta?.style && <span className="rounded-full bg-marigold/10 px-2.5 py-1 text-marigold-hi">{shownMeta.style}</span>}
              {(shownMeta?.tags ?? []).slice(0, 3).map((t) => <span key={t} className="rounded-full bg-white/[.04] px-2.5 py-1 text-mute">{t}</span>)}
            </>
          )}
          {live && run!.tools.length > 0 && <span className="truncate text-mute">read {run!.tools.join(", ")}</span>}
        </div>
      </div>

      {slow && (
        <div className="rounded-[14px] bg-white/[.03] px-3.5 py-2.5 text-[12px] leading-relaxed text-dim shadow-[0_0_0_1px_var(--color-line)]">
          Claude is still thinking{run!.think ? <> (<span className="font-mono text-fg tnum">{kTok(run!.think)}</span> tokens so far)</> : null}.
          {run!.effort && EFFORT_TIME[run!.effort] ? <> Effort <span className="text-fg">{EFFORT_LABEL[run!.effort] ?? run!.effort}</span> usually takes {EFFORT_TIME[run!.effort]}.</> : null}
          {" "}You can close this panel: it keeps going and saves to your Library. For faster prompts, use Balanced effort.
        </div>
      )}

      {/* Error */}
      {run?.error && (
        <div className="rounded-[14px] bg-rose/10 p-3.5 text-[13px] text-rose shadow-[0_0_0_1px_rgb(255_77_106/.35)]">
          <div className="mb-1 font-semibold">Claude didn't finish</div>
          <div className="font-mono text-[11.5px] whitespace-pre-wrap text-rose/80">{run.error}</div>
          <button onClick={p.onDismissError} className="press mt-2 rounded-full bg-white/[.06] px-3 py-1 text-[12px] text-fg">Dismiss</button>
        </div>
      )}

      {/* The prompt */}
      <div className="relative overflow-hidden rounded-[18px] bg-[#0b0b11] shadow-[0_0_0_1px_var(--color-line-strong),0_20px_50px_-24px_rgb(0_0_0/.9)]">
        {live && <div className="pointer-events-none absolute inset-x-0 top-0 h-[2px] overflow-hidden"><div className="sheen h-full w-2/5 bg-gradient-to-r from-transparent via-peacock to-transparent" /></div>}
        <div className="flex items-center gap-1 border-b border-line px-3 py-2">
          <span className="flex-1 pl-1 font-mono text-[11px] text-mute tnum">{words(p.shownText)} words · ≈{Math.round(strip(p.shownText).length / 3.8)} tokens</span>
          {!live && editing === null && (
            <>
              <IconBtn title="Edit by hand" onClick={() => setEditing(p.shownText)}><PenLine size={14} /></IconBtn>
              <IconBtn title="Download .md" onClick={p.download}><Download size={14} /></IconBtn>
              <button onClick={() => p.copy()} className="press btn-primary flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[12.5px] font-semibold"><Copy size={13} /> Copy prompt</button>
            </>
          )}
          {live && <button onClick={p.onCancel} className="press flex h-8 items-center gap-1.5 rounded-full bg-white/[.06] px-3 text-[12px] text-dim hover:text-fg"><Square size={11} fill="currentColor" /> Stop</button>}
        </div>
        <div className="max-h-[52vh] overflow-y-auto px-4 py-3.5">
          {editing !== null ? (
            <textarea value={editing} onChange={(e) => setEditing(e.target.value)} autoFocus spellCheck={false}
              className="block min-h-[40vh] w-full resize-y bg-transparent font-mono text-[12.5px] leading-relaxed text-fg outline-none" />
          ) : null}
          {editing !== null ? (
            <div className="mt-2 text-[11px] text-mute">⟦ ⟧ marks the fields that get highlighted; they're removed when you copy.</div>
          ) : p.shownText ? <PromptText text={p.shownText} streaming={live} /> : (
            <div className="flex flex-col gap-2 py-2">{[92, 78, 85, 60, 88, 70].map((w, i) => <div key={i} className="h-3 rounded bg-white/[.05]" style={{ width: `${w}%` }} />)}</div>
          )}
        </div>
        {editing !== null && (
          <div className="flex justify-end gap-2 border-t border-line px-3 py-2">
            <button onClick={() => setEditing(null)} className="press rounded-full px-3 py-1.5 text-[12px] text-dim hover:text-fg">Cancel</button>
            <button onClick={() => p.saveEdit(editing).then(() => setEditing(null)).catch((e) => toast.error(String(e)))} className="press rounded-full bg-white/[.1] px-3.5 py-1.5 text-[12px] font-semibold text-fg">Save as new version</button>
          </div>
        )}
      </div>

      {!live && p.shownText && (
        <>
          {/* Use it */}
          <div className="flex flex-wrap items-center gap-2">
            {p.localDraft !== null ? (
              <>
                <button onClick={() => p.craft("new")} className="press btn-primary flex h-9 items-center gap-1.5 rounded-full px-4 text-[13px] font-semibold"><Wand2 size={14} /> Make it unique with Claude</button>
                <button onClick={() => p.saveEdit(p.localDraft!)} className="press h-9 rounded-full bg-white/[.06] px-3.5 text-[13px] text-dim hover:text-fg">Save to library</button>
              </>
            ) : (
              <button onClick={() => p.craft("variation")} className="press flex h-9 items-center gap-1.5 rounded-full bg-peacock/15 px-3.5 text-[13px] font-medium text-peacock-hi shadow-[0_0_0_1px_rgb(34_199_181/.35)] hover:bg-peacock/25"><Shuffle size={14} /> New variation</button>
            )}
            <button onClick={p.sendToCreate} title="Load into the Create composer and let FreeFrame make it here"
              className="press flex h-9 items-center gap-1.5 rounded-full bg-white/[.06] px-3.5 text-[13px] text-dim hover:bg-white/[.1] hover:text-fg"><Send size={13} /> Make it in FreeFrame</button>
            <span className="ml-auto text-[11.5px] text-mute">Best on <span className="text-dim">{shownMeta?.run_on?.model ?? "Opus 5.5"}</span> · effort <span className="text-dim">{shownMeta?.run_on?.effort ?? "max"}</span></span>
          </div>

          {/* Refine */}
          {p.localDraft === null && (
            <div className="rounded-[16px] bg-white/[.02] p-3 shadow-[0_0_0_1px_var(--color-line)]">
              <form className="flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); if (ask.trim()) { p.craft("refine", ask.trim()); setAsk(""); } }}>
                <input value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Ask for a change… “make the hook a shock cut”, “use the Rydon orange”"
                  className="field h-9 min-w-0 flex-1 px-3 text-[13px] placeholder:text-mute" />
                <button type="submit" disabled={!ask.trim()} className="press flex h-9 items-center gap-1.5 rounded-full bg-white/[.08] px-3.5 text-[13px] font-medium text-fg disabled:opacity-40"><Wand2 size={13} /> Refine</button>
              </form>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {REFINES.map((r) => (
                  <button key={r.label} onClick={() => p.craft("refine", r.say)} className="press rounded-full bg-white/[.04] px-2.5 py-1 text-[11.5px] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.07] hover:text-fg">{r.label}</button>
                ))}
              </div>
            </div>
          )}

          {/* Quality checks: the playbook's 10-point rubric, self-checked by Claude before answering */}
          {shownMeta?.checks && Object.keys(shownMeta.checks).length > 0 && (() => {
            const c = shownMeta.checks!, keys = Object.keys(c), ok = keys.filter((k) => c[k]).length;
            const LBL: Record<string, string> = { on_screen: "Real on screen", concept: "One concept", quality_bar: "Quality bar", look: "Look", timing: "Beat timing",
              chain: "Event chain", build: "Specific tricks", banned: "Banned line", ending: "Ending", economy: "Economy" };
            return (
              <div>
                <Label hint={<span className={ok === keys.length ? "text-peacock-hi" : "text-marigold-hi"}>{ok}/{keys.length} pass</span>}>Quality checks</Label>
                <div className="flex flex-wrap gap-1.5">
                  {keys.map((k) => (
                    <span key={k} className={clsx("flex items-center gap-1 rounded-full px-2.5 py-1 text-[11.5px]", c[k] ? "bg-peacock/10 text-peacock-hi" : "bg-rose/10 text-rose")}>
                      {c[k] ? <Check size={12} /> : <X size={12} />}{LBL[k] ?? k}
                    </span>
                  ))}
                </div>
              </div>
            );
          })()}

          {/* What it does */}
          {!!shownMeta?.what_it_does?.length && (
            <div>
              <Label>What this prompt does</Label>
              <ul className="grid gap-1.5">
                {shownMeta.what_it_does.map((w, i) => (
                  <li key={i} className="flex gap-2 text-[13px] text-dim"><Check size={14} className="mt-0.5 shrink-0 text-peacock" />{w}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {/* References */}
      {refs.length > 0 && (
        <div>
          <Label hint="prompt-motion.com · open one to compare">Related in the Prompt Motion gallery</Label>
          <div className="grid grid-cols-4 gap-2">
            {refs.map((r) => (
              <a key={r.url} href={r.url} target="_blank" rel="noopener noreferrer" className="press group relative block overflow-hidden rounded-[12px] bg-black shadow-[0_0_0_1px_var(--color-line)]">
                {r.thumb && <img src={r.thumb} alt="" loading="lazy" className="aspect-video w-full object-cover opacity-85 transition-opacity duration-200 group-hover:opacity-100" />}
                <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent px-2 pt-5 pb-1.5">
                  <div className="truncate text-[10.5px] font-medium">{r.title}</div>
                </div>
                <ExternalLink size={11} className="absolute top-1.5 right-1.5 text-fg opacity-0 transition-opacity group-hover:opacity-100" />
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function IconBtn({ title, onClick, children }: { title: string; onClick: () => void; children: ReactNode }) {
  return <button title={title} onClick={onClick} className="press grid h-8 w-8 place-items-center rounded-full text-mute hover:bg-white/[.06] hover:text-fg">{children}</button>;
}

// ---------------------------------------------------------------- Library
function LibraryPane({ items, onOpen, onChanged }: { items: LabThreadSummary[]; onOpen: (id: string) => void; onChanged: () => void }) {
  const [q, setQ] = useState("");
  const [confirm, setConfirm] = useState<string | null>(null);
  const list = items.filter((x) => !q.trim() || `${x.title} ${x.need} ${x.concept ?? ""}`.toLowerCase().includes(q.toLowerCase()));
  if (!items.length) {
    return (
      <div className="flex flex-col items-center gap-3 px-8 py-24 text-center">
        <div className="grid h-12 w-12 place-items-center rounded-2xl bg-white/[.04] text-mute shadow-[0_0_0_1px_var(--color-line)]"><Library size={20} /></div>
        <div className="font-display text-lg font-semibold">Your prompt library</div>
        <div className="max-w-sm text-sm text-dim">Every prompt Claude crafts is saved here with all its versions, and new prompts avoid repeating these concepts.</div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3 px-5 pt-5 pb-8">
      <div className="field flex h-9 items-center gap-2 px-3">
        <Search size={14} className="text-mute" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search prompts…" className="min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-mute" />
      </div>
      {list.map((x, i) => {
        const T = TEMPLATES.find((t) => t.id === x.template) ?? TEMPLATES[0];
        return (
          <div key={x.id} className="rise card group relative cursor-pointer p-3.5 pr-20 hover:bg-white/[.03]" style={{ animationDelay: `${Math.min(i, 8) * 30}ms` }} onClick={() => onOpen(x.id)}>
            <div className="flex items-center gap-2">
              <T.icon size={14} className="shrink-0 text-marigold" />
              <span className="truncate text-[14px] font-semibold">{x.title}</span>
            </div>
            {x.concept && <div className="mt-0.5 truncate text-[12px] text-dim italic">“{x.concept}”</div>}
            <div className="mt-1 line-clamp-2 text-[12px] text-mute">{x.preview}</div>
            <div className="mt-2 flex items-center gap-2 text-[11px] text-mute">
              <span>{T.name}</span>·<span>{TARGETS.find((t) => t.id === x.target)?.name ?? x.target}</span>·<span>{x.versions} version{x.versions === 1 ? "" : "s"}</span>·<span>{ago(x.updated)}</span>
            </div>
            <div className="absolute top-3 right-3 flex gap-0.5" onClick={(e) => e.stopPropagation()}>
              <IconBtn title={x.starred ? "Unstar" : "Star"} onClick={() => lab.patch(x.id, { starred: !x.starred }).then(onChanged)}>
                <Star size={14} className={x.starred ? "fill-marigold text-marigold" : ""} />
              </IconBtn>
              {confirm === x.id ? (
                <button onClick={() => lab.remove(x.id).then(() => { setConfirm(null); onChanged(); })} className="press h-8 rounded-full bg-rose/15 px-2.5 text-[11px] font-semibold text-rose">Delete?</button>
              ) : (
                <IconBtn title="Delete" onClick={() => { setConfirm(x.id); setTimeout(() => setConfirm((c) => (c === x.id ? null : c)), 2500); }}><Trash2 size={14} /></IconBtn>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
