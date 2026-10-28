---
id: explainer-process
fits: explainer, data, map, freeform
style: directed
why: audience in one line; the process is the structure; one growing diagram; research and accuracy
---
<direction>
A 30-second 16:9 explainer of ⟦how a UPI payment moves money⟧ for people who have paid with UPI but never wondered
how, in the style of a Vox explainer. Research it first and keep every fact right; never invent numbers, banks
or timings, and mark anything uncertain for me to check. Concept: one rupee coin travels the whole route and
the diagram grows behind it: nothing leaves the screen, every new idea is added to the same diagram. Flat 2D on
warm paper, black ink lines, one accent ⟦#E4572E⟧ for the coin only. One grotesk with real character, set big.
Labels appear only when their part first appears, in reading order.
Banned: stock icons, glows, particle bursts, crossfades (the coin carries every scene), text in the corners,
numbers I didn't give you or you didn't verify, anything that looks like a template.
</direction>

<structure>
96 BPM, 12 bars. One step per 2 bars, in this order: phone → the payer's app → the payer's bank → the
switch in the middle → the payee's bank → the payee's phone pings. Each step adds its node and the coin's path
draws on behind it. Bar 11: half a bar of stillness, then the camera pulls out to the whole diagram in one move.
Bar 12: the one-sentence takeaway, held 2 s.
</structure>

<build>
1. One HTML file; every frame a pure function of t; Playwright capture at 30 fps.
2. The camera is one 2D transform over a single large canvas; log-space zoom so the pull-out feels even.
3. Paths draw with stroke-dashoffset; nodes spring in with a 0-5% overshoot; the coin rides each path by arc length.
4. A calm voiceover line per step if you can make one locally, otherwise on-screen text only, never both saying the same thing.
5. Render one still per bar, check every fact and label, then render.
</build>

<gotchas>
Long diagrams get unreadable when zoomed out: keep labels in screen space at a fixed size. Check that every
claim on screen is in your research notes before rendering.
</gotchas>

<start>
Show me your research notes and the 12-bar plan first, then build. Give me the MP4, the source and the notes.
</start>
