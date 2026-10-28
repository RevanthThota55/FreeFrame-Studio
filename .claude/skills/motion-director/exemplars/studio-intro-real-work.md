---
id: studio-intro-real-work
fits: logo, world3d, showreel, product, freeform
style: directed
why: an intro made from the studio's real work instead of an abstract metaphor; inputs for the real material
---
<inputs>
Ask me for: the studio name and logo, one short line about what we make, 4 to 6 real things we built (a
screenshot, a short clip or the actual code of each), our two brand colours, and a royalty-free track around
100 BPM with a hit near the end.
</inputs>

<direction>
A 12-second 16:9 studio intro for ⟦STUDIO⟧ at the level of a Pentagram identity film. The work is the star:
every shot is one of the real things we built, shown as it really looks, and each one hands off to the next
through a shared shape (the edge of one screenshot becomes the frame of the next, a line of real code becomes
a road, a UI button becomes the logo's dot). Concept: "made by us": the logo is assembled from pieces of the
real work, and it only appears once the last piece lands. Our two colours, a near-black stage, one confident
typeface. Motion is precise and heavy: things land, they don't float.
Banned: generic props standing in for our work, glows, particle bursts, crossfades (shapes carry every cut),
corner labels and timecodes, camera shake, lens flares, anything that looks like a template.
</direction>

<structure>
100 BPM, 5 bars. b0-2: frame 0 is already a real piece of our work, mid-motion. b2-14: one real piece per two
beats, each made out of the last. b14-16: everything pauses; silence. b16-18: the pieces snap into the logo on
the hit. b18-20: the line about what we make, held 2 s.
</structure>

<build>
1. One HTML file; every frame a pure function of t; capture at 60 fps with 3-sub-frame motion blur.
2. Each handoff is a shared rectangle or path interpolated from one piece's bounds to the next, so cuts never jump.
3. Real code is typeset in a mono and treated as geometry: lines become paths the camera can follow.
4. The logo's parts come from crops of the real work, masked to the mark's shapes, then filled flat on the hit.
5. Score on the 100 BPM grid with a hit on the logo. Render one still per beat, fix, render.
</build>

<gotchas>
Screenshots go soft when scaled past 100%: export at 2x or rebuild key UI as vectors. Keep each real piece on
screen at least 0.6 s or nobody can tell what it is.
</gotchas>

<start>
Ask me for the inputs, show the handoff chain on the beat grid, then build. Give me the MP4 and source.
</start>
