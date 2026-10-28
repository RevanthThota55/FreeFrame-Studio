import { E, rr, seg, spring, txt, type Draw } from "./engine";
import { basic } from "./previews/basic";
import { film } from "./previews/film";
import { scene } from "./previews/scene";
import { seam } from "./previews/seam";
import { type } from "./previews/type";

/** id → preview. Ids match .claude/skills/motion-director/moves*.json. */
export const PREVIEWS: Record<string, Draw> = { ...basic, ...type, ...scene, ...film, ...seam };

/** Generic preview for a move without a bespoke one: shows its category's gesture. */
export function fallback(cat: string): Draw {
  return (g, t) => {
    const { ctx, w, h, p } = g, k = spring(t - 0.1, 240, 18), e = E.inOut(seg(t, 0.1, 0.6));
    if (cat === "transition") { ctx.fillStyle = p.a; ctx.fillRect(0, 0, w * e, h); return; }
    if (cat === "type") { txt(g, "Aa", w / 2, h / 2 + (1 - k) * h * 0.3, h * 0.32); return; }
    ctx.translate(w / 2, h / 2); ctx.scale(k, k); ctx.fillStyle = p.b; rr(ctx, -h * 0.18, -h * 0.18, h * 0.36, h * 0.36, h * 0.08); ctx.fill();
  };
}
