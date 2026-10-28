---
id: launch-study-first
fits: product, ad, ui, freeform
style: directed
why: research before design; real screens; 3-5 named moments; one connecting device; ending named
---
<inputs>
Ask me for: the product URL, its one-line promise, 3 to 5 real moments a user goes through (screens or actions,
in order), my logo, and a royalty-free song around 124 BPM with a drop near 9 seconds.
</inputs>

<direction>
A 20-second 16:9 launch film for ⟦PRODUCT⟧ that feels like an Apple keynote reveal cut to music. Study ⟦URL⟧
first: its real UI, copy, colours and fonts; rebuild the interface as crisp vectors from what you find; never
invent a feature, number or quote. Concept: the cursor is the camera. Wherever the cursor goes, the frame
follows, so the film is one continuous move through the product, never a slideshow. The viewer sees the 3-5
moments I give you, each as the real screen doing its real job, big enough to read on a phone. Use the site's
own font and colours; dark stage, the product glowing only where the real UI is lit.
Banned: stock device mockups, floating 3D phones, glows on text, particle bursts, crossfades (the cursor carries
every cut), corner labels, made-up metrics, anything that looks like a template.
</direction>

<structure>
124 BPM, 10 bars, something changes on every beat.
b0-4: frame 0 is already the product's hero screen, full-bleed; the cursor drifts in and clicks the first real
action. b4-24: the moments, one per two bars; the camera rides the cursor into each, a whip on bar lines only.
b24-26: the cursor stops; silence for half a bar. b26-32: the drop: the result screen fills the frame and the
promise line types out of the UI itself. b32-40: pull back to the logo and URL, held 2 s.
</structure>

<build>
1. One HTML file, every frame a pure function of t, Playwright capture at 60 fps with 3 sub-frames blended.
2. The camera is one transform derived from the cursor path with a 0.1 s lead, so moves feel operated, not tweened.
3. Rebuild each screen as vectors from the site's real CSS values (sizes, radii, colours) so it stays sharp at 2x.
4. Score in code on the 124 BPM grid: a kick on every beat, UI clicks on cursor presses, one riser into the drop.
5. Render one still per bar, check the copy against the site, fix, then render the final.
</build>

<gotchas>
Screenshots blur when the camera scales them: rebuild as vectors. Whips longer than 0.3 s read as lag. If the
site blocks scraping, ask me for screenshots instead of guessing.
</gotchas>

<start>
Ask me for the inputs, study the site, show me the moment list on the beat grid, then build. Give me the MP4 and source.
</start>
