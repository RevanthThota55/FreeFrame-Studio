import clsx from "clsx";
import { Check, Cpu, Sparkles, Terminal, X } from "lucide-react";
import type { ReactNode } from "react";
import { useSystem } from "../Shell";
import { Spinner } from "../ui";

export function SystemPage() {
  const sys = useSystem(2500);
  if (!sys) return <div className="grid h-full place-items-center text-mute"><Spinner /></div>;
  const g = sys.gpu;
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[1100px] px-10 py-10">
        <h1 className="rise font-display text-[40px] font-bold tracking-[-0.03em]">System</h1>
        <p className="rise mb-8 text-dim" style={{ animationDelay: "50ms" }}>Everything FreeFrame needs, running on this machine.</p>

        <div className="grid grid-cols-2 gap-5">
          <div className="rise card p-5" style={{ animationDelay: "80ms" }}>
            <div className="mb-4 flex items-center gap-2 text-[12px] font-medium uppercase tracking-[0.14em] text-mute"><Cpu size={14} /> Graphics card</div>
            {g ? (
              <>
                <div className="font-display text-2xl font-semibold">{g.name.replace("NVIDIA GeForce ", "")}</div>
                <div className="text-[12px] text-mute">Driver {g.driver}</div>
                <div className="mt-5 grid grid-cols-3 gap-3">
                  <Gauge label="VRAM" value={g.mem_used / g.mem_total} text={`${(g.mem_used / 1024).toFixed(1)} GB`} />
                  <Gauge label="Load" value={g.util / 100} text={`${g.util}%`} />
                  <Gauge label="Temp" value={g.temp / 90} text={`${g.temp}°C`} />
                </div>
              </>
            ) : <div className="text-dim">No NVIDIA GPU detected. Rendering needs NVENC.</div>}
          </div>

          <div className="rise card relative overflow-hidden p-5" style={{ animationDelay: "120ms" }}>
            <div className="pointer-events-none absolute -top-20 -right-20 h-56 w-56 rounded-full bg-peacock/20 blur-3xl" />
            <div className="mb-4 flex items-center gap-2 text-[12px] font-medium uppercase tracking-[0.14em] text-mute"><Sparkles size={14} /> Claude</div>
            {sys.claude ? (
              <>
                <div className="font-display text-2xl font-semibold">Claude Code</div>
                <div className="font-mono text-[12px] text-peacock">{sys.claude}</div>
                <p className="mt-4 text-[13px] leading-relaxed text-dim">The Claude tab runs your installed <span className="font-mono text-fg">claude</span> CLI, so it uses whichever account you signed in with: a Pro / Max subscription or an API key. FreeFrame never sees your credentials.</p>
              </>
            ) : (
              <>
                <div className="font-display text-2xl font-semibold">Not connected</div>
                <p className="mt-3 text-[13px] text-dim">Install Claude Code, then run <span className="font-mono text-fg">claude</span> once to sign in with your Claude subscription:</p>
                <pre className="mt-3 rounded-xl bg-black/40 p-3 font-mono text-[12px] text-fg shadow-[0_0_0_1px_var(--color-line)]">irm https://claude.ai/install.ps1 | iex{"\n"}claude</pre>
              </>
            )}
          </div>

          <div className="rise card col-span-2 p-5" style={{ animationDelay: "160ms" }}>
            <div className="mb-4 flex items-center gap-2 text-[12px] font-medium uppercase tracking-[0.14em] text-mute"><Terminal size={14} /> Local engines</div>
            <div className="grid grid-cols-3 gap-x-8 gap-y-1">
              <Row ok={sys.ffmpeg} label="FFmpeg (NVENC + libass)" />
              <Row ok={sys.envs.main} label="Transcribe & render engine" />
              <Row ok={sys.models.whisper_te} label="Telugu speech model" />
              <Row ok={sys.envs.tts} label="Voice clone · English / Hindi" />
              <Row ok={sys.envs.indicf5} label="Voice clone · Telugu" />
              <Row ok={sys.models.hf_cache} label="Model cache" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function Row({ ok, label }: { ok: boolean; label: ReactNode }) {
  return (
    <div className="flex items-center gap-2.5 py-2 text-[13px]">
      <span className={clsx("grid h-5 w-5 place-items-center rounded-full", ok ? "bg-peacock/15 text-peacock" : "bg-rose/15 text-rose")}>{ok ? <Check size={12} /> : <X size={12} />}</span>
      <span className={ok ? "text-fg" : "text-dim"}>{label}</span>
    </div>
  );
}

function Gauge({ label, value, text }: { label: string; value: number; text: string }) {
  const r = 30, c = 2 * Math.PI * r;
  return (
    <div className="flex flex-col items-center">
      <svg width="78" height="78" viewBox="0 0 78 78" className="-rotate-90">
        <circle cx="39" cy="39" r={r} stroke="rgb(255 255 255 / .07)" strokeWidth="6" fill="none" />
        <circle cx="39" cy="39" r={r} stroke="url(#gg)" strokeWidth="6" fill="none" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - Math.min(Math.max(value, 0), 1))} style={{ transition: "stroke-dashoffset 700ms var(--ease-out)" }} />
        <defs><linearGradient id="gg"><stop offset="0" stopColor="#22c7b5" /><stop offset="1" stopColor="#ff8a1f" /></linearGradient></defs>
      </svg>
      <div className="-mt-[52px] mb-[26px] font-mono text-[13px] font-medium tnum">{text}</div>
      <div className="text-[11px] uppercase tracking-[0.14em] text-mute">{label}</div>
    </div>
  );
}
