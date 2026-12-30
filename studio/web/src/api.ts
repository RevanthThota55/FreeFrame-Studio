export type Lang = "en" | "hi" | "te";

export interface Project {
  id: string; file: string; source: string; size: number; mtime: number;
  lang: Lang | null; prepped: boolean; words: number; plans: string[]; renders: number;
  thumb: string; duration: number; width: number; height: number;
}

export interface Word { w: string; s: number; e: number; p?: number }
export interface TSegment { id: number; s: number; e: number; text: string; w0: number; w1: number }
export interface Transcript { source: string; lang: Lang; duration: number; segments: TSegment[]; words: Word[] }

export interface Seg { s: number; e: number; zoom?: number; push?: boolean }
export interface Overlay { type: "hook" | "callout" | "lower_third" | "cta" | string; text?: string; title?: string; subtitle?: string; t?: number; src?: number; d?: number; color?: string }
export interface Plan {
  source: string; format: "reel" | "youtube" | "square"; lang: Lang; output: string; fps?: number;
  segments: Seg[]; auto_zoom?: boolean; captions?: { enabled: boolean; style: string };
  overlays?: Overlay[]; progress_bar?: boolean; [k: string]: unknown;
}

export interface Render { name: string; url: string; size: number; mtime: number; srt: string | null; thumb: string; duration: number; width: number; height: number }

export interface StyleCard {
  name: string; label: string; creator: string | null; summary: string; formats: string[]; preset: Record<string, unknown>;
  refs: string[]; updated: string; playbook: string; playbook_path: string; written: boolean;
  /** draft = collecting reels, study = enough reels but playbook not finalised, ready, stale = reels changed since */
  status: "draft" | "study" | "ready" | "stale"; usable: boolean; min_reels: number; max_reels: number; board: string | null; finalized?: string;
  stats?: { refs: number; duration_median: number; avg_shot_s: number | null; wpm: number | null; first_word_s: number | null; cuts_per_min: number };
}

export interface RefItem {
  name: string; style: string | null; hook: string | null; wpm?: number;
  url: string | null; video: string; sheet: string | null; thumb: string | null; creator: string | null;
  title: string | null; description: string; duration: number; width: number; height: number; size: number; mtime: number;
  cuts: number[]; shots: number; avg_shot_s: number;
}

export interface JobInfo {
  id: string; kind: "prep" | "render" | "claude" | "prompt" | "ref"; project: string; title: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled" | "cancelling";
  created: number; started: number | null; ended: number | null; result: any; session_id: string | null;
}
export type JobEvent =
  | { i: number; type: "status"; status: JobInfo["status"] }
  | { i: number; type: "log"; text: string }
  | { i: number; type: "claude_init"; model: string; session_id: string }
  | { i: number; type: "claude_text"; text: string }
  | { i: number; type: "claude_tool"; tool: string; summary: string }
  | { i: number; type: "claude_result"; text: string; cost_usd: number; turns: number; duration_ms: number; is_error: boolean }
  | { i: number; type: "delta"; text: string }
  | { i: number; type: "phase"; phase: "thinking" | "writing" | "tool" }
  | { i: number; type: "thinking"; tokens: number };

export interface System {
  gpu: { name: string; mem_total: number; mem_used: number; temp: number; util: number; driver: string } | null;
  claude: string | null; ffmpeg: boolean; envs: Record<string, boolean>; models: Record<string, boolean>;
  langs: Record<Lang, string>; caption_styles: string[]; queue: number;
}

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail ?? msg; } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  system: () => req<System>("GET", "/api/system"),
  projects: () => req<Project[]>("GET", "/api/projects"),
  project: (id: string) => req<Project>("GET", `/api/projects/${id}`),
  transcript: (id: string) => req<Transcript>("GET", `/api/projects/${id}/transcript`),
  fixWords: (id: string, edits: { i: number; w: string }[]) => req("PUT", `/api/projects/${id}/transcript/words`, { edits }),
  plan: (id: string, name: string) => req<{ plan: Plan; output: string | null; output_mtime: number | null }>("GET", `/api/projects/${id}/plans/${name}`),
  savePlan: (id: string, name: string, plan: Plan) => req("PUT", `/api/projects/${id}/plans/${name}`, plan),
  render: (id: string, name: string) => req<JobInfo>("POST", `/api/projects/${id}/plans/${name}/render`),
  prep: (id: string, lang: Lang, prompt?: string) => req<JobInfo>("POST", `/api/projects/${id}/prep`, { lang, prompt }),
  renders: () => req<Render[]>("GET", "/api/renders"),
  jobs: (project?: string) => req<JobInfo[]>("GET", `/api/jobs${project ? `?project=${project}` : ""}`),
  cancel: (id: string) => req<JobInfo>("POST", `/api/jobs/${id}/cancel`),
  claude: (project: string, prompt: string, resume?: string | null) => req<JobInfo>("POST", "/api/claude", { project, prompt, resume }),
  reveal: (path: string) => req("POST", "/api/reveal", { path }),
  refs: () => req<RefItem[]>("GET", "/api/refs"),
  addRef: (b: { url: string; style?: string; lang?: Lang; cookies?: string }) => req<JobInfo>("POST", "/api/refs", b),
  deleteRef: (name: string, style?: string | null) => req("DELETE", `/api/refs/${encodeURIComponent(name)}${style ? `?style=${encodeURIComponent(style)}` : ""}`),
  styles: () => req<StyleCard[]>("GET", "/api/styles"),
  upload: (file: File, onProgress: (f: number) => void) =>
    new Promise<Project>((resolve, reject) => {
      const x = new XMLHttpRequest();
      const fd = new FormData();
      fd.append("file", file);
      x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      x.onload = () => (x.status < 300 ? resolve(JSON.parse(x.responseText)) : reject(new Error(x.responseText)));
      x.onerror = () => reject(new Error("upload failed"));
      x.open("POST", "/api/upload");
      x.send(fd);
    }),
};

export const LANG_META: Record<Lang, { name: string; native: string; glyph: string }> = {
  en: { name: "English", native: "English", glyph: "Aa" },
  hi: { name: "Hindi", native: "हिन्दी", glyph: "अ" },
  te: { name: "Telugu", native: "తెలుగు", glyph: "అ" },
};

// ---------------------------------------------------------------- Create sessions
export type Mode = "reel" | "youtube" | "shorts" | "ad" | "voice";
export interface ModelInfo { id: string; name: string; tag: string; default?: boolean }
export interface Attachment { kind: "video" | "image" | "audio"; path: string; file: string; thumb?: string; duration?: number }
export interface Output { name: string; url: string }
export interface Turn {
  prompt: string; job_id: string; model: string | null; effort: string | null; created: number;
  status: JobInfo["status"]; outputs: Output[]; events: JobEvent[]; result?: { text: string; turns: number; duration_ms: number; is_error: boolean } | null;
}
export interface Session {
  id: string; title: string; mode: Mode; lang: Lang | null; model: string | null; effort: string | null;
  attachments: Attachment[]; project: string | null; created: number; updated: number; claude_session_id: string | null; turns: Turn[];
}
export interface SessionSummary { id: string; title: string; mode: Mode; lang: Lang | null; model: string | null; created: number; updated: number; turns: number; outputs: Output[]; running: boolean }

export const studio = {
  models: () => req<{ models: ModelInfo[]; efforts: string[] }>("GET", "/api/models"),
  sessions: () => req<SessionSummary[]>("GET", "/api/sessions"),
  session: (id: string) => req<Session>("GET", `/api/sessions/${id}`),
  start: (b: { prompt: string; mode: Mode; lang: Lang | null; model: string; effort: string; attachments: Attachment[]; style?: string | null }) =>
    req<{ session: Session; job: JobInfo }>("POST", "/api/sessions", b),
  send: (id: string, b: { prompt: string; model: string; effort: string }) => req<{ session: Session; job: JobInfo }>("POST", `/api/sessions/${id}/messages`, b),
  remove: (id: string) => req("DELETE", `/api/sessions/${id}`),
  upload: (file: File, onProgress: (f: number) => void) =>
    new Promise<Attachment & Partial<Project>>((resolve, reject) => {
      const x = new XMLHttpRequest();
      const fd = new FormData();
      fd.append("file", file);
      x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      x.onload = () => (x.status < 300 ? resolve(JSON.parse(x.responseText)) : reject(new Error(x.responseText)));
      x.onerror = () => reject(new Error("upload failed"));
      x.open("POST", "/api/upload");
      x.send(fd);
    }),
};

// ---------------------------------------------------------------- Prompt Lab
export interface LabMeta {
  styles: { id: string; name: string; best_for: string; palettes: string[][]; faces: Record<string, string>; motion: string }[];
  history: { project: string; style: string; date: string; transitions?: string }[];
  typefaces: { key: string; family: string; note: string }[];
  brands: { id: string; name: string; colors: Record<string, string>; say?: string; notes?: string; logo?: string | null }[];
  skills: { id: string; description: string }[];
  refs: { count: number; tags: Record<string, number> };
  library: number;
  motion?: import("./promptlab/motion/MovesPane").MotionLib;
}
export interface LabPromptMeta { title?: string; concept?: string; style?: string; moves?: string[]; checks?: Record<string, boolean>; what_it_does?: string[]; run_on?: { model?: string; effort?: string }; tags?: string[] }
export interface LabVersion {
  n: number; created: number; op: string; instruction?: string | null; source: "claude" | "template" | "edited"; prompt: string; meta: LabPromptMeta;
  model?: string | null; effort?: string | null; template?: string; target?: string; settings?: Record<string, unknown>; cost_usd?: number | null; duration_ms?: number | null;
}
export interface LabThread { id: string; title: string; need: string; template: string; target: string; settings: Record<string, unknown>; created: number; updated: number; starred: boolean; versions: LabVersion[] }
export interface LabThreadSummary { id: string; title: string; need: string; template: string; target: string; created: number; updated: number; starred: boolean; versions: number; concept?: string; source?: string; preview: string }
export interface LabRef { url: string; title: string; author: string; tags: string[]; thumb: string | null; size: string }

export const lab = {
  meta: () => req<LabMeta>("GET", "/api/promptlab/meta"),
  refs: (q: string, tags: string[]) => req<LabRef[]>("GET", `/api/promptlab/refs?q=${encodeURIComponent(q)}&tags=${encodeURIComponent(tags.join(","))}`),
  craft: (b: Record<string, unknown>) => req<{ job: JobInfo; thread: string }>("POST", "/api/promptlab/craft", b),
  save: (b: Record<string, unknown>) => req<{ thread: string; version: LabVersion }>("POST", "/api/promptlab/save", b),
  library: () => req<LabThreadSummary[]>("GET", "/api/promptlab/library"),
  thread: (id: string) => req<LabThread>("GET", `/api/promptlab/library/${id}`),
  patch: (id: string, b: { starred?: boolean; title?: string }) => req("PATCH", `/api/promptlab/library/${id}`, b),
  remove: (id: string) => req("DELETE", `/api/promptlab/library/${id}`),
};
