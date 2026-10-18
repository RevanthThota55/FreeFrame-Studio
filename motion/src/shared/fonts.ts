import {continueRender, delayRender, staticFile} from 'remotion';

// Local font files only (copied from ../fonts) so renders work fully offline.
const FONTS: [string, string, string][] = [
  ['Mont', 'Montserrat-Black.ttf', '900'],
  ['Mont', 'Montserrat-ExtraBold.ttf', '800'],
  ['Mont', 'Montserrat-Bold.ttf', '700'],
  ['Mont', 'Montserrat-SemiBold.ttf', '600'],
  ['Telugu', 'NotoSansTelugu-Black.ttf', '900'],
  ['Telugu', 'NotoSansTelugu-Bold.ttf', '700'],
  ['Deva', 'NotoSansDevanagari-Black.ttf', '900'],
  ['Deva', 'NotoSansDevanagari-Bold.ttf', '700'],
];

const handle = delayRender('Loading fonts');
Promise.all(
  FONTS.map(([family, file, weight]) =>
    new FontFace(family, `url(${staticFile(`fonts/${file}`)})`, {weight})
      .load()
      .then((f) => document.fonts.add(f)),
  ),
)
  .then(() => continueRender(handle))
  .catch((e) => {
    console.error(e);
    continueRender(handle);
  });

// Latin glyphs from Montserrat, Indic glyphs fall back per character.
export const FONT = "'Mont', 'Telugu', 'Deva', sans-serif";
