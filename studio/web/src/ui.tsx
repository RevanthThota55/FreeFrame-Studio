import { AnimatePresence, motion } from "motion/react";
import clsx from "clsx";
import { useEffect, useState, type ReactNode } from "react";
import { LANG_META, type Lang } from "./api";

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <defs>
        <linearGradient id="ffg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FFC145" />
          <stop offset="1" stopColor="#FF6A1F" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="#14141c" />
      <rect x=".5" y=".5" width="31" height="31" rx="8.5" fill="none" stroke="rgba(255,255,255,.08)" />
      <path d="M8 13V8h5M24 13V8h-5M8 19v5h5M24 19v5h-5" stroke="url(#ffg)" strokeWidth="2.6" fill="none" strokeLinecap="round" />
      <path d="M14 12.5v7l6-3.5z" fill="url(#ffg)" />
    </svg>
  );
}

export function Button({
  children, onClick, variant = "ghost", size = "md", disabled, className, title, type = "button",
}: {
  children: ReactNode; onClick?: () => void; variant?: "primary" | "ghost" | "soft" | "ai"; size?: "sm" | "md" | "lg";
  disabled?: boolean; className?: string; title?: string; type?: "button" | "submit";
}) {
  return (
    <button
      type={type}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={clsx(
        "press inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium select-none disabled:opacity-40 disabled:pointer-events-none",
        size === "sm" && "h-8 px-3 text-[13px] rounded-[9px]",
        size === "md" && "h-10 px-4 text-sm rounded-[11px]",
        size === "lg" && "h-12 px-6 text-[15px] rounded-[14px]",
        variant === "primary" && "btn-primary font-semibold",
        variant === "ghost" && "text-dim hover:text-fg hover:bg-white/[.05]",
        variant === "soft" && "bg-white/[.05] text-fg shadow-[0_0_0_1px_var(--color-line)] hover:bg-white/[.08]",
        variant === "ai" && "bg-peacock/15 text-peacock-hi shadow-[0_0_0_1px_rgb(34_199_181/.35)] hover:bg-peacock/25",
        className,
      )}
    >
      {children}
    </button>
  );
}

export function LangChip({ lang, className }: { lang: Lang | null; className?: string }) {
  if (!lang) return null;
  return (
    <span className={clsx("inline-flex h-6 items-center gap-1.5 rounded-full bg-black/50 px-2.5 text-[12px] text-fg backdrop-blur-md shadow-[0_0_0_1px_var(--color-line)]", className)}>
      <span className="font-semibold text-marigold-hi">{LANG_META[lang].glyph}</span>
      {LANG_META[lang].native}
    </span>
  );
}

/** Segmented control with a sliding pill (shared layout, spring without bounce). */
export function Segmented<T extends string>({
  value, onChange, options, id, size = "md",
}: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; id: string; size?: "sm" | "md" }) {
  return (
    <div className={clsx("relative inline-flex rounded-[12px] bg-white/[.04] p-1 shadow-[0_0_0_1px_var(--color-line)]", size === "sm" && "rounded-[10px]")}>
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={clsx(
            "relative z-0 rounded-[9px] font-medium transition-colors duration-150",
            size === "md" ? "h-8 px-3.5 text-[13px]" : "h-7 px-2.5 text-[12px]",
            value === o.value ? "text-fg" : "text-mute hover:text-dim",
          )}
        >
          {value === o.value && (
            <motion.span
              layoutId={`seg-${id}`}
              className="absolute inset-0 -z-10 rounded-[9px] bg-white/[.09] shadow-[0_0_0_1px_var(--color-line-strong)]"
              transition={{ type: "spring", duration: 0.35, bounce: 0.12 }}
            />
          )}
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Switch({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <button onClick={() => onChange(!checked)} className="press group flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left hover:bg-white/[.03]">
      <span>
        <span className="block text-[13px] font-medium text-fg">{label}</span>
        {hint && <span className="block text-[12px] text-mute">{hint}</span>}
      </span>
      <span className={clsx("relative h-[22px] w-[38px] shrink-0 rounded-full transition-colors duration-200", checked ? "bg-marigold" : "bg-white/10")}>
        <span
          className="absolute top-[3px] left-[3px] h-4 w-4 rounded-full bg-white shadow transition-transform duration-200"
          style={{ transform: checked ? "translateX(16px)" : "none", transitionTimingFunction: "var(--ease-out)" }}
        />
      </span>
    </button>
  );
}

export function Modal({ open, onClose, children, width = 520 }: { open: boolean; onClose: () => void; children: ReactNode; width?: number }) {
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 grid place-items-center p-6">
          <motion.div
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.15 } }}
            transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}
            onClick={onClose}
          />
          <motion.div
            role="dialog"
            className="glass relative w-full rounded-[22px] p-6"
            style={{ maxWidth: width }}
            initial={{ opacity: 0, transform: "scale(0.96) translateY(8px)" }}
            animate={{ opacity: 1, transform: "scale(1) translateY(0px)" }}
            exit={{ opacity: 0, transform: "scale(0.98)", transition: { duration: 0.15 } }}
            transition={{ duration: 0.28, ease: [0.23, 1, 0.32, 1] }}
          >
            {children}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

/** Cycles words with a blur crossfade — first-view delight only (hero). */
export function TextCycle({ words, className, interval = 2400 }: { words: string[]; className?: string; interval?: number }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((x) => (x + 1) % words.length), interval);
    return () => clearInterval(t);
  }, [words.length, interval]);
  return (
    <span className={clsx("relative inline-grid", className)}>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span
          key={i}
          className="col-start-1 row-start-1 whitespace-nowrap"
          initial={{ opacity: 0, filter: "blur(8px)", transform: "translateY(40%)" }}
          animate={{ opacity: 1, filter: "blur(0px)", transform: "translateY(0%)" }}
          exit={{ opacity: 0, filter: "blur(8px)", transform: "translateY(-40%)" }}
          transition={{ duration: 0.55, ease: [0.23, 1, 0.32, 1] }}
        >
          {words[i]}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={clsx("spin inline-block h-3.5 w-3.5 rounded-full border-2 border-current border-r-transparent", className)} />;
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-center">
      <div className="grid h-12 w-12 place-items-center rounded-2xl bg-white/[.04] text-mute shadow-[0_0_0_1px_var(--color-line)]">{icon}</div>
      <div className="font-display text-lg font-semibold">{title}</div>
      {children && <div className="max-w-sm text-sm text-dim">{children}</div>}
    </div>
  );
}
