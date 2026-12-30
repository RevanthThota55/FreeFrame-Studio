import { AnimatePresence, motion } from "motion/react";
import clsx from "clsx";
import { Bookmark, Clapperboard, Cpu, Film, LayoutGrid, Sparkles, Wand2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type System } from "./api";
import { lastLog, useStore, type Route } from "./store";
import { Logo, Spinner } from "./ui";

const NAV: { page: Route["page"]; label: string; icon: typeof Film }[] = [
  { page: "create", label: "Create", icon: Wand2 },
  { page: "director", label: "Director", icon: Clapperboard },
  { page: "home", label: "Projects", icon: LayoutGrid },
  { page: "renders", label: "Library", icon: Film },
  { page: "refs", label: "References", icon: Bookmark },
  { page: "system", label: "System", icon: Cpu },
];

export function useSystem(poll = 4000) {
  const [sys, setSys] = useState<System | null>(null);
  useEffect(() => {
    let live = true;
    const load = () => api.system().then((s) => live && setSys(s)).catch(() => {});
    load();
    const t = setInterval(load, poll);
    return () => { live = false; clearInterval(t); };
  }, [poll]);
  return sys;
}

export function TopBar() {
  const route = useStore((s) => s.route);
  const go = useStore((s) => s.go);
  const sys = useSystem();
  const active = route.page === "project" ? "home" : route.page === "session" ? "create" : route.page;
  const vram = sys?.gpu ? sys.gpu.mem_used / sys.gpu.mem_total : 0;
  const labOpen = useStore((s) => s.labOpen);
  const setLab = useStore((s) => s.setLab);

  return (
    <header className="studio-top relative z-20 flex h-[60px] shrink-0 items-center gap-6 border-b border-line bg-ink/70 px-5 backdrop-blur-xl">
      <button onClick={() => go({ page: "create" })} className="press flex items-center gap-2.5">
        <Logo size={30} />
        <span className="font-display text-[16px] font-bold tracking-[-0.01em]">FreeFrame<span className="ml-1 font-medium text-mute">Studio</span></span>
      </button>
      <nav className="flex items-center gap-1">
        {NAV.map(({ page, label, icon: Icon }) => (
          <button key={page} onClick={() => go({ page } as Route)}
            className={clsx("press relative flex h-9 items-center gap-2 rounded-full px-3.5 text-[13.5px] font-medium transition-colors", active === page ? "text-fg" : "text-mute hover:text-dim")}>
            {active === page && (
              <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-full bg-white/[.08] shadow-[0_0_0_1px_var(--color-line)]" transition={{ type: "spring", duration: 0.4, bounce: 0.15 }} />
            )}
            <Icon size={15} className={clsx("relative", active === page && "text-marigold")} />
            <span className="relative">{label}</span>
          </button>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-2">
        <button onClick={() => setLab(!labOpen)} title="Prompt Lab: craft a Prompt Motion-style prompt to use anywhere (Alt+P)"
          className={clsx("press lab-launch flex h-9 items-center gap-2 rounded-full px-3.5 text-[12.5px] font-semibold text-fg", labOpen && "!bg-marigold/25")}>
          <Wand2 size={14} className="text-marigold-hi" />Prompt Lab
          <kbd className="hidden rounded-md bg-black/30 px-1.5 py-px font-mono text-[10px] font-medium text-mute lg:inline">Alt P</kbd>
        </button>
        <button onClick={() => go({ page: "system" })} title={sys?.gpu ? `${sys.gpu.name} · ${sys.gpu.temp}°C` : "GPU"}
          className="press flex h-9 items-center gap-2.5 rounded-full bg-white/[.04] px-3.5 text-[12px] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.07]">
          <span className="text-dim">{sys?.gpu?.name.replace("NVIDIA GeForce ", "") ?? "GPU"}</span>
          <span className="h-1.5 w-14 overflow-hidden rounded-full bg-white/[.08]">
            <span className="block h-full origin-left rounded-full bg-gradient-to-r from-peacock to-marigold transition-transform duration-700" style={{ transform: `scaleX(${vram})`, transitionTimingFunction: "var(--ease-out)" }} />
          </span>
          <span className="font-mono text-mute tnum">{sys?.gpu ? `${(sys.gpu.mem_used / 1024).toFixed(1)}G` : ""}</span>
        </button>
        <button onClick={() => go({ page: "system" })}
          className="press flex h-9 items-center gap-2 rounded-full bg-white/[.04] px-3.5 text-[12px] shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.07]">
          <span className={clsx("h-2 w-2 rounded-full", sys?.claude ? "bg-peacock shadow-[0_0_10px_var(--color-peacock)]" : sys ? "bg-rose" : "bg-mute")} />
          <span className="text-dim">{sys?.claude ? "Claude connected" : sys ? "Claude not found" : "Checking"}</span>
        </button>
        <span className="hidden rounded-full bg-marigold/10 px-3 py-1.5 text-[12px] font-semibold text-marigold-hi shadow-[0_0_0_1px_rgb(255_138_31/.3)] xl:inline">₹0 · unlimited</span>
      </div>
    </header>
  );
}

const KIND_ICON = { prep: Clapperboard, render: Film, claude: Sparkles, prompt: Wand2, ref: Bookmark };

/** Bottom-right stack of live jobs. Enters from the same edge it leaves (spatial consistency). */
export function JobDock() {
  const jobs = useStore((s) => s.jobs);
  const events = useStore((s) => s.events);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const onProject = useStore((s) => s.route.page === "project" || s.route.page === "session");
  const labOpen = useStore((s) => s.labOpen);
  const list = Object.values(jobs)
    .filter((j) => !hidden.has(j.id) && j.kind !== "prompt" && !(onProject && j.kind === "claude") && (j.status === "queued" || j.status === "running" || j.status === "cancelling"))
    .sort((a, b) => a.created - b.created);

  return (
    <div className={clsx("pointer-events-none fixed bottom-5 z-40 flex w-[360px] flex-col gap-2", labOpen ? "right-[min(660px,calc(100vw-380px))]" : onProject ? "right-[400px] bottom-[150px]" : "right-5")}>
      <AnimatePresence initial={false}>
        {list.map((j) => {
          const Icon = KIND_ICON[j.kind];
          const ai = j.kind === "claude";
          return (
            <motion.div
              key={j.id}
              layout
              initial={{ opacity: 0, transform: "translateY(16px) scale(0.98)" }}
              animate={{ opacity: 1, transform: "translateY(0px) scale(1)" }}
              exit={{ opacity: 0, transform: "translateY(16px) scale(0.98)", transition: { duration: 0.18 } }}
              transition={{ duration: 0.32, ease: [0.23, 1, 0.32, 1] }}
              className="glass pointer-events-auto relative overflow-hidden rounded-2xl p-3.5"
            >
              <div className="flex items-start gap-3">
                <div className={clsx("grid h-9 w-9 shrink-0 place-items-center rounded-xl", ai ? "bg-peacock/15 text-peacock-hi" : "bg-marigold/15 text-marigold-hi")}>
                  <Icon size={17} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-[13px] font-semibold">
                    <span className="truncate">{j.title}</span>
                    {j.status === "queued" ? <span className="text-[11px] font-medium text-mute">queued</span> : <Spinner className={ai ? "text-peacock" : "text-marigold"} />}
                  </div>
                  <div className="truncate text-[12px] text-mute">{j.project}</div>
                  <div className="mt-1 truncate font-mono text-[11px] text-dim">{lastLog(events[j.id]) ?? "Starting…"}</div>
                </div>
                <button
                  title="Cancel"
                  onClick={() => { api.cancel(j.id).catch(() => {}); setHidden((h) => new Set(h).add(j.id)); }}
                  className="press grid h-7 w-7 place-items-center rounded-lg text-mute hover:bg-white/5 hover:text-fg"
                >
                  <X size={14} />
                </button>
              </div>
              <div className="absolute inset-x-0 bottom-0 h-[2px] overflow-hidden bg-white/[.04]">
                {j.status !== "queued" && <div className={clsx("sheen h-full w-2/5", ai ? "bg-gradient-to-r from-transparent via-peacock to-transparent" : "bg-gradient-to-r from-transparent via-marigold to-transparent")} />}
              </div>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
