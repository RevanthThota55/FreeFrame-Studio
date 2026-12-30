import clsx from "clsx";
import { Bookmark, ChevronDown, ExternalLink, FolderOpen, Link2, Play, Scissors, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, type Lang, type RefItem, type StyleCard } from "../api";
import { ago, bytes, tc } from "../lib";
import { useStore } from "../store";
import { Button, Empty, Modal, Segmented } from "../ui";

const COOKIES = ["none", "firefox", "edge", "chrome"] as const;
const PACE = ["off", "en", "hi", "te"] as const;

/** Reference reels grouped into named editing styles ("edit in nick style"). `vw ref --style` fills reference/<style>/. */
export function References() {
  const [items, setItems] = useState<RefItem[] | null>(null);
  const [styles, setStyles] = useState<StyleCard[]>([]);
  const [open, setOpen] = useState<RefItem | null>(null);
  const [url, setUrl] = useState("");
  const [style, setStyle] = useState("");
  const [pace, setPace] = useState<(typeof PACE)[number]>("off");
  const [cookies, setCookies] = useState<(typeof COOKIES)[number]>("none");
  const [busy, setBusy] = useState(false);
  const tick = useStore((s) => s.tick);
  const track = useStore((s) => s.track);
  const load = () => {
    api.refs().then(setItems).catch(() => setItems([]));
    api.styles().then(setStyles).catch(() => {});
  };
  useEffect(() => { load(); }, [tick]);

  const fetchRefs = async () => {
    if (!url.trim()) return;
    setBusy(true);
    try {
      const job = await api.addRef({ url, style: style.trim().toLowerCase() || undefined,
        lang: pace === "off" ? undefined : (pace as Lang), cookies: cookies === "none" ? undefined : cookies });
      setUrl("");
      track(job, () => load());
    } catch (e) {
      toast.error("Couldn't start the download", { description: String((e as Error).message) });
    } finally {
      setBusy(false);
    }
  };

  const remove = async (r: RefItem) => {
    await api.deleteRef(r.name, r.style).catch(() => {});
    setOpen(null);
    load();
  };

  const loose = items?.filter((r) => !r.style) ?? [];
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[1280px] px-10 py-10">
        <h1 className="rise font-display text-[40px] font-bold tracking-[-0.03em]">References</h1>
        <p className="rise mb-6 max-w-[680px] text-dim" style={{ animationDelay: "50ms" }}>
          Group reels you love into named styles, then pick one in Create or just say "edit this in <span className="text-fg">nick</span> style".
          Claude studies their hooks, pacing and devices, never their footage or text. Saved in <span className="font-mono text-[13px] text-fg">reference/</span>.
        </p>
        <div className="rise card mb-10 flex flex-col gap-3 p-3" style={{ animationDelay: "90ms" }}>
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex min-w-[280px] flex-1 items-center gap-2.5 rounded-[11px] bg-black/25 px-3.5 shadow-[0_0_0_1px_var(--color-line)] focus-within:shadow-[0_0_0_1px_var(--color-marigold)]">
              <Link2 size={15} className="shrink-0 text-mute" />
              <input value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === "Enter" && fetchRefs()}
                placeholder="Paste reel / Short / TikTok / YouTube links (several: separate with spaces)"
                className="h-10 min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-mute" />
            </div>
            <div className="flex items-center gap-2 rounded-[11px] bg-black/25 px-3 shadow-[0_0_0_1px_var(--color-line)] focus-within:shadow-[0_0_0_1px_var(--color-marigold)]">
              <Bookmark size={14} className="shrink-0 text-mute" />
              <input value={style} onChange={(e) => setStyle(e.target.value.replace(/[^a-zA-Z0-9_-]/g, "").toLowerCase())} list="ref-styles"
                placeholder="style (optional)" className="h-10 w-[140px] bg-transparent text-[14px] outline-none placeholder:text-mute" />
              <datalist id="ref-styles">{styles.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}</datalist>
            </div>
            <Button variant="primary" onClick={fetchRefs} disabled={busy || !url.trim()}>Fetch</Button>
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1">
            <div className="flex items-center gap-2" title="Transcribe each reel to measure words per minute and how fast the first word lands">
              <span className="text-[12px] text-mute">Measure pace</span>
              <Segmented id="ref-pace" size="sm" value={pace} onChange={setPace} options={PACE.map((p) => ({ value: p, label: p === "off" ? "Off" : p }))} />
            </div>
            <div className="flex items-center gap-2" title="Use your browser's login for private or login-walled posts">
              <span className="text-[12px] text-mute">Login from</span>
              <Segmented id="ref-cookies" size="sm" value={cookies} onChange={setCookies} options={COOKIES.map((c) => ({ value: c, label: c === "none" ? "None" : c[0].toUpperCase() + c.slice(1) }))} />
            </div>
          </div>
        </div>

        {items?.length === 0 && styles.length === 0 && <Empty icon={<Bookmark size={20} />} title="No references yet">Paste links to reels whose editing you love, and give them a style name.</Empty>}

        {styles.map((s, i) => (
          <StyleSection key={s.name} s={s} index={i} refs={items?.filter((r) => r.style === s.name) ?? []} onOpen={setOpen} />
        ))}

        {loose.length > 0 && (
          <section className="mb-10">
            <h2 className="mb-4 font-display text-[22px] font-bold tracking-[-0.02em]">Unsorted</h2>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] items-start gap-5">
              {loose.map((r, i) => <RefCard key={r.name} r={r} index={i} onOpen={() => setOpen(r)} />)}
            </div>
          </section>
        )}
      </div>
      <Modal open={!!open} onClose={() => setOpen(null)} width={1100}>
        {open && <RefDetail r={open} onDelete={() => remove(open)} />}
      </Modal>
    </div>
  );
}

const STATUS: Record<StyleCard["status"], { label: string; cls: string }> = {
  draft: { label: "draft · collecting reels", cls: "bg-white/[.06] text-dim" },
  study: { label: "ready to study", cls: "bg-marigold/15 text-marigold-hi" },
  ready: { label: "ready", cls: "bg-peacock/15 text-peacock-hi" },
  stale: { label: "ready · re-study (reels changed)", cls: "bg-peacock/15 text-peacock-hi" },
};

function StyleSection({ s, index, refs, onOpen }: { s: StyleCard; index: number; refs: RefItem[]; onOpen: (r: RefItem) => void }) {
  const [book, setBook] = useState(false);
  const n = s.refs.length;
  const st = s.stats;
  const chips = st ? [
    `${st.refs} reel${st.refs === 1 ? "" : "s"}`, st.avg_shot_s != null && `${st.avg_shot_s}s / shot`, `${st.cuts_per_min} cuts/min`,
    st.wpm != null && `${Math.round(st.wpm)} wpm`, st.first_word_s != null && `first word ${st.first_word_s}s`, `~${Math.round(st.duration_median)}s long`,
  ].filter(Boolean) as string[] : [];
  return (
    <section className="rise mb-10" style={{ animationDelay: `${120 + Math.min(index, 6) * 50}ms` }}>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5">
            <h2 className="font-display text-[22px] font-bold tracking-[-0.02em]"><span className="text-marigold-hi">{s.name}</span> style</h2>
            <span className={clsx("rounded-full px-2 py-0.5 text-[11px] font-medium", STATUS[s.status].cls)}>{STATUS[s.status].label}</span>
          </div>
          <div className="text-[13px] text-dim">{s.label}{s.creator ? <span className="text-mute"> · from {s.creator}</span> : null}</div>
          {s.summary && <p className="mt-1 max-w-[760px] text-[13px] text-mute">{s.summary}</p>}
          <div className="mt-2 flex flex-wrap gap-1.5">
            {chips.map((c) => <span key={c} className="rounded-md bg-white/[.05] px-2 py-0.5 font-mono text-[11px] text-dim tnum">{c}</span>)}
          </div>
          {/* A style is what the creator does repeatedly: it needs min_reels..max_reels of their reels. */}
          <div className="mt-3 flex items-center gap-3">
            <div className="flex gap-1">
              {Array.from({ length: s.max_reels }, (_, k) => (
                <span key={k} className={clsx("h-1.5 w-5 rounded-full", k < n ? "bg-marigold" : k < s.min_reels ? "bg-white/[.14]" : "bg-white/[.05]")} />
              ))}
            </div>
            <span className="text-[12px] text-mute tnum">
              {n < s.min_reels ? `${n}/${s.min_reels} reels. Add ${s.min_reels - n} more of ${s.creator ?? "the creator"}'s reels before it can be studied`
                : s.status === "study" ? `${n} reels. Ask Claude: "study the ${s.name} reels and finalise the style"`
                : `${n} reels studied${s.finalized ? ` · finalised ${s.finalized}` : ""}`}
            </span>
          </div>
        </div>
        <Button size="sm" variant="soft" onClick={() => setBook((b) => !b)}>
          Playbook <ChevronDown size={14} className={clsx("transition-transform duration-200", book && "rotate-180")} />
        </Button>
      </div>
      {book && s.board && <img src={s.board} alt="Style board: each row is one reel (hook, then the whole reel)" className="mb-3 w-full rounded-xl shadow-[0_0_0_1px_var(--color-line)]" />}
      {book && (
        <pre className="mb-5 max-h-[420px] overflow-auto rounded-xl bg-black/30 p-4 font-sans text-[13px] leading-relaxed whitespace-pre-wrap text-dim shadow-[0_0_0_1px_var(--color-line)]">
          {s.written ? s.playbook : n < s.min_reels ? `Not written yet: a style is studied from ${s.min_reels}-${s.max_reels} reels, and this one has ${n}.`
            : `Not written yet. In Create, ask Claude: "Study the ${s.name} reels and finalise the ${s.name} style."`}
        </pre>
      )}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] items-start gap-5">
        {refs.map((r, i) => <RefCard key={r.name} r={r} index={i} onOpen={() => onOpen(r)} />)}
      </div>
    </section>
  );
}

function Stats({ r }: { r: RefItem }) {
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-mute">
      <span className="tnum">{tc(r.duration, false)}</span>
      <span className="flex items-center gap-1 tnum"><Scissors size={11} />{r.cuts.length} cuts · {r.avg_shot_s}s/shot</span>
      {r.wpm != null && <span className="tnum">{Math.round(r.wpm)} wpm</span>}
    </div>
  );
}

function RefCard({ r, index, onOpen }: { r: RefItem; index: number; onOpen: () => void }) {
  const vid = useRef<HTMLVideoElement>(null);
  const [hover, setHover] = useState(false);
  const tall = r.height > r.width;
  return (
    <div
      className={clsx("rise hover-lift card group overflow-hidden", !tall && "col-span-2")}
      style={{ animationDelay: `${Math.min(index, 10) * 40}ms` }}
      onMouseEnter={() => { setHover(true); requestAnimationFrame(() => vid.current?.play().catch(() => {})); }}
      onMouseLeave={() => setHover(false)}
    >
      <button onClick={onOpen} className={clsx("relative block w-full overflow-hidden bg-black", tall ? "aspect-[9/16]" : "aspect-video")}>
        {r.thumb && <img src={r.thumb} alt="" className="absolute inset-0 h-full w-full object-cover" />}
        {hover && <video ref={vid} src={r.video} muted loop playsInline className="absolute inset-0 h-full w-full object-cover" />}
        <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-transparent" />
        <span className={clsx("absolute inset-0 m-auto grid h-12 w-12 place-items-center rounded-full bg-white/90 text-ink transition-[opacity,transform] duration-200", hover ? "scale-100 opacity-100" : "scale-90 opacity-0")}><Play size={18} fill="currentColor" className="translate-x-px" /></span>
      </button>
      <div className="px-3.5 py-3">
        <div className="truncate text-[13px] font-medium">{r.creator ?? r.name}</div>
        <Stats r={r} />
      </div>
    </div>
  );
}

function RefDetail({ r, onDelete }: { r: RefItem; onDelete: () => void }) {
  const tall = r.height > r.width;
  return (
    <div className={clsx("grid gap-5", tall ? "grid-cols-[300px_1fr]" : "grid-cols-1")}>
      <video src={r.video} controls autoPlay className={clsx("w-full rounded-xl bg-black", tall ? "aspect-[9/16]" : "aspect-video")} />
      <div className="min-w-0">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="truncate font-display text-[20px] font-bold">{r.creator ?? r.name}</div>
            <div className="text-[12px] text-mute">{r.style ? `${r.style} style · ` : ""}{r.width}×{r.height} · {bytes(r.size)} · saved {ago(r.mtime)}</div>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            {r.url && <a href={r.url} target="_blank" rel="noreferrer" className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg" title="Open original"><ExternalLink size={15} /></a>}
            <button onClick={() => api.reveal(r.video)} className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg" title="Show in folder"><FolderOpen size={15} /></button>
            <button onClick={onDelete} className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-rose/10 hover:text-rose" title="Delete reference"><Trash2 size={15} /></button>
          </div>
        </div>
        <div className="mt-2"><Stats r={r} /></div>
        {r.hook && <><div className="mt-4 mb-1.5 text-[11px] font-medium tracking-wide text-mute uppercase">Hook · first 6 s</div>
          <img src={r.hook} alt="Hook frames" className="w-full rounded-lg shadow-[0_0_0_1px_var(--color-line)]" /></>}
        {r.sheet && <><div className="mt-4 mb-1.5 text-[11px] font-medium tracking-wide text-mute uppercase">Whole reel</div>
          <img src={r.sheet} alt="Contact sheet" className="w-full rounded-lg shadow-[0_0_0_1px_var(--color-line)]" /></>}
        {r.cuts.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {r.cuts.map((c) => <span key={c} className="rounded-md bg-white/[.05] px-1.5 py-0.5 font-mono text-[11px] text-dim tnum">cut {tc(c, false)}</span>)}
          </div>
        )}
        {r.description && <p className="mt-4 line-clamp-6 whitespace-pre-line text-[13px] text-dim">{r.description}</p>}
      </div>
    </div>
  );
}
