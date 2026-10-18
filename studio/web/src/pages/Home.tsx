import NumberFlow from "@number-flow/react";
import clsx from "clsx";
import { ArrowRight, Clock, Film, Scissors, Upload, Wand2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, LANG_META, type Lang, type Project } from "../api";
import { bytes, tc } from "../lib";
import { useStore } from "../store";
import { Button, LangChip, Modal, TextCycle } from "../ui";

export function Home() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [renders, setRenders] = useState(0);
  const [drag, setDrag] = useState(false);
  const [upload, setUpload] = useState<{ name: string; p: number } | null>(null);
  const [prepFor, setPrepFor] = useState<Project | null>(null);
  const tick = useStore((s) => s.tick);
  const go = useStore((s) => s.go);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.projects().then(setProjects).catch(() => setProjects([]));
    api.renders().then((r) => setRenders(r.length)).catch(() => {});
  }, []);
  useEffect(load, [load, tick]);

  const onFiles = async (files: FileList | null) => {
    const f = files?.[0];
    if (!f) return;
    setUpload({ name: f.name, p: 0 });
    try {
      const p = await api.upload(f, (x) => setUpload({ name: f.name, p: x }));
      toast.success("Imported", { description: p.file });
      load();
      setPrepFor(p);
    } catch (e) {
      toast.error("Import failed", { description: String(e) });
    } finally {
      setUpload(null);
    }
  };

  const minutes = (projects ?? []).reduce((a, p) => a + p.duration, 0) / 60;

  return (
    <div
      className="relative h-full overflow-y-auto"
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={(e) => e.currentTarget === e.target && setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); onFiles(e.dataTransfer.files); }}
    >
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-line">
        <div className="pointer-events-none absolute inset-0">
          <div className="aurora-a absolute -top-1/2 left-[-10%] h-[160%] w-[70%] rounded-full opacity-60 blur-[90px]" style={{ background: "radial-gradient(closest-side, rgb(255 138 31 / .55), transparent)" }} />
          <div className="aurora-b absolute -top-1/3 right-[-15%] h-[150%] w-[65%] rounded-full opacity-50 blur-[100px]" style={{ background: "radial-gradient(closest-side, rgb(34 199 181 / .45), transparent)" }} />
          <div className="absolute inset-0 bg-[linear-gradient(to_bottom,transparent,var(--color-ink))]" />
          <div className="absolute inset-0 opacity-[.07] [background-image:linear-gradient(rgb(255_255_255/.6)_1px,transparent_1px),linear-gradient(90deg,rgb(255_255_255/.6)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_70%)]" />
        </div>

        <div className="relative mx-auto max-w-[1280px] px-10 pt-16 pb-12">
          <div className="rise mb-5 inline-flex items-center gap-2 rounded-full bg-white/[.05] px-3 py-1 text-[12px] font-medium text-dim shadow-[0_0_0_1px_var(--color-line)]">
            <span className="h-1.5 w-1.5 rounded-full bg-peacock shadow-[0_0_8px_var(--color-peacock)]" />
            Runs on your GPU · no uploads · no credits
          </div>
          <h1 className="rise font-display text-[64px] leading-[0.98] font-bold tracking-[-0.035em]" style={{ animationDelay: "60ms" }}>
            Raw footage in.
            <br />
            <span className="text-gradient">Post-ready</span> out.
          </h1>
          <p className="rise mt-5 flex items-baseline gap-2 text-[19px] text-dim" style={{ animationDelay: "120ms" }}>
            Reels, Shorts and YouTube edits in
            <TextCycle className="font-semibold text-fg" words={["English", "हिन्दी", "తెలుగు"]} />
            — edited by Claude, rendered offline.
          </p>

          <div className="rise mt-8 flex items-center gap-3" style={{ animationDelay: "180ms" }}>
            <Button variant="primary" size="lg" onClick={() => fileRef.current?.click()}>
              <Upload size={18} /> Import footage
            </Button>
            <span className="text-sm text-mute">or drop a video anywhere</span>
            <input ref={fileRef} type="file" accept="video/*" hidden onChange={(e) => onFiles(e.target.files)} />
          </div>

          <div className="rise mt-12 grid max-w-[760px] grid-cols-3 gap-3" style={{ animationDelay: "240ms" }}>
            <Stat icon={<Scissors size={16} />} label="Projects" value={projects?.length ?? 0} />
            <Stat icon={<Film size={16} />} label="Renders" value={renders} />
            <Stat icon={<Clock size={16} />} label="Minutes of footage" value={Math.round(minutes * 10) / 10} />
          </div>
        </div>
      </section>

      {/* Projects */}
      <section className="mx-auto max-w-[1280px] px-10 py-10">
        <div className="mb-5 flex items-end justify-between">
          <h2 className="font-display text-2xl font-semibold tracking-[-0.02em]">Projects</h2>
          <span className="text-sm text-mute">{projects ? `${projects.length} in input/` : ""}</span>
        </div>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(290px,1fr))] gap-5">
          {upload && (
            <div className="card relative grid aspect-video place-items-center overflow-hidden">
              <div className="text-center">
                <div className="text-sm font-medium">{upload.name}</div>
                <div className="mt-1 font-mono text-xs text-mute tnum">{Math.round(upload.p * 100)}%</div>
              </div>
              <div className="absolute inset-x-0 bottom-0 h-1 bg-white/5">
                <div className="h-full origin-left bg-marigold transition-transform duration-200" style={{ transform: `scaleX(${upload.p})` }} />
              </div>
            </div>
          )}
          {projects?.map((p, i) => (
            <ProjectCard key={p.id} p={p} index={i} onOpen={() => (p.prepped ? go({ page: "project", id: p.id }) : setPrepFor(p))} />
          ))}
          {projects?.length === 0 && !upload && (
            <button onClick={() => fileRef.current?.click()} className="press card col-span-full grid place-items-center py-16 text-center hover:bg-white/[.02]">
              <Upload className="mb-3 text-marigold" />
              <div className="font-display text-lg font-semibold">Drop your first video</div>
              <div className="text-sm text-mute">mp4 · mov · mkv · webm</div>
            </button>
          )}
        </div>
      </section>

      {/* Drop overlay */}
      <div
        className={clsx(
          "pointer-events-none fixed inset-0 z-30 grid place-items-center bg-ink/70 backdrop-blur-sm transition-opacity duration-200",
          drag ? "opacity-100" : "opacity-0",
        )}
      >
        <div className="grid h-64 w-[520px] place-items-center rounded-[28px] border-2 border-dashed border-marigold/70 bg-marigold/[.06] text-center shadow-[0_0_80px_-10px_rgb(255_138_31/.5)]">
          <div>
            <Upload className="mx-auto mb-3 text-marigold" size={28} />
            <div className="font-display text-2xl font-semibold">Drop to import</div>
            <div className="text-sm text-dim">It stays on this PC</div>
          </div>
        </div>
      </div>

      <PrepDialog project={prepFor} onClose={() => setPrepFor(null)} />
    </div>
  );
}

function Stat({ icon, label, value }: { icon: React.ReactNode; label: string; value: number }) {
  return (
    <div className="glass rounded-2xl px-4 py-3.5">
      <div className="flex items-center gap-2 text-[12px] font-medium text-mute">{icon}{label}</div>
      <div className="mt-1 font-display text-[30px] font-semibold tracking-[-0.02em] tnum">
        <NumberFlow value={value} />
      </div>
    </div>
  );
}

function ProjectCard({ p, index, onOpen }: { p: Project; index: number; onOpen: () => void }) {
  const vid = useRef<HTMLVideoElement>(null);
  const [hover, setHover] = useState(false);
  return (
    <button
      onClick={onOpen}
      onMouseEnter={() => { setHover(true); vid.current?.play().catch(() => {}); }}
      onMouseLeave={() => { setHover(false); if (vid.current) { vid.current.pause(); vid.current.currentTime = 0; } }}
      className="rise press hover-lift card group overflow-hidden text-left"
      style={{ animationDelay: `${Math.min(index, 8) * 45}ms` }}
    >
      <div className="relative aspect-video overflow-hidden bg-black">
        <img src={p.thumb} alt="" className="absolute inset-0 h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]" style={{ transitionTimingFunction: "var(--ease-out)" }} />
        <video ref={vid} src={hover ? p.source : undefined} muted loop playsInline preload="none" className={clsx("absolute inset-0 h-full w-full object-cover transition-opacity duration-300", hover ? "opacity-100" : "opacity-0")} />
        <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />
        <div className="absolute top-3 left-3 flex gap-1.5">
          <LangChip lang={p.lang} />
        </div>
        <span className="absolute right-3 bottom-3 rounded-md bg-black/60 px-1.5 py-0.5 font-mono text-[11px] text-fg backdrop-blur-md tnum">{tc(p.duration, false)}</span>
        {!p.prepped && (
          <span className="absolute bottom-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-marigold px-2.5 py-1 text-[11px] font-semibold text-[#1a0d02]">
            <Wand2 size={12} /> Needs prep
          </span>
        )}
      </div>
      <div className="flex items-center justify-between gap-3 px-4 py-3.5">
        <div className="min-w-0">
          <div className="truncate font-medium">{p.id}</div>
          <div className="text-[12px] text-mute">
            {p.width}×{p.height} · {bytes(p.size)}
            {p.prepped && ` · ${p.plans.length} plan${p.plans.length === 1 ? "" : "s"}`}
            {p.renders > 0 && ` · ${p.renders} render${p.renders === 1 ? "" : "s"}`}
          </div>
        </div>
        <ArrowRight size={16} className="shrink-0 text-mute transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-marigold" />
      </div>
    </button>
  );
}

export function PrepDialog({ project, onClose }: { project: Project | null; onClose: () => void }) {
  const [lang, setLang] = useState<Lang>("te");
  const [prompt, setPrompt] = useState("");
  const track = useStore((s) => s.track);
  const go = useStore((s) => s.go);
  useEffect(() => { if (project?.lang) setLang(project.lang); }, [project]);

  const start = async () => {
    if (!project) return;
    try {
      const job = await api.prep(project.id, lang, prompt || undefined);
      track(job, (j) => j.status === "done" && go({ page: "project", id: project.id }));
      onClose();
    } catch (e) {
      toast.error("Could not start", { description: String(e) });
    }
  };

  return (
    <Modal open={!!project} onClose={onClose} width={560}>
      <div className="mb-1 font-display text-2xl font-semibold tracking-[-0.02em]">Prepare “{project?.id}”</div>
      <p className="mb-5 text-sm text-dim">Transcribes every word, tracks the speaker’s face and drafts a first cut for a Reel and a YouTube edit.</p>
      <div className="mb-2 text-[12px] font-medium uppercase tracking-[0.14em] text-mute">Spoken language</div>
      <div className="grid grid-cols-3 gap-2.5">
        {(Object.keys(LANG_META) as Lang[]).map((l) => (
          <button
            key={l}
            onClick={() => setLang(l)}
            className={clsx(
              "press relative rounded-2xl p-4 text-left transition-[box-shadow,background-color] duration-200",
              lang === l ? "bg-marigold/10 shadow-[0_0_0_1.5px_var(--color-marigold)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.05]",
            )}
          >
            <div className={clsx("font-display text-[34px] leading-none font-bold", lang === l ? "text-marigold-hi" : "text-dim")}>{LANG_META[l].glyph}</div>
            <div className="mt-3 text-sm font-semibold">{LANG_META[l].native}</div>
            <div className="text-[12px] text-mute">{LANG_META[l].name}</div>
          </button>
        ))}
      </div>
      <div className="mt-5 mb-2 text-[12px] font-medium uppercase tracking-[0.14em] text-mute">Names & jargon (optional)</div>
      <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="e.g. your channel name, Hyderabad, Gachibowli" className="field h-11 w-full px-3.5 text-sm" />
      <div className="mt-6 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" onClick={start}><Wand2 size={16} /> Start prep</Button>
      </div>
    </Modal>
  );
}
