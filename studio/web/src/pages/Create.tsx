import clsx from "clsx";
import { ArrowRight, Clapperboard, Film, Map as MapIcon, Megaphone, Mic, Play, Scissors, Sparkles, Type, Wand2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, studio, type Mode, type Render, type SessionSummary } from "../api";
import { Composer, MODES, type ComposerValue } from "../Composer";
import { ago, tc } from "../lib";
import { useStore } from "../store";
import { TextCycle } from "../ui";

type Preset = { title: string; sub: string; mode: Mode; prompt: string; icon: typeof Film; art: string };
const PRESETS: Preset[] = [
  { title: "Viral Reel", sub: "Hook · bold captions · CTA", mode: "reel", icon: Clapperboard, art: "art-reel",
    prompt: "Make a punchy 30-second reel from my clip: strongest line first, bold-pop captions, callouts on key words, punch-in zooms, music bed, CTA at the end." },
  { title: "Podcast → Shorts", sub: "3–5 clips from one episode", mode: "shorts", icon: Scissors, art: "art-shorts",
    prompt: "Find the 3 best self-contained moments in this podcast and make a reel for each with hormozi-style captions." },
  { title: "Telugu Captions", sub: "Clean తెలుగు subtitles", mode: "youtube", icon: Type, art: "art-telugu",
    prompt: "Clean edit with Telugu captions in the clean style. Proofread names in the transcript before rendering." },
  { title: "YouTube Cut", sub: "Dead air out · chapters", mode: "youtube", icon: Film, art: "art-yt",
    prompt: "Clean YouTube edit: remove dead air, retakes and fillers, add a lower third for the speaker, and give me chapters + description." },
  { title: "Motion Ad", sub: "No footage needed", mode: "ad", icon: Megaphone, art: "art-ad",
    prompt: "Make a 20-second vertical motion-graphics ad for my product: animated headline, 3 benefit scenes, logo end card, upbeat beat with SFX on every reveal." },
  { title: "City Launch Map", sub: "India → state → city zoom", mode: "ad", icon: MapIcon, art: "art-map",
    prompt: "Make a 15-second launch ad that zooms India → Telangana → Hyderabad with a glowing pin and the headline 'Now live in Hyderabad'." },
  { title: "Voiceover", sub: "In your cloned voice", mode: "voice", icon: Mic, art: "art-voice",
    prompt: "Generate a 20-second Hindi voiceover in my voice for this script: " },
];

export function Create() {
  const go = useStore((s) => s.go);
  const track = useStore((s) => s.track);
  const tick = useStore((s) => s.tick);
  const [busy, setBusy] = useState(false);
  const [seed, setSeed] = useState<{ prompt?: string; mode?: Mode; n: number }>();
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [renders, setRenders] = useState<Render[]>([]);
  const top = useRef<HTMLDivElement>(null);
  const composerSeed = useStore((s) => s.composerSeed);
  const setLab = useStore((s) => s.setLab);

  // A prompt sent over from Prompt Lab lands in the composer.
  useEffect(() => {
    if (!composerSeed) return;
    setSeed({ ...composerSeed, n: Date.now() });
    useStore.getState().seedComposer(null);
  }, [composerSeed]);

  useEffect(() => {
    studio.sessions().then(setSessions).catch(() => {});
    api.renders().then(setRenders).catch(() => {});
  }, [tick]);

  const start = async (v: ComposerValue) => {
    setBusy(true);
    try {
      const r = await studio.start(v);
      track(r.job);
      go({ page: "session", id: r.session.id });
    } catch (e) {
      toast.error("Couldn't start", { description: String(e) });
    } finally { setBusy(false); }
  };

  return (
    <div className="h-full overflow-y-auto">
      {/* Stage */}
      <section ref={top} className="relative isolate overflow-hidden">
        <div className="pointer-events-none absolute inset-0 -z-10">
          <div className="aurora-a absolute -top-[40%] left-[5%] h-[120%] w-[55%] rounded-full opacity-50 blur-[110px]" style={{ background: "radial-gradient(closest-side, rgb(255 138 31 / .6), transparent)" }} />
          <div className="aurora-b absolute -top-[30%] right-[0%] h-[110%] w-[50%] rounded-full opacity-40 blur-[120px]" style={{ background: "radial-gradient(closest-side, rgb(34 199 181 / .5), transparent)" }} />
          <div className="aurora-a absolute top-[30%] left-[35%] h-[70%] w-[35%] rounded-full opacity-25 blur-[120px]" style={{ background: "radial-gradient(closest-side, rgb(110 107 255 / .6), transparent)", animationDelay: "-12s" }} />
          <div className="absolute inset-0 bg-[linear-gradient(to_bottom,transparent_40%,var(--color-ink))]" />
        </div>

        <div className="mx-auto flex max-w-[920px] flex-col items-center px-6 pt-[10vh] pb-14 text-center">
          <div className="rise mb-6 inline-flex items-center gap-2 rounded-full bg-white/[.06] px-3.5 py-1.5 text-[12px] font-medium text-dim shadow-[0_0_0_1px_var(--color-line)] backdrop-blur-md">
            <Sparkles size={13} className="text-peacock" /> Claude directs · your GPU renders · ₹0 per video
          </div>
          <h1 className="rise font-display text-[clamp(40px,6vw,76px)] leading-[0.95] font-bold tracking-[-0.04em]" style={{ animationDelay: "60ms" }}>
            What are we <span className="text-gradient">creating</span> today?
          </h1>
          <p className="rise mt-4 flex items-baseline justify-center gap-2 text-[17px] text-dim" style={{ animationDelay: "120ms" }}>
            Reels, Shorts, YouTube cuts and motion ads in
            <TextCycle className="min-w-[4.5em] text-left font-semibold text-fg" words={["English", "हिन्दी", "తెలుగు"]} />
          </p>
          <div className="rise mt-9 w-full text-left" style={{ animationDelay: "180ms" }}>
            <Composer onSubmit={start} busy={busy} seed={seed} />
          </div>
          <div className="rise mt-4 flex flex-wrap justify-center gap-2" style={{ animationDelay: "240ms" }}>
            {MODES.map((m) => (
              <button key={m.id} onClick={() => setSeed({ mode: m.id, n: Date.now() })}
                className="press flex items-center gap-1.5 rounded-full bg-white/[.04] px-3 py-1.5 text-[12px] text-dim shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.08] hover:text-fg">
                <m.icon size={13} /> {m.label}
              </button>
            ))}
            <button onClick={() => setLab(true)} title="Craft a Prompt Motion-style prompt you can copy and use anywhere"
              className="press lab-launch flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[12px] font-medium text-fg">
              <Wand2 size={13} className="text-marigold-hi" /> Prompt Lab
            </button>
          </div>
        </div>
      </section>

      {/* Presets */}
      <section className="mx-auto max-w-[1400px] px-8">
        <SectionTitle title="Start from a preset" sub="Click to load it into the prompt" />
        <div className="-mx-8 flex snap-x gap-4 overflow-x-auto px-8 pb-4 [scrollbar-width:none]">
          {PRESETS.map((p, i) => (
            <button key={p.title}
              onClick={() => { setSeed({ prompt: p.prompt, mode: p.mode, n: Date.now() }); top.current?.scrollIntoView({ behavior: "smooth" }); }}
              className="rise press hover-lift group relative aspect-[3/4] w-[210px] shrink-0 snap-start overflow-hidden rounded-[22px] text-left shadow-[0_0_0_1px_var(--color-line)]"
              style={{ animationDelay: `${i * 45}ms` }}>
              <div className={clsx("preset-art absolute inset-0", p.art)} />
              <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/10 to-transparent" />
              <div className="absolute top-3.5 left-3.5 grid h-9 w-9 place-items-center rounded-xl bg-black/40 text-fg backdrop-blur-md"><p.icon size={17} /></div>
              <div className="absolute inset-x-0 bottom-0 p-4">
                <div className="font-display text-[19px] leading-tight font-semibold">{p.title}</div>
                <div className="mt-0.5 text-[12px] text-dim">{p.sub}</div>
              </div>
              <ArrowRight size={16} className="absolute right-4 bottom-4 text-fg opacity-0 transition-[opacity,transform] duration-200 group-hover:translate-x-0.5 group-hover:opacity-100" />
            </button>
          ))}
        </div>
      </section>

      {/* Creations */}
      {sessions.length > 0 && (
        <section className="mx-auto max-w-[1400px] px-8 pt-8">
          <SectionTitle title="Your creations" sub={`${sessions.length} session${sessions.length === 1 ? "" : "s"}`} />
          <div className="grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-4">
            {sessions.map((s, i) => <SessionCard key={s.id} s={s} index={i} onOpen={() => go({ page: "session", id: s.id })} />)}
          </div>
        </section>
      )}

      {/* Library feed */}
      {renders.length > 0 && (
        <section className="mx-auto max-w-[1400px] px-8 pt-10 pb-16">
          <SectionTitle title="Library" sub="Everything you've rendered" action={<button onClick={() => go({ page: "renders" })} className="text-[13px] text-dim hover:text-fg">See all →</button>} />
          <div className="columns-[220px] gap-4">
            {renders.slice(0, 12).map((r, i) => <FeedTile key={r.name} r={r} index={i} />)}
          </div>
        </section>
      )}
    </div>
  );
}

function SectionTitle({ title, sub, action }: { title: string; sub?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-4 flex items-end justify-between">
      <div>
        <h2 className="font-display text-[22px] font-semibold tracking-[-0.02em]">{title}</h2>
        {sub && <div className="text-[13px] text-mute">{sub}</div>}
      </div>
      {action}
    </div>
  );
}

function SessionCard({ s, index, onOpen }: { s: SessionSummary; index: number; onOpen: () => void }) {
  const out = s.outputs[0];
  const Icon = MODES.find((m) => m.id === s.mode)?.icon ?? Film;
  return (
    <button onClick={onOpen} className="rise press hover-lift card group overflow-hidden text-left" style={{ animationDelay: `${Math.min(index, 8) * 40}ms` }}>
      <div className="relative aspect-video overflow-hidden bg-[radial-gradient(circle_at_30%_20%,rgb(255_138_31/.25),transparent_60%),radial-gradient(circle_at_80%_90%,rgb(34_199_181/.2),transparent_60%),#0d0d13]">
        {out ? <video src={`${out.url}#t=0.5`} muted preload="metadata" className="absolute inset-0 h-full w-full object-cover" /> : (
          <div className="absolute inset-0 grid place-items-center text-mute"><Icon size={26} /></div>
        )}
        {s.running && <div className="absolute top-3 right-3 flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1 text-[11px] text-peacock-hi backdrop-blur-md"><span className="pulse-dot h-1.5 w-1.5 rounded-full bg-peacock" />Creating</div>}
        {s.outputs.length > 1 && <div className="absolute right-3 bottom-3 rounded-md bg-black/60 px-1.5 py-0.5 text-[11px] backdrop-blur-md">+{s.outputs.length - 1}</div>}
      </div>
      <div className="px-4 py-3">
        <div className="line-clamp-2 text-[13px] leading-snug font-medium">{s.title}</div>
        <div className="mt-1 flex items-center gap-1.5 text-[11px] text-mute"><Icon size={11} />{MODES.find((m) => m.id === s.mode)?.label} · {ago(s.updated)}</div>
      </div>
    </button>
  );
}

function FeedTile({ r, index }: { r: Render; index: number }) {
  const v = useRef<HTMLVideoElement>(null);
  const [hover, setHover] = useState(false);
  return (
    <div className="rise group relative mb-4 break-inside-avoid overflow-hidden rounded-[18px] bg-black shadow-[0_0_0_1px_var(--color-line)]"
      style={{ animationDelay: `${Math.min(index, 10) * 35}ms` }}
      onMouseEnter={() => { setHover(true); requestAnimationFrame(() => v.current?.play().catch(() => {})); }}
      onMouseLeave={() => setHover(false)}>
      <img src={r.thumb} alt="" className={clsx("block w-full", r.height > r.width ? "aspect-[9/16]" : "aspect-video", "object-cover")} />
      {hover && <video ref={v} src={r.url} muted loop playsInline className="absolute inset-0 h-full w-full object-cover" />}
      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent opacity-0 transition-opacity duration-200 group-hover:opacity-100" />
      <div className="absolute inset-x-3 bottom-3 flex items-center justify-between gap-2 opacity-0 transition-opacity duration-200 group-hover:opacity-100">
        <span className="truncate text-[12px] font-medium">{r.name}</span>
        <span className="flex items-center gap-1 font-mono text-[11px] text-dim tnum"><Play size={10} fill="currentColor" />{tc(r.duration, false)}</span>
      </div>
    </div>
  );
}
