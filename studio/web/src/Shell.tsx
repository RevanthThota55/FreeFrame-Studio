import { AnimatePresence, motion } from "motion/react";
import clsx from "clsx";
import { Clapperboard, Cpu, Film, LayoutGrid, Sparkles, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type System } from "./api";
import { lastLog, useStore, type Route } from "./store";
import { Logo, Spinner } from "./ui";

const NAV: { page: Route["page"]; label: string; icon: typeof Film }[] = [
  { page: "home", label: "Projects", icon: LayoutGrid },
  { page: "renders", label: "Renders", icon: Film },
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

export function Sidebar() {
  const route = useStore((s) => s.route);
  const go = useStore((s) => s.go);
  const sys = useSystem();
  const active = route.page === "project" ? "home" : route.page;
  const vram = sys?.gpu ? sys.gpu.mem_used / sys.gpu.mem_total : 0;

  return (
    <aside className="relative z-10 flex w-[232px] shrink-0 flex-col border-r border-line bg-base/80 px-3 py-4">
      <button onClick={() => go({ page: "home" })} className="press mb-7 flex items-center gap-2.5 rounded-xl px-2 py-1.5 text-left">
        <Logo size={30} />
        <span className="leading-tight">
          <span className="block font-display text-[15px] font-bold tracking-[-0.01em]">FreeFrame</span>
          <span className="block text-[11px] font-medium uppercase tracking-[0.18em] text-mute">Studio</span>
        </span>
      </button>

      <nav className="flex flex-col gap-0.5">
        {NAV.map(({ page, label, icon: Icon }) => (
          <button
            key={page}
            onClick={() => go({ page } as Route)}
            className={clsx("press relative flex h-10 items-center gap-3 rounded-[11px] px-3 text-[14px] font-medium transition-colors", active === page ? "text-fg" : "text-mute hover:text-dim")}
          >
            {active === page && (
              <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-[11px] bg-white/[.06] shadow-[0_0_0_1px_var(--color-line)]" transition={{ type: "spring", duration: 0.4, bounce: 0.15 }} />
            )}
            <Icon size={17} className={clsx("relative", active === page && "text-marigold")} />
            <span className="relative">{label}</span>
          </button>
        ))}
      </nav>

      <div className="mt-auto flex flex-col gap-2">
        <div className="rounded-2xl bg-white/[.025] p-3 shadow-[0_0_0_1px_var(--color-line)]">
          <div className="mb-2 flex items-center justify-between text-[11px] font-medium uppercase tracking-[0.14em] text-mute">
            <span>GPU</span>
            <span className="tnum font-mono normal-case tracking-normal">{sys?.gpu ? `${sys.gpu.temp}°C` : "—"}</span>
          </div>
          <div className="truncate text-[12px] text-dim">{sys?.gpu?.name.replace("NVIDIA GeForce ", "") ?? "No NVIDIA GPU"}</div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/[.06]">
            <div className="h-full origin-left rounded-full bg-gradient-to-r from-peacock to-marigold transition-transform duration-700" style={{ transform: `scaleX(${vram})`, transitionTimingFunction: "var(--ease-out)" }} />
          </div>
          <div className="mt-1.5 flex justify-between font-mono text-[11px] text-mute tnum">
            <span>VRAM</span>
            <span>{sys?.gpu ? `${(sys.gpu.mem_used / 1024).toFixed(1)} / ${(sys.gpu.mem_total / 1024).toFixed(0)} GB` : ""}</span>
          </div>
        </div>
        <div className="flex items-center gap-2 rounded-2xl bg-white/[.025] px-3 py-2.5 text-[12px] shadow-[0_0_0_1px_var(--color-line)]">
          <span className={clsx("h-2 w-2 rounded-full", sys?.claude ? "bg-peacock shadow-[0_0_10px_var(--color-peacock)]" : "bg-rose")} />
          <span className="text-dim">{sys?.claude ? "Claude Code connected" : sys ? "Claude Code not found" : "Checking…"}</span>
        </div>
        <div className="px-2 pt-1 text-[11px] text-mute">100% offline · ₹0 per video</div>
      </div>
    </aside>
  );
}

const KIND_ICON = { prep: Clapperboard, render: Film, claude: Sparkles };

/** Bottom-right stack of live jobs. Enters from the same edge it leaves (spatial consistency). */
export function JobDock() {
  const jobs = useStore((s) => s.jobs);
  const events = useStore((s) => s.events);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const onProject = useStore((s) => s.route.page === "project");
  const list = Object.values(jobs)
    .filter((j) => !hidden.has(j.id) && !(onProject && j.kind === "claude") && (j.status === "queued" || j.status === "running" || j.status === "cancelling"))
    .sort((a, b) => a.created - b.created);

  return (
    <div className={clsx("pointer-events-none fixed bottom-5 z-40 flex w-[360px] flex-col gap-2", onProject ? "right-[400px] bottom-[150px]" : "right-5")}>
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
