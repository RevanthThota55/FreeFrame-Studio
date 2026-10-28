---
id: ui-receipt-morph
fits: ui, product, freeform
style: directed
why: one element carries every screen; real UI moments; springs with a limit; seams are the idea
---
<inputs>
Ask me for: the app name, the 6 to 9 screens a payment goes through (e.g. amount pad, contact picker, confirm,
biometric, sending, done, receipt, split bill), the brand's one accent colour, and a royalty-free track around
118 BPM with a clean drop (Mixkit is fine).
</inputs>

<direction>
A 14-second 9:16 product loop for ⟦APP NAME⟧, at the level of a Dribbble top shot. One element, never cut: the
amount pill is the hero, and every screen is that pill growing, folding or splitting into the next state while
its content swaps with a 2-frame blur. A real thumb (a soft circle, no hand) taps, holds and drags; every press
dips to 0.97 and springs back. Off-white canvas, black UI, one accent ⟦#1F6BFF⟧ used only for the active state.
Inter Display for UI, set tight. Springs everywhere, a tiny overshoot at most, never on text.
Banned: crossfades (every change is the pill morphing), glows, particle bursts, confetti on "done", gradients on
chrome, text or frames in the corners, dead holds over 0.6 s, anything that looks like a template.
</direction>

<structure>
118 BPM, 7 bars, something lands on every beat.
amount pad (digits type in on the beat) → the pill slides up into a contact row → tap a face, the pill becomes
the confirm sheet → hold: a ring draws around the thumb for the biometric → the sheet squeezes into a sending
bar that fills to the beat → beat 24: everything stops for half a beat → the bar snaps into the receipt card on
the drop → swipe: the receipt splits into 3 bill shares → they rejoin into the amount pill. The last frame
equals the first, so it loops.
</structure>

<build>
1. One HTML file at 1080x1920; every style is computed from time inside seek(t); no CSS transitions or timers.
2. The pill is one element whose x, y, width, height and radius each follow the sum of one closed-form spring
   per target change, so it stays a pure function of time and morphs never jump.
3. Content inside the pill swaps on its own clock: out by 40% of the morph, in from 60%, so text never overlaps.
4. Drags are direct manipulation: while held, the value follows the thumb; on release it springs from where it is.
5. Read the track's beat grid with numpy, start on a downbeat and place every tap sound on a measured peak.
6. Capture with Playwright at 60 fps, 4 sub-frames blended with tmix.
7. Before the full render, export one still per beat and fix anything cramped, off-grid or hard to read.
</build>

<gotchas>
Never animate width with scale or the radius goes oval. A morph that changes radius and size together needs
the radius clamped to half the smaller side. The loop stutters unless the thumb's position and speed also match.
</gotchas>

<start>
Ask me for the inputs, then show the state chain on the beat grid before writing code. Hand back the MP4 and source.
</start>
