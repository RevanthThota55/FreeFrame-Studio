import type { ReactNode } from "react";

/** Tiny, safe markdown for Claude replies: headings, bullets, numbered lists, **bold**, `code`. No HTML injection. */
function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m: RegExpExecArray | null, k = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    out.push(tok.startsWith("**")
      ? <strong key={k++} className="font-semibold text-fg">{tok.slice(2, -2)}</strong>
      : <code key={k++} className="rounded-md bg-white/[.07] px-1.5 py-0.5 font-mono text-[12px] text-marigold-hi">{tok.slice(1, -1)}</code>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  const flush = () => {
    if (!list) return;
    const L = list;
    blocks.push(L.ordered
      ? <ol key={blocks.length} className="my-1.5 list-decimal space-y-1 pl-5 marker:text-mute">{L.items.map((t, i) => <li key={i}>{inline(t)}</li>)}</ol>
      : <ul key={blocks.length} className="my-1.5 space-y-1 pl-1">{L.items.map((t, i) => <li key={i} className="flex gap-2"><span className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-marigold" /><span>{inline(t)}</span></li>)}</ul>);
    list = null;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const b = /^\s*[-*•]\s+(.*)$/.exec(line), n = /^\s*\d+[.)]\s+(.*)$/.exec(line), h = /^#{1,4}\s+(.*)$/.exec(line);
    if (b || n) {
      const ordered = !!n;
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] }; }
      list.items.push((b ?? n)![1]);
      continue;
    }
    flush();
    if (h) blocks.push(<div key={blocks.length} className="mt-3 mb-1 font-display text-[15px] font-semibold text-fg">{inline(h[1])}</div>);
    else if (line.trim()) blocks.push(<p key={blocks.length} className="my-1.5">{inline(line)}</p>);
  }
  flush();
  return <div className="text-[14px] leading-relaxed text-dim">{blocks}</div>;
}
