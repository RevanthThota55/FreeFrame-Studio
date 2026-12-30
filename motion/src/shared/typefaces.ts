// Offline type library (all SIL OFL, bundled from @fontsource). Pick per style card in
// .claude/skills/motion-director/styles.md — never default to the same face twice in a row.
import {continueRender, delayRender} from 'remotion';
import '@fontsource/anton';
import '@fontsource/bebas-neue';
import '@fontsource/archivo-black';
import '@fontsource-variable/syne';
import '@fontsource-variable/unbounded';
import '@fontsource-variable/space-grotesk';
import '@fontsource-variable/inter-tight';
import '@fontsource/instrument-serif';
import '@fontsource/instrument-serif/400-italic.css';
import '@fontsource-variable/fraunces';
import '@fontsource-variable/fraunces/wght-italic.css';
import '@fontsource/dm-serif-display';
import '@fontsource-variable/playfair-display';
import '@fontsource-variable/jetbrains-mono';
import '@fontsource/ibm-plex-mono';
import '@fontsource/ibm-plex-mono/700.css';
import '@fontsource-variable/caveat';
import '@fontsource/press-start-2p';
import '@fontsource/vt323';
import '@fontsource/rubik-mono-one';
import '@fontsource-variable/bricolage-grotesque';
import '@fontsource-variable/geist';
import '@fontsource-variable/geist-mono';
import '@fontsource/yellowtail';
import '@fontsource/kaushan-script';
import '@fontsource/pinyon-script';
import '@fontsource/noto-nastaliq-urdu/400.css';
import '@fontsource/noto-nastaliq-urdu/700.css';
import '@fontsource-variable/cormorant-garamond';
import '@fontsource-variable/cormorant-garamond/wght-italic.css';

export const FACE = {
  anton: "'Anton', sans-serif",                         // condensed poster shout
  bebas: "'Bebas Neue', sans-serif",                    // tall condensed caps
  archivo: "'Archivo Black', sans-serif",               // fat grotesk
  syne: "'Syne Variable', sans-serif",                  // art-school wide/expressive
  unbounded: "'Unbounded Variable', sans-serif",        // round geometric, techy
  spaceGrotesk: "'Space Grotesk Variable', sans-serif", // quirky tech grotesk
  interTight: "'Inter Tight Variable', sans-serif",     // neutral Swiss
  instrument: "'Instrument Serif', serif",              // editorial display serif
  fraunces: "'Fraunces Variable', serif",               // soft wonky serif (opsz/SOFT)
  dmSerif: "'DM Serif Display', serif",                 // high-contrast fashion serif
  playfair: "'Playfair Display Variable', serif",       // classic didone
  jetbrains: "'JetBrains Mono Variable', monospace",    // code
  plexMono: "'IBM Plex Mono', monospace",               // technical labels
  caveat: "'Caveat Variable', cursive",                 // marker / handwriting
  pixel: "'Press Start 2P', monospace",                 // 8-bit
  vt323: "'VT323', monospace",                          // CRT terminal
  rubikMono: "'Rubik Mono One', sans-serif",            // chunky arcade caps
  bricolage: "'Bricolage Grotesque Variable', sans-serif",
  geist: "'Geist Variable', sans-serif",
  geistMono: "'Geist Mono Variable', monospace",
  yellowtail: "'Yellowtail', cursive",                  // retro brush script (lyric accents)
  kaushan: "'Kaushan Script', cursive",                 // energetic brush script
  cormorant: "'Cormorant Garamond Variable', serif",    // literary Garamond (poetry, letters)
  pinyon: "'Pinyon Script', cursive",                   // copperplate dip-pen script
  nastaliq: "'Noto Nastaliq Urdu', serif",             // Urdu Nastaliq calligraphy
} as const;
export type FaceKey = keyof typeof FACE;

// Block the render until every face is actually loaded (CSS @font-face loads lazily).
const handle = delayRender('typefaces');
Promise.all(Object.values(FACE).map((f) => document.fonts.load(`700 64px ${f}`).catch(() => null)))
  .then(() => document.fonts.ready)
  .finally(() => continueRender(handle));
