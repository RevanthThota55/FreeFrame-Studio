import { useEffect, useRef } from "react";
import { mount, studioPal, type Draw } from "./engine";
import { PREVIEWS, fallback } from "./previews";

/** A looping, deterministic canvas preview of one motion move (shared ticker, pauses off-screen). */
export function MovePreview({ id, cat, accent, dur = 2.4, className }: { id: string; cat: string; accent?: string[]; dur?: number; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const draw: Draw = PREVIEWS[id] ?? fallback(cat);
    const pal = studioPal(accent);
    // Offset each loop a little so a grid of cards doesn't pulse in unison.
    const offset = [...id].reduce((a, c) => a + c.charCodeAt(0), 0) % 97 / 97 * dur;
    return mount(el, draw, dur, () => pal, offset, id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, cat, dur, accent?.join(",")]);
  return <canvas ref={ref} className={className} aria-hidden />;
}
