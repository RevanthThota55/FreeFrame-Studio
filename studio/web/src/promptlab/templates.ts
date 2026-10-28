import type { Concept, Move } from "./motion/MovesPane";
import { BarChart3, Box, Clapperboard, Hexagon, Lightbulb, MapPin, Megaphone, MousePointerClick, Shapes, Smartphone, Sparkles, Type, type LucideIcon } from "lucide-react";

/**
 * Prompt Lab templates: Prompt Motion-style prompts (<direction> <structure> <build> <gotchas> <start>),
 * where every part a person would change is a field. Values from fields are wrapped in ⟦ ⟧ so the UI can
 * highlight them; copy() strips the brackets. Claude rewrites this mechanical fill into a unique prompt.
 */

export type TargetId = "html" | "remotion" | "three" | "freeframe" | "genvideo";
export type Creativity = "safe" | "balanced" | "wild";
export type Pace = "calm" | "balanced" | "frantic";
export type Polish = "quick" | "standard" | "obsessive";
export type LabLang = "en" | "hi" | "te";

export interface LabSettings {
  size: string; length: number; bpm: number; palette: string; typeface: string; style: string; lang: LabLang;
  brand: string; must: string; avoid: string; tags: string[];
  creativity: Creativity; pace: Pace; polish: Polish;
  soundtrack: boolean; voiceover: boolean; loop: boolean; storyboard: boolean; banTells: boolean;
  /** Motion library picks: move ids (AE-grade element animations + seams) and a concept archetype id or "auto". */
  moves: string[]; concept: string;
  /** Prompt engineering: "directed" (house format) or "freedom" (short, ambitious); the real material to build from. */
  prompt_style: "directed" | "freedom"; url: string; promise: string; moments: string; assets: string[]; reference: string;
}

export const DEFAULT_SETTINGS: LabSettings = {
  size: "1920x1080", length: 15, bpm: 120, palette: "", typeface: "auto", style: "auto", lang: "en", brand: "", must: "", avoid: "",
  tags: [], creativity: "balanced", pace: "balanced", polish: "standard",
  soundtrack: true, voiceover: false, loop: false, storyboard: true, banTells: true, moves: [], concept: "auto",
  prompt_style: "directed", url: "", promise: "", moments: "", assets: [], reference: "",
};

export const SIZES = [
  { id: "1920x1080", label: "16:9", hint: "YouTube · landscape" },
  { id: "1080x1920", label: "9:16", hint: "Reels · Shorts" },
  { id: "1080x1080", label: "1:1", hint: "Feed square" },
  { id: "1080x1350", label: "4:5", hint: "Feed portrait" },
];

export const TARGETS: { id: TargetId; name: string; sub: string }[] = [
  { id: "html", name: "Claude Code", sub: "HTML → MP4" },
  { id: "remotion", name: "Remotion", sub: "React video" },
  { id: "three", name: "three.js", sub: "Real-time 3D" },
  { id: "freeframe", name: "FreeFrame", sub: "This studio" },
  { id: "genvideo", name: "Video models", sub: "Veo · Kling · Sora" },
];

export const PM_TAGS = ["Product UI", "Phone", "Charts", "Diagrams", "Kinetic type", "Shapes", "Particles", "Characters", "Photos", "Music", "Code"];

export interface Template {
  id: string; name: string; sub: string; icon: LucideIcon; tags: string[];
  defaults: Partial<LabSettings>; target?: TargetId; keywords: RegExp;
  noun: string; purpose: (theme: string) => string;
  idea: string; signature: string; range: string; camera: string; bans?: string;
  beats: string[]; does: string[];
}

const H = (v: string | number) => `⟦${v}⟧`;

export const TEMPLATES: Template[] = [
  {
    id: "freeform", name: "Freeform", sub: "Claude picks the format", icon: Sparkles, tags: [], keywords: /^$/,
    defaults: {}, noun: "motion graphics video", purpose: (t) => `about ${H(t)}`,
    idea: "Choose the format that suits the brief best, pick one visual concept, name it in one line and commit to it.",
    signature: "Design one signature moment first and build every other shot toward it.",
    range: "Keep one idea per beat phrase and let each shot grow out of the previous one.",
    camera: "one consistent camera language for the whole piece",
    beats: ["First second: the hook, already moving.", "Then one idea per phrase, each made out of the last.", "Payoff: the signature moment.", "End: the title or call to action."],
    does: ["Forces one named concept instead of a tour of effects", "Times every move to a beat grid", "Bans the usual AI-made giveaways", "Reviews stills before the final render"],
  },
  {
    id: "showreel", name: "Showreel", sub: "Prove the range", icon: Shapes, tags: ["Kinetic type", "Shapes", "Music"], keywords: /showreel|reel of|portfolio|show ?off|motion designer/i,
    defaults: { length: 15, bpm: 120, size: "1920x1080", loop: true }, noun: "motion design showreel",
    purpose: (t) => (t ? `built around ${H(t)}` : "that proves world-class motion design range"),
    idea: "Pick one visual concept from the theme (for example \"a line becomes type becomes a city\"), name it in one line and commit to it.",
    signature: "Build toward one signature transformation in the last full bar: the frame someone would screenshot.",
    range: "Show range in equal shares of time: kinetic type, a shape morph, a 2D-to-3D moment, a data or UI moment, and an end title.",
    camera: "one camera that keeps travelling forward through the scenes",
    beats: ["Bar 1: the hook, already moving on frame one.", "Then one technique per bar, each grown out of the last.", "Last full bar: the signature transformation.", "Final half bar: the end title."],
    does: ["Commits to one concept with every shot made from the last", "Shows range in equal shares instead of random effects", "Locks every move to the beat", "Loops cleanly for social"],
  },
  {
    id: "product", name: "Product film", sub: "Launch an app or product", icon: Smartphone, tags: ["Product UI", "Phone", "Music"], keywords: /launch|app\b|product|startup|saas|feature/i,
    defaults: { length: 20, bpm: 112 }, noun: "product launch film", purpose: (t) => `for ${H(t)}`,
    idea: "Find the one thing the product does that nobody else does and turn it into a single visual metaphor that carries every scene.",
    signature: "The signature moment is the product's core action shown on its real interface, clearer than any screenshot.",
    range: "Rebuild the interface as clean vector shapes (no screenshots); at most three features, one per scene, one line of copy each.",
    camera: "close product-hero framing with slow push-ins; one whip transition at most",
    beats: ["0–2 s: the problem, in one image.", "Then one feature per section, each entering out of the previous scene's shapes.", "Payoff: the core action, full frame, on the drop.", "Last 2 s: logo and one call to action."],
    does: ["Turns the product's unique action into one metaphor", "Rebuilds UI as vectors so it stays crisp", "Caps it at three features with one line each", "Ends on a clear call to action"],
  },
  {
    id: "explainer", name: "Explainer", sub: "Make an idea click", icon: Lightbulb, tags: ["Diagrams", "Charts"], keywords: /explain|how .* works|what is|teach|tutorial|concept/i,
    defaults: { length: 30, bpm: 96 }, noun: "animated explainer", purpose: (t) => `of ${H(t)}`,
    idea: "Explain it with one diagram that builds up piece by piece: every new idea is added to the same diagram, never a new slide.",
    signature: "The signature moment is the zoom out where the finished diagram shows the whole idea at once.",
    range: "Label things only when they first appear; arrows and lines draw on in reading order; one idea per phrase.",
    camera: "a flat 2D camera that pans and zooms across one large canvas",
    beats: ["0–2 s: the question, as one striking image.", "Then three steps, each adding a part to the diagram.", "Payoff: zoom out to the complete diagram.", "End: the one-sentence takeaway."],
    does: ["Builds one growing diagram instead of slides", "Reveals labels in reading order", "Pays off with a zoom-out that makes it click", "Ends on a single takeaway"],
  },
  {
    id: "kinetic", name: "Kinetic type", sub: "Words that move", icon: Type, tags: ["Kinetic type", "Music"], keywords: /lyric|quote|kinetic|typograph|manifesto|words/i,
    defaults: { length: 15, bpm: 124 }, noun: "kinetic typography piece", purpose: (t) => `for ${H(t)}`,
    idea: "Pick one typographic behaviour that mirrors what the words mean (they stretch, stack, crack or breathe) and use it throughout.",
    signature: "The signature moment is one word that fills the frame edge to edge on the drop.",
    range: "Per-letter springs with 20–40 ms stagger, words swapping in place inside masks, scale-crops and breathing tracking; never a whole line appearing at once.",
    camera: "the type moves and the camera stays locked, except one push on the payoff",
    beats: ["One word or short phrase per beat, in reading order.", "Every 2 bars the layout system changes (stack, grid, scale-crop).", "Payoff: the key word fills the frame on the drop.", "End: the full line, set calmly."],
    does: ["Ties the type behaviour to the meaning of the words", "Reveals words in reading order, never all at once", "Changes the layout system every two bars", "Lands the key word full-frame on the drop"],
  },
  {
    id: "logo", name: "Logo reveal", sub: "Make the mark land", icon: Hexagon, tags: ["Shapes"], keywords: /logo|brand mark|ident|intro/i,
    defaults: { length: 8, bpm: 100 }, noun: "logo reveal", purpose: (t) => `for ${H(t)}`,
    idea: "Build the mark out of something that means something for the brand (its product, its city, its sound), not out of particles.",
    signature: "The signature moment is the frame where the last piece snaps into place and the mark is complete.",
    range: "Keep the logo's real proportions and colours; the wordmark arrives after the symbol, never with it.",
    camera: "one slow push-in that stops exactly on the snap",
    beats: ["0–1 s: the raw material appears.", "Then it assembles over 2–3 bars, accelerating.", "A 0.4 s stillness, then the snap.", "End: symbol and wordmark held for 2 s."],
    does: ["Builds the mark from brand meaning, not particles", "Keeps the real logo proportions", "Uses a stillness so the snap lands", "Holds the end frame long enough to read"],
  },
  {
    id: "data", name: "Data story", sub: "Numbers with drama", icon: BarChart3, tags: ["Charts"], keywords: /data|chart|stats|numbers|growth|report|metric/i,
    defaults: { length: 20, bpm: 104 }, noun: "data story", purpose: (t) => `about ${H(t)}`,
    idea: "Use one chart type, introduce it simply, then transform it to reveal the surprising point. Numbers come only from the brief.",
    signature: "The signature moment is when the chart morphs and the surprising number takes over the frame.",
    range: "Bars, lines or dots grow from zero with ease-out; numbers count up in tabular figures; axes stay minimal.",
    camera: "flat and steady, zooming into the one data point that matters",
    beats: ["0–2 s: the headline number.", "Then the chart builds, one series per bar.", "Payoff: the chart transforms to show the twist.", "End: the source line and the takeaway."],
    does: ["Uses only the numbers you give it", "One chart type, transformed for the reveal", "Counts numbers up in tabular figures", "Credits the source on screen"],
  },
  {
    id: "ui", name: "UI walkthrough", sub: "One object morphs through the app", icon: MousePointerClick, tags: ["Product UI", "Phone", "Shapes"], keywords: /walkthrough|onboarding|flow|ui|screen|dashboard/i,
    defaults: { length: 20, bpm: 116 }, noun: "UI motion walkthrough", purpose: (t) => `of ${H(t)}`,
    idea: "One interface element (a button, a card or a cursor) travels through the whole flow and becomes each next screen.",
    signature: "The signature moment is that element morphing into the final screen in one continuous move.",
    range: "Interface rebuilt as vector shapes; real taps with a 0.97 press scale; screens never cut, they grow out of the element.",
    camera: "a phone-sized frame with gentle parallax that follows the element",
    beats: ["0–2 s: the element alone on screen.", "Then one step of the flow per bar, each made from the same element.", "Payoff: the finished state.", "End: app name and call to action."],
    does: ["Carries one element through every screen", "Never cuts between screens", "Shows real taps with press feedback", "Keeps the UI crisp as vectors"],
  },
  {
    id: "world3d", name: "3D world", sub: "A camera move through space", icon: Box, tags: ["Shapes", "Particles"], keywords: /3d|three|world|space|room|architecture/i,
    defaults: { length: 20, bpm: 90 }, target: "three", noun: "real-time 3D film", purpose: (t) => `set in a world built from ${H(t)}`,
    idea: "Design the world around one signature shot first, then plan every other shot to build toward it.",
    signature: "The signature shot is a pull-back that reveals the whole world forms the subject (a word, a logo or a shape).",
    range: "Physical materials with varied roughness, soft light and fog for depth; things react to each other.",
    camera: "a film camera: dolly, crane, orbit, push-in and rack focus, one named move per shot",
    beats: ["Shots of about 3 s, each with one named camera move.", "Shot 1: a macro detail with a rack focus.", "Shots 2–4: the world expands around it.", "Shot 5: the signature pull-back; shot 6: settle on the title."],
    does: ["Designs the signature shot first", "Uses a film camera instead of orbit controls", "Real lighting and physical materials", "Renders frame-exact from a ?render mode"],
  },
  {
    id: "short", name: "Short film", sub: "A tiny story with a character", icon: Clapperboard, tags: ["Characters"], keywords: /story|character|short film|cartoon|mascot/i,
    defaults: { length: 30, bpm: 92 }, noun: "animated short", purpose: (t) => `about ${H(t)}`,
    idea: "One character, one want, one obstacle, one turn. Tell it without dialogue.",
    signature: "The signature moment is the turn: the instant the character gets, or loses, what it wants.",
    range: "Character built from simple shapes with squash and stretch; expression through timing, not detail.",
    camera: "staged like a film: wide first, closer with each attempt",
    beats: ["0–3 s: the character and its want.", "Then the obstacle, in three escalating attempts.", "The turn, after a held beat of silence.", "End: the new normal, then the title."],
    does: ["Gives the story a clear want, obstacle and turn", "Acts through timing, not detail", "Escalates in three beats", "Uses silence before the turn"],
  },
  {
    id: "map", name: "City launch map", sub: "Country → state → city", icon: MapPin, tags: ["Diagrams"], keywords: /map|city|now live|launch in|hyderabad|location/i,
    defaults: { length: 15, bpm: 110, size: "1080x1920" }, noun: "launch map film", purpose: (t) => `announcing ${H(t)}`,
    idea: "One continuous zoom from the country to the city, with the launch point glowing as the camera arrives.",
    signature: "The signature moment is the street grid drawing itself out from the pin as the zoom lands.",
    range: "Accurate official outlines, non-scaling strokes, roads revealed radially from the pin, labels set in screen space.",
    camera: "one log-space zoom that keeps the target fixed",
    beats: ["0–2 s: the country outline draws on.", "Log-space zoom to the state, then the city, on the bars.", "Payoff: the pin drops and the roads radiate out.", "End: the headline and the call to action."],
    does: ["One unbroken zoom instead of three cuts", "Accurate outlines with crisp strokes", "Roads radiate from the launch point", "Keeps labels readable at every zoom"],
  },
  {
    id: "ad", name: "Social ad", sub: "Reels / Shorts that sell", icon: Megaphone, tags: ["Product UI", "Kinetic type", "Music"], keywords: /\bad\b|advert|reel|shorts|instagram|promo|sale|offer/i,
    defaults: { length: 20, bpm: 118, size: "1080x1920", voiceover: true }, noun: "vertical social ad", purpose: (t) => `for ${H(t)}`,
    idea: "Lead with the viewer's problem in the first second, then show the product solving it with one visual device.",
    signature: "The signature moment is the benefit landing on the drop, big enough to read on a phone at arm's length.",
    range: "Three benefit scenes at most, one line of copy each; captions only where the screen doesn't already say it.",
    camera: "close and confident, one whip transition between benefits",
    beats: ["0–1 s: the hook (the problem or a bold claim).", "Then three benefits, one per 2 bars.", "Payoff: the product hero moment.", "Last 2.5 s: logo and call to action."],
    does: ["Hooks in the first second", "One benefit per scene, readable on a phone", "Keeps text inside the Reels safe zone", "Ends on logo plus call to action"],
  },
];

export function guessTemplate(need: string): Template | undefined {
  if (!need.trim()) return undefined;
  return TEMPLATES.find((t) => t.id !== "freeform" && t.keywords.test(need));
}

const BASE_BANS = "glows, particle bursts, crossfades, bouncy easing on everything, text and frames in the corners, dead holds, stock icons and UI kits";

/** The quality bar per template: one reference-level line (the playbook's "quality bar"). */
const BAR: Record<string, string> = {
  freeform: "at the level of a top motion studio's portfolio piece",
  showreel: "the reel that gets you hired at a studio like Buck or Tendril, so go all out",
  product: "like an Apple keynote product reveal cut to music",
  explainer: "in the style of a Vox explainer",
  kinetic: "at the level of a Pentagram typographic film",
  logo: "at the level of a Pentagram identity film",
  data: "like a New York Times graphics-desk animation",
  ui: "at the level of a Dribbble top shot",
  world3d: "like a real-time piece from a top three.js studio",
  short: "with the timing of a Pixar short",
  map: "like a Bloomberg news graphic",
  ad: "like the best-performing ad in its category, readable at arm's length",
};

/** What a person can hand over, as the playbook's <inputs> phrases. */
export const ASSETS: { id: string; label: string; ask: string }[] = [
  { id: "logo", label: "Logo", ask: "my logo (or permission to draw a simple mark)" },
  { id: "screens", label: "Screenshots", ask: "3 to 5 real screenshots of the product, in the order a user sees them" },
  { id: "recordings", label: "Screen recordings", ask: "short screen recordings of the key actions" },
  { id: "photos", label: "Photos", ask: "8 to 12 real photos" },
  { id: "clips", label: "Video clips", ask: "real video clips I own" },
  { id: "work", label: "Our past work", ask: "4 to 6 real things we made (screenshot, clip or code of each)" },
  { id: "code", label: "Real code", ask: "a real code snippet worth showing" },
  { id: "colors", label: "Brand colours", ask: "my brand colours as hex codes" },
  { id: "song", label: "A song with a drop", ask: "a royalty-free song around {bpm} BPM with a clear drop (Mixkit is fine)" },
];

export interface DraftCtx { faceFamily?: string; palette?: string; brandName?: string; styleName?: string; concept?: Concept; moves?: Move[]; doctrine?: string[] }

const isVertical = (size: string) => { const [w, h] = size.split("x").map(Number); return h > w; };
const ratio = (size: string) => SIZES.find((s) => s.id === size)?.label ?? size;
const fps = (t: Template, s: LabSettings) => (s.pace === "frantic" || t.id === "showreel" || t.id === "kinetic" ? 60 : 30);
const LANG_LINE: Record<LabLang, string> = {
  en: "",
  hi: `All on-screen text is in ${H("Hindi")}, set in Noto Sans Devanagari, never uppercase-transformed; check conjuncts in the stills.`,
  te: `All on-screen text is in ${H("Telugu")}, set in Noto Sans Telugu, never uppercase-transformed; check conjuncts in the stills.`,
};

/** The instant, offline fill: the playbook's winning shape (inputs, short direction, a chain, a few tricks). */
export function draft(t: Template, target: TargetId, need: string, s: LabSettings, c: DraftCtx = {}): string {
  const theme = need.trim().replace(/\s+/g, " ").replace(/[.]+$/, "");
  const bar = 240 / s.bpm;
  const bars = Math.max(1, Math.round(s.length / bar));
  const palette = s.palette.trim() || c.palette;
  if (target === "genvideo") return draftGenVideo(t, theme, s, palette);
  const subject = theme || "your subject";
  const url = s.url.trim(), promise = s.promise.trim(), moments = s.moments.trim();
  const bans = `Banned: ${[s.banTells ? BASE_BANS : "", t.bans ?? "", s.avoid.trim() ? H(s.avoid.trim()) : ""].filter(Boolean).join(", ")}, anything that looks like a template.`;

  if (s.prompt_style === "freedom") {
    return [
      `Make a ${H(s.length)}-second ${H(ratio(s.size))} ${t.noun} ${t.purpose(subject)}, ${BAR[t.id] ?? BAR.freeform}.`,
      url ? `Study ${H(url)} first and use only what's real.` : "Use only what's real about the subject; never invent facts.",
      "Pick one concept and let every shot grow out of the last.", bans,
      LANG_LINE[s.lang], "Render one still per beat and fix it before the final.",
    ].filter(Boolean).join(" ");
  }

  const ask = ASSETS.filter((a) => s.assets.includes(a.id)).map((a) => a.ask.replace("{bpm}", String(s.bpm)));
  const inputs = ask.length ? ["<inputs>", `Ask me for: ${ask.join(", ")}.`, "</inputs>", ""] : [];
  const concept = c.concept
    ? `Concept: ${H(c.concept.name)}: ${c.concept.idea} Make your own version of it for this subject and name it in one line.`
    : t.idea;
  const direction = [
    `A ${H(s.length)}-second ${H(ratio(s.size))} ${t.noun} ${t.purpose(subject)}, ${BAR[t.id] ?? BAR.freeform}.`,
    url ? `Study ${H(url)} first: its real UI, copy, colours and fonts. Never invent a feature, number or quote.` : "",
    promise ? `The one thing to remember: ${H(promise)}.` : "",
    concept,
    c.concept ? `Signature moment: ${c.concept.signature}` : t.signature,
    moments ? "What the viewer sees is real: the moments listed below, each big enough to read on a phone." : t.range,
    c.moves?.length ? `Motion: ${c.moves.slice(0, 4).map((m) => m.look.replace(/\.$/, "").toLowerCase()).join("; ")}.` : "",
    `Look: ${c.faceFamily ? `${H(c.faceFamily)} only` : "one display face with character (not Inter)"}; ${palette ? `${H(palette)}, one accent used sparingly` : "at most three colours, one accent"}${c.styleName ? `; ${H(c.styleName)} art direction` : ""}. Camera: ${t.camera}.`,
    c.brandName ? `Brand: ${H(c.brandName)}: real name, colours and logo proportions; anything missing is [PLACEHOLDER].` : "",
    s.must.trim() ? `Must include: ${H(s.must.trim())}.` : "",
    LANG_LINE[s.lang],
    s.creativity === "wild" ? "Take a real creative risk: one moment nobody sees coming. Still one concept." : "",
    bans,
  ].filter(Boolean);

  const chain = moments
    ? [`The moments, in order: ${H(moments)}. One per ${Math.max(1, Math.round(bars / 4))} bar${bars >= 8 ? "s" : ""}, each made out of the last.`]
    : t.beats;
  const structure = [
    `${H(s.bpm)} BPM, ${bars} bars, something happens on every beat.`,
    ...chain,
    "A half-beat of stillness right before the signature moment; the ending holds at least 1.5 s.",
    s.voiceover ? "Voiceover: one line of 12 words or fewer per section, written before animating." : "",
    s.loop ? "The final frame matches the first, so it loops." : "",
    isVertical(s.size) ? "Keep words and logos between y=270 and y=1248 (Reels UI covers the rest)." : "",
  ].filter(Boolean);

  const { build, gotchas, deliver } = BUILD[target](t, s);
  const tricks = (c.moves ?? []).slice(0, 2).map((m) => `${m.name}: ${m.recipe}`);
  const start = `${ask.length ? "Ask me for the inputs, then show" : s.storyboard ? "Show" : "Skip the plan and"} ${s.storyboard || ask.length ? "the plan on the beat grid, then build without asking anything else." : "build straight away."} ${deliver}`;
  return [
    ...inputs,
    "<direction>", ...direction, "</direction>", "",
    "<structure>", ...structure, "</structure>", "",
    "<build>", ...[...build.slice(0, 1), ...tricks, ...build.slice(1)].filter(Boolean).map((x, i) => `${i + 1}. ${x}`), "</build>", "",
    "<gotchas>", gotchas, "</gotchas>", "",
    "<start>", start, "</start>",
  ].join("\n");
}

type Build = (t: Template, s: LabSettings) => { build: string[]; gotchas: string; deliver: string };
const review = (s: LabSettings) =>
  s.polish === "quick" ? "" : s.polish === "obsessive"
    ? "Before the full render, export one still per half beat, fix spacing, kerning, contrast and easing, then do a second full pass."
    : "Before the full render, export one still per beat and fix anything cluttered, off the beat or hard to read.";

const BUILD: Record<TargetId, Build> = {
  html: (t, s) => ({
    build: [
      `One HTML file at ${H(s.size)}; every frame is a pure function of t inside seek(t) (no CSS animations, timers or Math.random); capture with Playwright at ${fps(t, s)} fps with 3 sub-frames blended by ffmpeg tmix.`,
      s.soundtrack ? "Score it in code with the Web Audio API on the beat grid (kick, a riser into the signature moment, a hit on the ending) and mux it in." : "",
      review(s),
    ],
    gotchas: "Await document.fonts.ready before the first seek or the opening renders in a fallback face. Never time anything from requestAnimationFrame, or the capture drifts from the audio.",
    deliver: "Give me the MP4 and the HTML file.",
  }),
  remotion: (t, s) => ({
    build: [
      `One Remotion composition at ${H(s.size)}, ${fps(t, s)} fps; every value from useCurrentFrame(), random(seed) only; fonts loaded with delayRender; render with --crf=16.`,
      s.soundtrack ? "An original track on the same beat grid, SFX on contacts, placed with <Audio>." : "",
      review(s),
    ],
    gotchas: "A spring restarts when its Sequence remounts: compute it from the parent frame. Blur filters are slow: apply them only while something moves.",
    deliver: "Give me the MP4 and the composition source.",
  }),
  three: (t, s) => ({
    build: [
      `One HTML page with three.js from a CDN, everything modelled in code, a film camera with one named move per shot, soft key/fill/rim light; a ?render mode computes every frame from t and captures to MP4 at ${H(s.size)}.`,
      s.soundtrack ? "Score it with OfflineAudioContext on the beat grid and mux it in." : "",
      review(s),
    ],
    gotchas: "Tune shadow bias or acne stripes every surface. One seeded random generator, or the render won't match the preview.",
    deliver: "Give me the HTML file and the ?render MP4.",
  }),
  freeframe: (t, s) => ({
    build: [
      `Use the motion-director skill (pick_style.py history and suggest first, log at the end); Remotion scenes in motion/src/private/${H(s.brand || "<brand>")}/ from motion/src/shared; render muted with --crf=16.`,
      s.soundtrack ? `Music with pipeline/synth_music.py modern --dur ${s.length} and drops on the reveals; mix with motion/mix.py (−14 LUFS).` : "",
      review(s),
      "Write the final MP4 to output/.",
    ],
    gotchas: "Clamp spring overshoot on big translations. Spell brand names phonetically for the voice only.",
    deliver: "Put the MP4 in output/ and give me a posting caption.",
  }),
  genvideo: () => ({ build: [], gotchas: "", deliver: "" }),
};

function draftGenVideo(t: Template, theme: string, s: LabSettings, palette?: string) {
  const n = Math.min(4, t.beats.length);
  const step = s.length / n;
  const shots = t.beats.slice(0, n).map((b, i) =>
    `Shot ${i + 1} (${(i * step).toFixed(0)}–${((i + 1) * step).toFixed(0)}s): ${b.replace(/^[^:]*:\s*/, "")} ${i === 0 ? "35 mm, slow push-in." : i === n - 1 ? "50 mm, the camera settles and holds." : "24 mm, one smooth tracking move."}`);
  return [
    `${t.noun.charAt(0).toUpperCase()}${t.noun.slice(1)} about ${H(theme || "your subject")}. ${t.idea}`,
    ...shots,
    `Look: ${palette ? `${H(palette)} palette` : "a restrained palette with one accent colour"}, soft key light with a crisp rim, fine film grain, clean shapes.`,
    `Motion: ${s.pace === "frantic" ? "fast and punchy, cuts on the beat" : s.pace === "calm" ? "slow and weighty, long eased moves" : "confident, eased moves that land on the beat"}, real weight and momentum.`,
    `Audio: ${s.soundtrack ? `${H(s.bpm)} BPM score with soft hits on each reveal` : "none"}${s.voiceover ? ", one calm voiceover line per shot" : ""}.`,
    `Format: ${H(ratio(s.size))}, ${H(s.length)} seconds.`,
    `Avoid: ${["warped text", "garbled letters", "extra fingers", "flicker", "morphing faces", "watermark", "logo distortion", "lens flares", "camera shake", s.avoid.trim()].filter(Boolean).join(", ")}.`,
  ].join("\n");
}

export const strip = (s: string) => s.replace(/[⟦⟧]/g, "");
