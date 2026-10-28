import clsx from "clsx";
import { Fragment, type ReactNode } from "react";

/**
 * Renders a prompt the way Prompt Motion shows one: section tags quiet, field values highlighted.
 * ⟦value⟧ marks a field; an unclosed ⟦ (mid-stream) highlights to the end.
 */
export function PromptText({ text, streaming, className }: { text: string; streaming?: boolean; className?: string }) {
  const lines = text.split("\n");
  let open = false;
  return (
    <div className={clsx("text-[13.5px] leading-[1.7] text-fg/90 [overflow-wrap:anywhere]", className)}>
      {lines.map((ln, i) => {
        const last = i === lines.length - 1;
        const caret = streaming && last ? <span className="caret ml-0.5 inline-block h-[1.05em] w-[7px] translate-y-[3px] rounded-[2px] bg-marigold" /> : null;
        if (/^\s*<\/?[a-z_-]+>\s*$/i.test(ln)) {
          const closing = ln.trim().startsWith("</");
          return (
            <div key={i} className={clsx("font-mono text-[11.5px] tracking-tight text-peacock-hi/75", closing ? "mb-2.5" : "mt-0.5")}>
              {ln.trim()}{caret}
            </div>
          );
        }
        const parts: ReactNode[] = [];
        let buf = "";
        const flush = (k: string) => {
          if (!buf) return;
          parts.push(open
            ? <mark key={k} className="rounded-[5px] bg-marigold/15 px-[3px] py-px text-marigold-hi shadow-[inset_0_0_0_1px_rgb(255_138_31/.25)]">{buf}</mark>
            : <Fragment key={k}>{buf}</Fragment>);
          buf = "";
        };
        [...ln].forEach((ch, j) => {
          if (ch === "⟦") { flush(`${j}a`); open = true; }
          else if (ch === "⟧") { flush(`${j}b`); open = false; }
          else buf += ch;
        });
        flush("end");
        const numbered = /^\d+\.\s/.test(ln);
        return (
          <div key={i} className={clsx(ln.trim() === "" ? "h-3" : numbered ? "pl-5 -indent-5" : "")}>
            {parts}{caret}
          </div>
        );
      })}
    </div>
  );
}
