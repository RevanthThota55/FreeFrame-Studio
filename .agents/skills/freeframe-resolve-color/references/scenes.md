# Grading under changing light

These are starting points for short tests. A new camera, scene or delivery needs its own comparison.

## Decide what should survive the grade

Describe the desired feeling and a visible thing that carries it. On a monsoon ride this could be the bright road leading out of a dark canopy. Decide what may change boldly and what the viewer will recognize from real life. Use a full-screen reference and a matching frame for each lighting setup. Compare the neutral transform against the creative result at the same time. A resized JPEG helps with composition and broad color. Return to the master for fine texture, clipping and noise.

| Scene | First move to try | What can break |
| --- | --- | --- |
| Hard midday sun or bright coast | Soften the transition into bright skin and sea glints. Lift only the eyes if needed. Separate sky blue from water by hue or position. | Gray highlights, dull white foam, glowing faces, cyan edges on hair |
| Backlight or a move through trees | Distinguish flare, true shade and camera exposure changes. Follow each face separately. Ease local contrast back as the veil clears. | Dark outlines, bright hair edges, a face that stays equally bright through sun and shade |
| Rain, wet streets or forest | Give near leaves and distant canopy different brightness and hue. Let reflected light travel across textured pavement. | Every leaf turns the same teal, reflections clip or disappear, skin picks up green |
| Cloud, fog or mist | Keep a lower-contrast distance. Add shape near the subject only. Decide whether the scene should feel cool, quiet or stormy. | Lifting all blacks makes foreground muddy. Removing all haze erases distance. |
| Sunrise, sunset or firelight | Let warm light hit surfaces facing the source. Keep cooler ambient light where it falls. Check bright reds and yellows individually. | One orange wash across hair, clothes and sky, clipped red channels or gray flames |
| Snow, sand or white architecture | Separate pale surfaces by light direction, hue and texture. Look for detail below the brightest glints. | White surfaces look gray, snow shadows lose blue, warm sand becomes chalk |
| Window light with warm interior lamps | Choose the main light on the person, then balance competing spill locally. Keep the source visible in the room's color. | One global white balance makes the other light implausible, moving cheeks change hue abruptly |
| Blue hour, neon or low light | Keep darkness where it belongs. Identify colored light and colored noise separately. Test subtle chroma cleanup before adding contrast. | Dead signs, crawling shadows, plastic skin and moving trails on hair or hands |
| Stage or wedding with bright fabric | Preserve intentional lighting changes and key garment colors. Check reflected light on nearby skin before removing it. | Red and magenta merge, gold looks flat, a dress changes shade mid-turn |

## Faces and materials

- Compare each person to themselves under similar light. Look at a cheek, the transition into shadow, and the highlights on the forehead. Exclude beards, lips, makeup, specular spots and a bright background when measuring a small skin sample. Keep differences between complexions. A [vectorscope skin indicator](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-20-Colorist-Guide.pdf#page=159) helps diagnose hue. It cannot decide how bright or warm a person should look. [Blackmagic discusses lighting and individual differences](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-20-Colorist-Guide.pdf#page=161).
- If a shirt, earth or timber changes with the face, constrain the correction spatially. A soft tracked window can limit a color selection. Inspect the matte against black and white through occlusions, motion blur, entries and exits. Watch the result at speed. A small window that slips is worse than a broad stable adjustment. See [Resolve color tools](https://www.blackmagicdesign.com/products/davinciresolve/color).
- Check cream and white cloth in comparable light. A white shirt is only a possible clue to a cast. Protect fabric folds, red patterns, embroidery, jewelry and natural skin reflections. Keep detail in black hair and dark clothes against a dark background. Check the red, green and blue channels separately for flat peaks on bright prints and signs.
- At full resolution, distinguish missed focus and motion blur from sensor noise, compression and film grain. Compare a clean version to any denoise, grain, halation or sharpening pass. Inspect moving eyelashes, hair, fine cloth, leaves and water. Reduce temporal filtering on trails or disappearing weave. If useful detail is absent, prefer another take for the edit.
- Treat an unchanging or clipped channel as a warning. Check the original and pre-look signal before deciding detail is lost. A display transform or print emulation can hide recoverable information.

## Make feedback reusable

Save a small set of approved and rejected examples. For each record the original file and time, light and weather, camera profile and white balance if known, look, what to keep, what to change, viewing device and who chose it. Keep artist recommendations separate from the user's choices. Store comparisons privately. No identity model is necessary.

For a new look, compare short passages that include movement in light. Cover a familiar face in shade, a second person under different light, a pale or saturated garment, moving leaves or water, and one low-light scene when available. Use one different shot as a fresh test. If it fails, record the lighting condition that limits the choice. Never extrapolate one approved forest grade to every shoot.

A few seconds of a gray or color reference under the subject's actual light can help establish camera balance. A [video reference chart](https://calibrite.com/us/product/colorchecker-video/?noredirect=en-US) also includes neutral and color patches. If none exists, compare repeated material across shots and retain uncertainty about its true color. For phone delivery, compare a short encoded sample with the local master on the intended display. Record any viewer settings and visible shifts. Do not claim display verification from file metadata.
