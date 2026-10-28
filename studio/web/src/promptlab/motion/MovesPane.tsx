import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import { Dices, Layers, Search, Sparkles, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Segmented } from "../../ui";
import { MovePreview } from "./Preview";
import { rng } from "./engine";

export interface Move { id: string; name: string; cat: string; ae?: string; look: string; recipe: string; web?: string; energy?: number; fits?: string[]; src?: string }
export interface Concept { id: string; name: string; idea: string; signature: string; continuity: string; fits?: string[]; moves?: string[] }
export interface MotionLib { moves: Move[]; concepts: Concept[]; doctrine: string[]; sources: { repo: string; license: string; used: string }[] }

export const CATS: { id: string; label: string; color: string }[] = [
  { id: "enter", label: "Enter", color: "#22c7b5" },
  { id: "exit", label: "Exit", color: "#6e6bff" },
  { id: "emphasis", label: "Emphasis", color: "#ffc145" },
  { id: "transition", label: "Transition", color: "#ff8a1f" },
  { id: "type", label: "Type", color: "#ff4d6a" },
  { id: "shape", label: "Shape", color: "#9be15d" },
  { id: "camera", label: "Camera", color: "#57a6ff" },
  { id: "compositing", label: "Comp", color: "#d38cff" },
  { id: "3d", label: "3D", color: "#f5f2ec" },
];
export const catColor = (c: string) => CATS.find((x) => x.id === c)?.color ?? "#a19fa9";
export const MAX_MOVES = 6;

/** Roll a concept + a compatible set of moves (seeded, deterministic per roll), avoiding recently used moves. */
export function rollMotion(lib: MotionLib, seed: number, template: string, avoid: Set<string>) {
  const r = rng(seed * 7919 + template.length * 131);
  const pick = <T,>(xs: T[]) => xs[Math.floor(r() * xs.length)];
  const fitting = lib.concepts.filter((c) => !c.fits?.length || c.fits.includes(template));
  const concept = pick(fitting.length ? fitting : lib.concepts);
  const pool = lib.moves.filter((m) => !avoid.has(m.id));
  const byCat = (cat: string) => pool.filter((m) => m.cat === cat && (!m.fits?.length || m.fits.includes(template)));
  const out = new Set<string>(concept?.moves?.filter((id) => pool.some((m) => m.id === id)) ?? []);
  // A balanced set: two transitions (the seams), one entrance, one emphasis, one type move, one camera or 3D move.
  for (const cat of ["transition", "transition", "enter", "emphasis", "type", r() < 0.5 ? "camera" : "3d"]) {
    if (out.size >= MAX_MOVES) break;
    const c = byCat(cat).filter((m) => !out.has(m.id));
    if (c.length) out.add(pick(c).id);
  }
  return { concept: concept?.id ?? "auto", moves: [...out].slice(0, MAX_MOVES) };
}

export function MovesPane(p: {
  lib: MotionLib | undefined; picked: string[]; setPicked: (ids: string[]) => void; concept: string; setConcept: (id: string) => void;
  template: string; recentMoves: Set<string>; length: number; bpm: number; accent?: string[];
}) {
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const rolls = useRef(Date.now() % 100000);
  const lib = p.lib;
  const moves = useMemo(() => (lib?.moves ?? []).filter((m) => (cat === "all" || m.cat === cat) &&
    (!q.trim() || `${m.name} ${m.ae} ${m.look}`.toLowerCase().includes(q.trim().toLowerCase()))), [lib, cat, q]);
  const counts = useMemo(() => Object.fromEntries(CATS.map((c) => [c.id, (lib?.moves ?? []).filter((m) => m.cat === c.id).length])), [lib]);
  const toggle = (id: string) => p.setPicked(p.picked.includes(id) ? p.picked.filter((x) => x !== id) : p.picked.length >= MAX_MOVES ? p.picked : [...p.picked, id]);
  const roll = () => { if (!lib) return; const r = rollMotion(lib, ++rolls.current, p.template, p.recentMoves); p.setConcept(r.concept); p.setPicked(r.moves); };
  const concept = lib?.concepts.find((c) => c.id === p.concept);
  useEffect(() => { document.querySelector(`[data-concept="${p.concept}"]`)?.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" }); }, [p.concept]);
  const byId = (id: string) => lib?.moves.find((m) => m.id === id);

  if (!lib?.moves.length) return <div className="p-8 text-center text-[13px] text-mute">The motion library isn't installed (.claude/skills/motion-director/moves.json).</div>;

  return (
    <div className="flex flex-col gap-5 px-5 pt-5 pb-8">
      {/* Concept */}
      <section>
        <div className="mb-2 flex items-center justify-between gap-3">
          <div className="text-[11px] font-semibold tracking-[0.14em] text-mute uppercase">Concept archetype</div>
          <button onClick={roll} className="press flex h-8 items-center gap-1.5 rounded-full bg-marigold/12 px-3 text-[12px] font-semibold text-marigold-hi shadow-[0_0_0_1px_rgb(255_138_31/.35)] hover:bg-marigold/18">
            <Dices size={14} /> Roll concept + moves
          </button>
        </div>
        <div className="-mx-5 flex snap-x gap-2 overflow-x-auto px-5 pb-1">
          <button onClick={() => p.setConcept("auto")}
            className={clsx("press w-[150px] shrink-0 snap-start rounded-[14px] p-3 text-left", p.concept === "auto" ? "bg-peacock/12 shadow-[0_0_0_1px_rgb(34_199_181/.5)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.06]")}>
            <Sparkles size={14} className="mb-1.5 text-peacock" />
            <div className="text-[12.5px] font-semibold">Claude invents</div>
            <div className="mt-0.5 text-[11px] leading-snug text-mute">A brand-new concept for this brief</div>
          </button>
          {lib.concepts.map((c) => (
            <button key={c.id} onClick={() => p.setConcept(c.id)} title={`${c.idea}\nSignature: ${c.signature}`} data-concept={c.id}
              className={clsx("press w-[190px] shrink-0 snap-start rounded-[14px] p-3 text-left transition-colors",
                p.concept === c.id ? "bg-marigold/10 shadow-[0_0_0_1px_rgb(255_138_31/.55)]" : "bg-white/[.03] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.06]")}>
              <div className="text-[12.5px] leading-tight font-semibold">{c.name}</div>
              <div className="mt-1 line-clamp-3 text-[11px] leading-snug text-mute">{c.idea}</div>
            </button>
          ))}
        </div>
        <AnimatePresence initial={false}>
          {concept && (
            <motion.div key={concept.id} initial={{ opacity: 0, transform: "translateY(4px)" }} animate={{ opacity: 1, transform: "translateY(0px)" }} exit={{ opacity: 0 }}
              transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
              className="mt-2 rounded-[12px] bg-white/[.025] px-3 py-2.5 text-[12px] leading-relaxed text-dim shadow-[0_0_0_1px_var(--color-line)]">
              <span className="font-semibold text-fg">Signature: </span>{concept.signature} <span className="font-semibold text-fg">Continuity: </span>{concept.continuity}
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {/* Timeline of the picks: an AE-style layer stack on the beat grid */}
      <Timeline picked={p.picked.map(byId).filter(Boolean) as Move[]} length={p.length} bpm={p.bpm} onRemove={toggle} />

      {/* Library */}
      <section>
        <div className="mb-2 flex items-center gap-2">
          <div className="text-[11px] font-semibold tracking-[0.14em] text-mute uppercase">Moves · {lib.moves.length}</div>
          <div className="field ml-auto flex h-8 w-[180px] items-center gap-2 px-2.5">
            <Search size={13} className="text-mute" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="trim paths, matte, whip…" className="min-w-0 flex-1 bg-transparent text-[12px] outline-none placeholder:text-mute" />
          </div>
        </div>
        <div className="-mx-5 mb-3 overflow-x-auto px-5">
          <Segmented id="moves-cat" size="sm" value={cat} onChange={setCat}
            options={[{ value: "all", label: "All" }, ...CATS.filter((c) => counts[c.id]).map((c) => ({ value: c.id, label: <span className="flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: c.color }} />{c.label}</span> }))]} />
        </div>
        <div className="grid grid-cols-3 gap-2">
          {moves.map((m) => {
            const n = p.picked.indexOf(m.id);
            return (
              <div key={m.id} className={clsx("group relative overflow-hidden rounded-[12px] transition-shadow",
                n >= 0 ? "shadow-[0_0_0_1.5px_rgb(255_138_31/.85)]" : "shadow-[0_0_0_1px_var(--color-line)] hover:shadow-[0_0_0_1px_var(--color-line-strong)]")}>
                <button onClick={() => toggle(m.id)} className="press block w-full text-left" title={m.look}>
                  <MovePreview id={m.id} cat={m.cat} accent={p.accent} className="block aspect-[16/10] w-full" />
                  <div className="px-2 pt-1.5 pb-2">
                    <div className="flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: catColor(m.cat) }} />
                      <span className="truncate text-[11.5px] leading-tight font-semibold">{m.name}</span>
                    </div>
                    {m.ae && <div className="mt-0.5 truncate font-mono text-[9.5px] text-mute">AE · {m.ae}</div>}
                  </div>
                </button>
                {n >= 0 && <span className="pointer-events-none absolute top-1.5 left-1.5 grid h-5 w-5 place-items-center rounded-full bg-marigold text-[10.5px] font-bold text-ink tnum">{n + 1}</span>}
                <button onClick={() => setOpen(open === m.id ? null : m.id)} title="Recipe"
                  className="absolute top-1.5 right-1.5 grid h-6 w-6 place-items-center rounded-full bg-black/50 text-dim opacity-0 transition-opacity group-hover:opacity-100 hover:text-fg"><Layers size={12} /></button>
                <AnimatePresence>
                  {open === m.id && (
                    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}
                      className="absolute inset-0 overflow-y-auto bg-[#0c0c12]/95 p-2.5 text-[11px] leading-snug text-dim backdrop-blur-sm">
                      <button onClick={() => setOpen(null)} className="float-right text-mute hover:text-fg"><X size={12} /></button>
                      <div className="mb-1 font-semibold text-fg">{m.name}</div>
                      <div className="mb-1.5">{m.look}</div>
                      <div className="font-mono text-[10px] text-peacock-hi">{m.recipe}</div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            );
          })}
        </div>
      </section>

      {lib.sources.length > 0 && (
        <div className="text-[10.5px] leading-relaxed text-mute">
          Techniques distilled from {lib.sources.map((s) => `${s.repo} (${s.license})`).join(", ")}. Ideas only; no code copied.
        </div>
      )}
    </div>
  );
}

/** AE-style timeline: one layer per picked move, placed on the beat grid, keyframe diamonds, a looping playhead. */
function Timeline({ picked, length, bpm, onRemove }: { picked: Move[]; length: number; bpm: number; onRemove: (id: string) => void }) {
  const bar = 240 / bpm, bars = Math.max(1, Math.round(length / bar));
  const head = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0; const t0 = performance.now();
    const f = (now: number) => { const x = (((now - t0) / 1000) % length) / length; if (head.current) head.current.style.transform = `translateX(${x * 100}cqw)`; raf = requestAnimationFrame(f); };
    raf = requestAnimationFrame(f);
    return () => cancelAnimationFrame(raf);
  }, [length]);
  // Layout: transitions sit on section seams, everything else spreads across the sections in pick order.
  const sections = Math.max(2, Math.min(5, picked.filter((m) => m.cat !== "transition").length || 3));
  let ti = 0, oi = 0;
  const layers = picked.map((m) => {
    if (m.cat === "transition") { const seam = ((ti++ % (sections - 1)) + 1) / sections; return { m, a: seam - 0.035, b: seam + 0.035 }; }
    const s = oi++ % sections; const a = s / sections + 0.02, b = a + (m.cat === "camera" || m.cat === "3d" ? 1 / sections - 0.04 : 0.45 / sections);
    return { m, a, b };
  });
  return (
    <section className="rounded-[14px] bg-[#0a0a0f] shadow-[0_0_0_1px_var(--color-line)]">
      <div className="flex items-center gap-2 border-b border-line px-3 py-2">
        <Layers size={13} className="text-marigold" />
        <span className="text-[12px] font-semibold">Choreography</span>
        <span className="ml-auto font-mono text-[10.5px] text-mute">{length}s · {bpm} bpm · {bars} bars · {picked.length}/{MAX_MOVES} moves</span>
      </div>
      <div className="relative px-3 pt-2 pb-3" style={{ containerType: "inline-size" }}>
        <div className="relative ml-[118px]">
          <div className="flex h-4 items-end">
            {Array.from({ length: bars }, (_, i) => <div key={i} className="flex-1 border-l border-white/10 pl-1 font-mono text-[9px] text-mute">{i + 1}</div>)}
          </div>
        </div>
        {picked.length === 0 && <div className="py-4 text-center text-[11.5px] text-mute">Pick moves below, or roll a concept. Claude places them on the beat grid.</div>}
        <AnimatePresence initial={false}>
          {layers.map(({ m, a, b }, i) => (
            <motion.div key={m.id} layout initial={{ opacity: 0, transform: "translateY(-4px)" }} animate={{ opacity: 1, transform: "translateY(0px)" }} exit={{ opacity: 0 }}
              transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }} className="group flex h-6 items-center">
              <div className="flex w-[118px] shrink-0 items-center gap-1.5 pr-2">
                <span className="w-3 text-right font-mono text-[9.5px] text-mute tnum">{i + 1}</span>
                <span className="truncate text-[11px] text-dim">{m.name}</span>
                <button onClick={() => onRemove(m.id)} className="ml-auto text-mute opacity-0 group-hover:opacity-100 hover:text-fg"><X size={11} /></button>
              </div>
              <div className="relative h-full flex-1">
                <div className="absolute inset-y-[7px] rounded-[3px]" style={{ left: `${a * 100}%`, width: `${(b - a) * 100}%`, background: `${catColor(m.cat)}55`, boxShadow: `inset 0 0 0 1px ${catColor(m.cat)}aa` }} />
                {[a, b].map((k, j) => <span key={j} className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rotate-45" style={{ left: `${k * 100}%`, background: catColor(m.cat) }} />)}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
        <div className="pointer-events-none absolute inset-y-0 left-[130px] right-3 overflow-hidden" style={{ containerType: "inline-size" }}>
          <div ref={head} className="absolute inset-y-1 left-0 w-px bg-marigold/80 shadow-[0_0_6px_rgb(255_138_31/.8)]" />
        </div>
      </div>
    </section>
  );
}
