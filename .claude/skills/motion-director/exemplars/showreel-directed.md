---
id: showreel-directed
fits: showreel, kinetic, freeform
style: directed
why: keeps the "show off" ambition but decides concept, timing, bans and ending; needs nothing from the person
---
<direction>
Make a 15-second 16:9 motion design showreel that proves you belong at a studio like Buck or Tendril; this is
the reel that gets you hired, so go all out. Pick one concept and name it before you build, something like "one
line becomes everything": a single stroke draws a word, the word folds into a 3D object, the object unfolds into
a chart, the chart pours into the end title. Every shot is made out of the last one; nothing cuts and nothing
fades. Type: one display face from Google Fonts with real character (not Inter), plus a mono for at most one
label. Palette: off-black, warm white and one accent you choose and use on no more than one thing per shot.
Range in equal shares of time: kinetic type, a shape morph, one 2D-to-3D moment, a data moment, the end title.
Banned: glows, particle bursts, lens flares, camera shake, crossfades (the line carries every transition), HUD
corners and timecodes, bouncy easing on everything, purple-blue gradients, anything that looks like a template.
</direction>

<structure>
128 BPM, 8 bars, something happens on every beat. Bar 1 is already moving on frame 0. One technique per bar,
each grown out of the last. Bar 7: the signature transformation, the frame someone would screenshot, after a
half-beat of stillness. Bar 8: the end title, held 1.5 s, the loop point matching frame 0.
</structure>

<build>
1. One HTML file at 1920x1080; every value is a function of t inside seek(t); seeded randomness only.
2. The persistent line is one SVG path whose points are interpolated between states, so every morph is continuous.
3. Motion blur only on moves faster than 80 px per frame: 3 sub-frames per frame blended with ffmpeg tmix.
4. Score it with the Web Audio API on the 128 BPM grid: kick, a riser into bar 7, a hit on the title.
5. Render one still per beat, fix anything cluttered or off the beat, then render the final at 60 fps.
</build>

<gotchas>
Path morphs need the same point count on both sides; resample before interpolating. Await document.fonts.ready
before the first seek or bar 1 renders in a fallback face.
</gotchas>

<start>
Name the concept in one line and show an 8-bar storyboard, then build without asking anything. Give me the MP4 and HTML.
</start>
