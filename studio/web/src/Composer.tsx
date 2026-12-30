import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, AudioLines, Bookmark, Check, ChevronDown, Clapperboard, Film, Gauge, Image as ImageIcon, Languages, Megaphone, Mic, Paperclip, Scissors, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { api, LANG_META, studio, type Attachment, type Lang, type Mode, type ModelInfo, type StyleCard } from "./api";
import { Spinner } from "./ui";

export const MODES: { id: Mode; label: string; hint: string; icon: typeof Film }[] = [
  { id: "reel", label: "Reel / Short", hint: "9:16 · 15–60 s", icon: Clapperboard },
  { id: "shorts", label: "Podcast → Shorts", hint: "3–5 clips", icon: Scissors },
  { id: "youtube", label: "YouTube edit", hint: "16:9 · chapters", icon: Film },
  { id: "ad", label: "Motion ad", hint: "No footage", icon: Megaphone },
  { id: "voice", label: "Voiceover", hint: "Your voice", icon: Mic },
];

export const EFFORT_LABEL: Record<string, string> = { low: "Fast", medium: "Balanced", high: "Thorough", xhigh: "Deep", max: "Max" };

let modelsCache: { models: ModelInfo[]; efforts: string[] } | null = null;
export function useModels() {
  const [m, setM] = useState(modelsCache);
  useEffect(() => { if (!modelsCache) studio.models().then((r) => { modelsCache = r; setM(r); }).catch(() => {}); }, []);
  return m;
}

/** Remembered composer preferences (per viewer convenience only). */
const pref = {
  get: (k: string, d: string) => { try { return localStorage.getItem(`ff.${k}`) ?? d; } catch { return d; } },
  set: (k: string, v: string) => { try { localStorage.setItem(`ff.${k}`, v); } catch { /* private mode */ } },
};

/** Pill that opens an origin-aware menu (scales from its trigger, 180 ms ease-out). */
export function PillMenu<T extends string>({ icon, label, value, options, onChange, align = "left", side = "top", title, className }: {
  icon: ReactNode; label: ReactNode; value: T; title: string; align?: "left" | "right"; side?: "top" | "bottom"; className?: string;
  options: { value: T; label: ReactNode; hint?: ReactNode }[]; onChange: (v: T) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("mousedown", close);
    window.addEventListener("keydown", esc);
    return () => { window.removeEventListener("mousedown", close); window.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div ref={ref} className="relative" data-menu-open={open || undefined}>
      <button type="button" title={title} onClick={() => setOpen(!open)}
        className={clsx("press flex h-9 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium transition-colors",
          open ? "bg-white/[.12] text-fg" : "bg-white/[.06] text-dim hover:bg-white/[.09] hover:text-fg", className)}>
        <span className="text-mute">{icon}</span>{label}<ChevronDown size={13} className="text-mute" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, transform: "scale(0.96) translateY(4px)" }}
            animate={{ opacity: 1, transform: "scale(1) translateY(0px)" }}
            exit={{ opacity: 0, transform: "scale(0.98)", transition: { duration: 0.12 } }}
            transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
            style={{ transformOrigin: `${side === "top" ? "bottom" : "top"} ${align}` }}
            className={clsx("absolute z-50 max-h-[340px] min-w-[230px] overflow-y-auto rounded-2xl bg-[#13131b] p-1.5 shadow-[0_0_0_1px_var(--color-line-strong),0_24px_60px_-12px_rgb(0_0_0/.9)]",
              side === "top" ? "bottom-[calc(100%+8px)]" : "top-[calc(100%+8px)]", align === "left" ? "left-0" : "right-0")}
          >
            <div className="px-2.5 pt-1.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-mute">{title}</div>
            {options.map((o) => (
              <button key={o.value} type="button" onClick={() => { onChange(o.value); setOpen(false); }}
                className="flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left hover:bg-white/[.06]">
                <span className="min-w-0 flex-1">
                  <span className="block text-[13px] font-medium text-fg">{o.label}</span>
                  {o.hint && <span className="block text-[11px] text-mute">{o.hint}</span>}
                </span>
                {o.value === value && <Check size={14} className="text-marigold" />}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export interface ComposerValue { prompt: string; mode: Mode; lang: Lang | null; model: string; effort: string; attachments: Attachment[]; style: string | null }

export function Composer({ onSubmit, busy, compact, fixedMode, placeholder, seed }: {
  onSubmit: (v: ComposerValue) => Promise<void> | void; busy?: boolean; compact?: boolean; fixedMode?: boolean;
  placeholder?: string; seed?: { prompt?: string; mode?: Mode; n: number };
}) {
  const m = useModels();
  const [prompt, setPrompt] = useState("");
  const [mode, setMode] = useState<Mode>(() => pref.get("mode", "reel") as Mode);
  const [lang, setLang] = useState<Lang | "auto">(() => pref.get("lang", "auto") as Lang | "auto");
  const [model, setModel] = useState(() => pref.get("model", ""));
  const [effort, setEffort] = useState(() => pref.get("effort", "medium"));
  const [style, setStyle] = useState(() => pref.get("style", ""));
  const [styles, setStyles] = useState<StyleCard[]>([]);
  const [atts, setAtts] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState<{ name: string; p: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const ta = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { if (m && !m.models.some((x) => x.id === model)) setModel((m.models.find((x) => x.default) ?? m.models[0]).id); }, [m, model]);
  useEffect(() => { pref.set("mode", mode); }, [mode]);
  useEffect(() => { pref.set("lang", lang); }, [lang]);
  useEffect(() => { if (model) pref.set("model", model); }, [model]);
  useEffect(() => { pref.set("effort", effort); }, [effort]);
  useEffect(() => { pref.set("style", style); }, [style]);
  useEffect(() => { if (!fixedMode) api.styles().then((x) => setStyles(x.filter((y) => y.usable))).catch(() => {}); }, [fixedMode]);
  const styleOn = styles.some((x) => x.name === style) ? style : "";
  useEffect(() => {
    if (!seed) return;
    if (seed.prompt !== undefined) setPrompt(seed.prompt);
    if (seed.mode) setMode(seed.mode);
    requestAnimationFrame(() => ta.current?.focus());
  }, [seed]);
  useEffect(() => {
    const el = ta.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(el.scrollHeight, compact ? 160 : 240)}px`;
  }, [prompt, compact]);

  const addFiles = async (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) {
      setUploading({ name: f.name, p: 0 });
      try {
        const r = await studio.upload(f, (p) => setUploading({ name: f.name, p }));
        setAtts((a) => [...a, { kind: r.kind, path: r.path, file: r.file, thumb: r.kind === "video" ? r.thumb : r.kind === "image" ? `/media/${r.path}` : undefined, duration: r.duration }]);
        if (r.kind === "video" && mode === "ad") setMode("reel");
      } catch (e) {
        toast.error("Upload failed", { description: String(e) });
      }
    }
    setUploading(null);
  };

  const submit = async () => {
    if (!prompt.trim() || busy || uploading) return;
    await onSubmit({ prompt: prompt.trim(), mode, lang: lang === "auto" ? null : lang, model, effort, attachments: atts, style: styleOn || null });
    setPrompt("");
    setAtts([]);
  };

  const modelInfo = m?.models.find((x) => x.id === model);
  const ModeIcon = MODES.find((x) => x.id === mode)?.icon ?? Clapperboard;

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
      className={clsx(
        "composer relative rounded-[26px] p-2 transition-[box-shadow] duration-200",
        drag ? "shadow-[0_0_0_2px_var(--color-marigold),0_30px_80px_-20px_rgb(255_138_31/.5)]" : "",
      )}
    >
      <div className="rounded-[20px] bg-[#0c0c12]/90 px-4 pt-3.5 pb-2.5">
        {(atts.length > 0 || uploading) && (
          <div className="mb-3 flex flex-wrap gap-2">
            {atts.map((a, i) => (
              <div key={a.path} className="group relative flex h-14 items-center gap-2.5 overflow-hidden rounded-xl bg-white/[.05] pr-3 shadow-[0_0_0_1px_var(--color-line)]">
                <div className="grid h-14 w-14 place-items-center bg-black/50">
                  {a.thumb ? <img src={a.thumb} className="h-full w-full object-cover" alt="" /> : a.kind === "audio" ? <AudioLines size={18} className="text-peacock" /> : <ImageIcon size={18} className="text-mute" />}
                </div>
                <div className="max-w-[160px]">
                  <div className="truncate text-[12px] font-medium">{a.file}</div>
                  <div className="text-[11px] text-mute">{a.kind}{a.duration ? ` · ${Math.round(a.duration)}s` : ""}</div>
                </div>
                <button type="button" onClick={() => setAtts((x) => x.filter((_, k) => k !== i))} className="absolute top-1 right-1 grid h-5 w-5 place-items-center rounded-full bg-black/70 text-mute opacity-0 transition-opacity group-hover:opacity-100 hover:text-fg"><X size={11} /></button>
              </div>
            ))}
            {uploading && (
              <div className="relative flex h-14 items-center gap-2 overflow-hidden rounded-xl bg-white/[.05] px-3 text-[12px] text-dim shadow-[0_0_0_1px_var(--color-line)]">
                <Spinner className="text-marigold" /> {uploading.name} <span className="font-mono tnum text-mute">{Math.round(uploading.p * 100)}%</span>
                <div className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-marigold transition-transform" style={{ transform: `scaleX(${uploading.p})` }} />
              </div>
            )}
          </div>
        )}
        <textarea
          ref={ta}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
          rows={compact ? 1 : 2}
          placeholder={placeholder ?? "Describe the video you want… e.g. “Turn my Telugu podcast into 3 punchy reels with bold captions”"}
          className={clsx("w-full resize-none bg-transparent leading-relaxed outline-none placeholder:text-mute", compact ? "text-[14px]" : "text-[17px]")}
        />
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <button type="button" title="Attach footage, images or audio" onClick={() => fileRef.current?.click()}
            className="press grid h-9 w-9 place-items-center rounded-full bg-white/[.06] text-dim hover:bg-white/[.1] hover:text-fg">
            <Paperclip size={16} />
          </button>
          <input ref={fileRef} type="file" multiple hidden accept="video/*,image/*,audio/*" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          {!fixedMode && (
            <PillMenu title="What to make" icon={<ModeIcon size={14} />} label={MODES.find((x) => x.id === mode)?.label} value={mode} onChange={setMode}
              options={MODES.map((x) => ({ value: x.id, label: x.label, hint: x.hint }))} />
          )}
          {!fixedMode && styles.length > 0 && (
            <PillMenu title="Editing style" icon={<Bookmark size={14} className={styleOn ? "text-marigold" : undefined} />} label={styleOn ? `${styleOn} style` : "No style"} value={styleOn} onChange={setStyle}
              options={[{ value: "", label: "No style", hint: "Claude picks the look" }, ...styles.map((x) => ({ value: x.name, label: `${x.name} style`, hint: x.label }))]} />
          )}
          <PillMenu title="Language" icon={<Languages size={14} />} label={lang === "auto" ? "Auto" : LANG_META[lang].native} value={lang} onChange={setLang}
            options={[{ value: "auto" as const, label: "Auto-detect" }, ...(Object.keys(LANG_META) as Lang[]).map((l) => ({ value: l, label: LANG_META[l].native, hint: LANG_META[l].name }))]} />
          <PillMenu title="Claude model" icon={<Sparkles size={14} className="text-peacock" />} label={modelInfo?.name ?? "Model"} value={model} onChange={setModel}
            options={(m?.models ?? []).map((x) => ({ value: x.id, label: x.name, hint: x.tag }))} />
          <PillMenu title="Effort" icon={<Gauge size={14} />} label={EFFORT_LABEL[effort] ?? effort} value={effort} onChange={setEffort}
            options={(m?.efforts ?? ["low", "medium", "high"]).map((x) => ({ value: x, label: EFFORT_LABEL[x] ?? x, hint: x === "low" ? "Quick drafts" : x === "medium" ? "Good default" : x === "high" ? "More careful edits" : "Slowest, most thorough" }))} />
          <button type="button" onClick={submit} disabled={!prompt.trim() || busy || !!uploading}
            className={clsx("press btn-primary ml-auto flex h-10 items-center gap-2 rounded-full pr-4 pl-4 text-[14px] font-semibold disabled:opacity-40", compact && "h-9 w-9 justify-center !p-0")}>
            {busy ? <Spinner /> : <ArrowUp size={17} />}{!compact && (busy ? "Working" : "Generate")}
          </button>
        </div>
      </div>
    </div>
  );
}
