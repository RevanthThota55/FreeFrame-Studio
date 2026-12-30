import { create } from "zustand";
import { toast } from "sonner";
import { api, type JobEvent, type JobInfo, type Mode } from "./api";

export type Route = { page: "director" } | { page: "create" } | { page: "session"; id: string } | { page: "home" } | { page: "project"; id: string } | { page: "renders" } | { page: "refs" } | { page: "system" };

type Listener = (job: JobInfo) => void;

interface State {
  route: Route;
  go: (r: Route) => void;
  jobs: Record<string, JobInfo>;
  events: Record<string, JobEvent[]>;
  /** bumps whenever any job finishes, so pages can refetch */
  tick: number;
  track: (job: JobInfo, onDone?: Listener) => void;
  /** Prompt Lab drawer */
  labOpen: boolean;
  setLab: (open: boolean) => void;
  /** a prompt handed to the Create composer from elsewhere (Prompt Lab → "Send to Create") */
  composerSeed: { prompt: string; mode?: Mode } | null;
  seedComposer: (seed: { prompt: string; mode?: Mode } | null) => void;
}

const routeFromHash = (): Route => {
  const h = location.hash.slice(2);
  if (h.startsWith("director/")) return { page: "director" };
  if (h.startsWith("project/")) return { page: "project", id: decodeURIComponent(h.slice(8)) };
  if (h.startsWith("s/")) return { page: "session", id: decodeURIComponent(h.slice(2)) };
  if (h === "director" || h === "renders" || h === "refs" || h === "system") return { page: h };
  if (h === "projects") return { page: "home" };
  return { page: "create" };
};
const hashFor = (r: Route) =>
  r.page === "project" ? `#/project/${encodeURIComponent(r.id)}` : r.page === "session" ? `#/s/${encodeURIComponent(r.id)}`
  : r.page === "create" ? "#/" : r.page === "home" ? "#/projects" : `#/${r.page}`;

export const useStore = create<State>((set, get) => ({
  route: routeFromHash(),
  go: (r) => {
    if (hashFor(r) !== location.hash) history.pushState(null, "", hashFor(r));
    set({ route: r });
  },
  jobs: {},
  events: {},
  tick: 0,
  labOpen: false,
  setLab: (labOpen) => set({ labOpen }),
  composerSeed: null,
  seedComposer: (composerSeed) => set({ composerSeed }),
  track: (job, onDone) => {
    set((s) => ({ jobs: { ...s.jobs, [job.id]: job }, events: { ...s.events, [job.id]: s.events[job.id] ?? [] } }));
    const es = new EventSource(`/api/jobs/${job.id}/events`);
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data) as JobEvent;
      set((s) => {
        const evs = [...(s.events[job.id] ?? []), ev];
        const j = s.jobs[job.id];
        const next = ev.type === "status" ? { ...j, status: ev.status } : ev.type === "claude_init" ? { ...j, session_id: ev.session_id } : j;
        return { events: { ...s.events, [job.id]: evs }, jobs: { ...s.jobs, [job.id]: next } };
      });
    };
    es.addEventListener("end", (m) => {
      es.close();
      const final = JSON.parse((m as MessageEvent).data) as JobInfo;
      set((s) => ({ jobs: { ...s.jobs, [job.id]: final }, tick: s.tick + 1 }));
      if (final.status === "done") toast.success(`${final.title}`, { description: "Finished" });
      else if (final.status === "failed") toast.error(`${final.title}`, { description: lastLog(get().events[job.id]) ?? "Failed" });
      onDone?.(final);
    });
  },
}));

window.addEventListener("popstate", () => useStore.setState({ route: routeFromHash() }));

export function lastLog(evs?: JobEvent[]) {
  if (!evs) return undefined;
  for (let i = evs.length - 1; i >= 0; i--) {
    const e = evs[i];
    if (e.type === "log") return e.text;
    if (e.type === "claude_tool") return `${e.tool} · ${e.summary}`;
    if (e.type === "claude_text") return e.text;
  }
  return undefined;
}

/** Re-attach to jobs still running after a page reload. */
export async function resumeJobs() {
  const js = await api.jobs();
  const { track } = useStore.getState();
  js.filter((j) => j.kind !== "prompt" && (j.status === "queued" || j.status === "running")).forEach((j) => track(j));
}
