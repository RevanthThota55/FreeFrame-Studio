import clsx from "clsx";
import { Captions, Download, Film, FolderOpen, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type Render } from "../api";
import { ago, bytes, tc } from "../lib";
import { useStore } from "../store";
import { Empty, Modal } from "../ui";

export function Renders() {
  const [items, setItems] = useState<Render[] | null>(null);
  const [open, setOpen] = useState<Render | null>(null);
  const tick = useStore((s) => s.tick);
  useEffect(() => { api.renders().then(setItems).catch(() => setItems([])); }, [tick]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[1280px] px-10 py-10">
        <h1 className="rise font-display text-[40px] font-bold tracking-[-0.03em]">Renders</h1>
        <p className="rise mb-8 text-dim" style={{ animationDelay: "50ms" }}>Everything in <span className="font-mono text-[13px] text-fg">output/</span>, ready to post.</p>
        {items?.length === 0 && <Empty icon={<Film size={20} />} title="Nothing rendered yet">Open a project and press Render.</Empty>}
        <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] items-start gap-5">
          {items?.map((r, i) => <RenderCard key={r.name} r={r} index={i} onOpen={() => setOpen(r)} />)}
        </div>
      </div>
      <Modal open={!!open} onClose={() => setOpen(null)} width={open && open.height > open.width ? 460 : 960}>
        {open && (
          <div>
            <video src={open.url} controls autoPlay className={clsx("w-full rounded-xl bg-black", open.height > open.width ? "aspect-[9/16]" : "aspect-video")} />
            <div className="mt-4 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="truncate font-medium">{open.name}</div>
                <div className="text-[12px] text-mute">{open.width}×{open.height} · {tc(open.duration, false)} · {bytes(open.size)}</div>
              </div>
              <Actions r={open} />
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function Actions({ r }: { r: Render }) {
  return (
    <div className="flex shrink-0 items-center gap-1">
      {r.srt && <a href={r.srt} download className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg" title="Captions (.srt)"><Captions size={15} /></a>}
      <a href={r.url} download className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg" title="Download"><Download size={15} /></a>
      <button onClick={(e) => { e.stopPropagation(); api.reveal(r.url); }} className="press grid h-8 w-8 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg" title="Show in folder"><FolderOpen size={15} /></button>
    </div>
  );
}

function RenderCard({ r, index, onOpen }: { r: Render; index: number; onOpen: () => void }) {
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
        <img src={r.thumb} alt="" className="absolute inset-0 h-full w-full object-cover" />
        {hover && <video ref={vid} src={r.url} muted loop playsInline className="absolute inset-0 h-full w-full object-cover" />}
        <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-transparent" />
        <span className="absolute top-3 left-3 rounded-md bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-fg backdrop-blur-md">{tall ? "9:16" : r.width === r.height ? "1:1" : "16:9"}</span>
        <span className="absolute right-3 bottom-3 rounded-md bg-black/60 px-1.5 py-0.5 font-mono text-[11px] backdrop-blur-md tnum">{tc(r.duration, false)}</span>
        <span className={clsx("absolute inset-0 m-auto grid h-12 w-12 place-items-center rounded-full bg-white/90 text-ink transition-[opacity,transform] duration-200", hover ? "scale-100 opacity-100" : "scale-90 opacity-0")}><Play size={18} fill="currentColor" className="translate-x-px" /></span>
      </button>
      <div className="flex items-center gap-2 px-3.5 py-3">
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium">{r.name}</div>
          <div className="text-[11px] text-mute">{bytes(r.size)} · {ago(r.mtime)}</div>
        </div>
        <Actions r={r} />
      </div>
    </div>
  );
}
