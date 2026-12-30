import React, {useEffect, useState} from 'react';
import {
  AbsoluteFill, Easing, Img, OffthreadVideo, Sequence, continueRender, delayRender, interpolate, staticFile, useVideoConfig,
} from 'remotion';
import {BODY, HEAD, INK, InsertBase, MONO, StepPill, Title, accentOf, alpha, clamp, easeOut, pop, ramp, useSeconds} from './kit';

// Window cards: screenshots / screen recordings of the tool being talked about, floating as a clean light card.
//   layout "top"  (default) -> TRANSPARENT, card in y 17-45% over the speaker's wall; render.py renders it with alpha.
//                             Headline (ASS) lives above it, captions just below it, the face below that.
//   layout "full"           -> opaque: dark blurred copy of the media behind a centred card (y 20-62%).
// `file` is a staticFile() path relative to motion/public (render.py stages user media into _media/).

export type WindowItem = {
  file?: string;                                          // screenshot / recording (omit for a `prompt` card)
  at: number;                                             // seconds from the insert start; cards swap in sequence
  chrome?: 'browser' | 'terminal' | 'phone' | 'none';     // default browser
  url?: string;                                           // browser URL pill / terminal title
  fit?: 'cover' | 'contain';                              // default cover, top-aligned
  matte?: string;                                         // viewport colour around contained media (match the page)
  pan?: boolean;                                          // slow scroll through tall media (default: images yes, video no)
  highlight?: {x: number; y: number; w: number; h: number; at: number};   // fractions of the media
  zoom?: {x: number; y: number; scale: number; at: number};              // push in towards a point (fractions)
  stat?: {value: string; label: string; at: number};                     // accent number pill on the card's lower edge
  side?: {file: string; chrome?: 'phone' | 'browser'; w?: number; h?: number};  // smaller second card to the right
  w?: number; h?: number;                                 // media pixel size (render.py passes it; otherwise measured)
  credit?: string;                                        // small attribution chip in the card's lower-right corner
  keys?: {k: string; label?: string; at: number}[];       // keycaps that light up in turn under the card
  prompt?: {text: string; at: number; cps?: number};      // no file: a terminal input line typing this text
};
/** Brand skin: ink border + soft shadow instead of the accent glow, ink stat pill with the number in `hi`,
 * `hi` marker highlights, credit/keycaps in the brand mono. */
export type WindowSkin = {ink: string; paper: string; hi: string; muted: string};
/** top: card top edge as a fraction of the height in the "top" layout (default 0.17; render.py sets ~0.215
 * while a two-line headline is on screen so the card sits below it). gutter: card inset from the left/right
 * edges in px (default 65; ~86 keeps the cards inside 8-92% of the width, clear of Instagram's side buttons). */
export type WindowProps = InsertBase & {layout?: 'top' | 'full'; items: WindowItem[]; top?: number; skin?: WindowSkin; gutter?: number};

const BLUE = '#2F7BFF';
const VIDEO = /\.(mp4|webm|mov|m4v)$/i;
const isVideo = (f: string) => VIDEO.test(f);
const src = (f: string) => (/^(https?:|data:|\/)/.test(f) ? f : staticFile(f));

// ---------------------------------------------------------------- media size (needed to place highlight / zoom)
const sizes = new Map<string, {w: number; h: number}>();
const useMediaSize = (file: string, given?: {w?: number; h?: number}) => {
  const known = given?.w && given?.h ? {w: given.w, h: given.h} : sizes.get(file) ?? null;
  const [size, setSize] = useState(known);
  const [handle] = useState(() => (known ? null : delayRender(`media size ${file}`)));
  useEffect(() => {
    if (size) {
      if (handle !== null) continueRender(handle);
      return;
    }
    const done = (w: number, h: number) => {
      sizes.set(file, {w, h});
      setSize({w, h});
      if (handle !== null) continueRender(handle);
    };
    if (isVideo(file)) {
      const v = document.createElement('video');
      v.preload = 'metadata';
      v.muted = true;
      v.onloadedmetadata = () => done(v.videoWidth || 1920, v.videoHeight || 1080);
      v.onerror = () => done(1920, 1080); // headless Chrome may lack the codec: pass w/h from render.py instead
      v.src = src(file);
    } else {
      const im = new Image();
      im.onload = () => done(im.naturalWidth || 1600, im.naturalHeight || 1000);
      im.onerror = () => done(1600, 1000);
      im.src = src(file);
    }
  }, [file]); // eslint-disable-line react-hooks/exhaustive-deps
  return size;
};

// ---------------------------------------------------------------- stat count-up ("81.3k", "13,000", "99%")
const countUp = (value: string, p: number) => {
  const m = value.match(/^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$/);
  if (!m) return value;
  const decimals = (m[2].split('.')[1] ?? '').length;
  const n = parseFloat(m[2].replace(/,/g, '')) * p;
  const body = m[2].includes(',') ? n.toLocaleString('en-US', {minimumFractionDigits: decimals, maximumFractionDigits: decimals})
    : n.toFixed(decimals);
  return `${m[1]}${body}${m[3]}`;
};

// ---------------------------------------------------------------- the media viewport (pan, zoom, highlight)
const Media: React.FC<{
  item: WindowItem; vw: number; vh: number; t0: number; t1: number; accent: string; dark: boolean; skin?: WindowSkin;
}> = ({item, vw, vh, t0, t1, accent, dark, skin}) => {
  const {t, fps} = useSeconds();
  const file = item.file ?? '';
  const size = useMediaSize(file, item);
  if (!size) return null;
  const cover = (item.fit ?? 'cover') === 'cover';
  const k = cover ? Math.max(vw / size.w, vh / size.h) : Math.min(vw / size.w, vh / size.h);
  const dw = size.w * k, dh = size.h * k;
  // Screenshots read from the top-left, so cover-cropped images anchor there; videos stay centred.
  const ox = cover && !isVideo(file) ? 0 : (vw - dw) / 2;
  const oy = cover ? 0 : (vh - dh) / 2;
  // Pan: scroll a tall screenshot slowly (max ~70 px/s); short media gets a gentle push instead.
  const panOn = item.pan ?? !isVideo(file);
  const span = Math.max(0.5, t1 - t0);
  const u = interpolate(t, [t0, t0 + span], [0, 1], {...clamp, easing: Easing.bezier(0.45, 0, 0.55, 1)});
  const travel = panOn && cover ? Math.min(Math.max(0, dh - vh), 70 * span) : 0;
  const breathe = panOn && travel < 20 ? 1 + 0.035 * u : 1;
  const panY = -travel * u;
  // Zoom towards a point and drift that point to the viewport centre.
  const z = item.zoom ? interpolate(t, [item.zoom.at, item.zoom.at + 0.6], [0, 1], {...clamp, easing: easeOut}) : 0;
  const zs = item.zoom ? 1 + (item.zoom.scale - 1) * z : 1;
  const px = item.zoom ? ox + item.zoom.x * dw : vw / 2;
  const py = item.zoom ? oy + panY + item.zoom.y * dh : vh / 2;
  const tx = (vw / 2 - px) * z, ty = (vh / 2 - py) * z;
  const hl = item.highlight;
  const hp = hl ? ramp(t, hl.at, 0.25) : 0;
  const media: React.CSSProperties = {position: 'absolute', left: 0, top: 0, width: dw, height: dh};
  return (
    <div style={{position: 'absolute', inset: 0, overflow: 'hidden', background: item.matte ?? (dark ? '#0F1117' : '#F3F5F8')}}>
      <div style={{
        position: 'absolute', left: ox, top: oy + panY, width: dw, height: dh,
        transformOrigin: `${px - ox}px ${py - oy - panY}px`,
        transform: `translate(${tx}px, ${ty}px) scale(${zs * breathe})`,
      }}>
        {isVideo(file)
          // a recording plays from its own start when its card appears
          ? <Sequence from={Math.round(t0 * fps)} layout="none"><OffthreadVideo src={src(file)} muted style={media} /></Sequence>
          : <Img src={src(file)} style={media} />}
        {hl && hp > 0 && (
          <div style={{
            position: 'absolute', left: hl.x * dw - 6, top: hl.y * dh - 4, width: hl.w * dw + 12, height: hl.h * dh + 8,
            transformOrigin: 'left center', transform: `scaleX(${hp})`,
            ...(skin && !dark
              // marker pen: the brand highlighter multiplied over the page, the text stays legible on top
              ? {borderRadius: 4, background: skin.hi, mixBlendMode: 'multiply' as const, opacity: 0.8}
              : {borderRadius: 8, background: alpha(skin?.hi ?? accent, dark ? 0.32 : 0.24), borderBottom: `4px solid ${skin?.hi ?? accent}`}),
          }} />
        )}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- chrome
const Dots: React.FC<{dim?: boolean}> = ({dim}) => (
  <div style={{display: 'flex', gap: 10}}>
    {['#FF5F57', '#FEBC2E', '#28C840'].map((c) => (
      <span key={c} style={{width: 15, height: 15, borderRadius: 8, background: c, opacity: dim ? 0.85 : 1}} />
    ))}
  </div>
);

const BAR = {browser: 58, terminal: 50, phone: 0, none: 0};

const Bar: React.FC<{chrome: WindowItem['chrome']; url?: string}> = ({chrome, url}) => {
  if (chrome === 'terminal') {
    return (
      <div style={{
        height: BAR.terminal, display: 'flex', alignItems: 'center', padding: '0 20px', background: '#1B1E26',
        borderBottom: '1px solid rgba(255,255,255,0.06)', position: 'relative',
      }}>
        <Dots dim />
        <span style={{
          position: 'absolute', left: 0, right: 0, textAlign: 'center', fontFamily: MONO, fontSize: 19, color: '#9AA1AF',
        }}>{url ?? 'terminal'}</span>
      </div>
    );
  }
  return (
    <div style={{
      height: BAR.browser, display: 'flex', alignItems: 'center', gap: 18, padding: '0 20px',
      background: 'linear-gradient(180deg, #F7F8FA, #EDEFF3)', borderBottom: '1px solid rgba(15,20,35,0.08)',
    }}>
      <Dots />
      <div style={{
        flex: 1, margin: '0 40px 0 20px', height: 36, borderRadius: 999, background: '#FFFFFF',
        border: '1px solid rgba(15,20,35,0.08)', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10,
        fontFamily: BODY, fontWeight: 500, fontSize: 20, color: '#4C5263', overflow: 'hidden', whiteSpace: 'nowrap',
      }}>
        <svg width={14} height={16} viewBox="0 0 14 16"><rect x={1} y={7} width={12} height={8.5} rx={2} fill="#8A91A3" />
          <path d="M3.5 7V5a3.5 3.5 0 0 1 7 0v2" fill="none" stroke="#8A91A3" strokeWidth={1.8} /></svg>
        {url ?? 'localhost'}
      </div>
    </div>
  );
};

const cardShell = (accent: string, radius = 22, skin?: WindowSkin): React.CSSProperties => ({
  position: 'absolute', borderRadius: radius, overflow: 'hidden',
  ...(skin
    ? {border: `2px solid ${skin.ink}`, boxShadow: `0 30px 80px ${alpha(skin.ink, 0.24)}, 0 8px 20px ${alpha(skin.ink, 0.12)}`}
    : {border: `2px solid ${alpha(accent, 0.7)}`,
      boxShadow: `0 0 0 1px ${alpha(accent, 0.12)}, 0 0 34px ${alpha(accent, 0.32)}, 0 34px 90px rgba(10,16,40,0.28), 0 8px 22px rgba(10,16,40,0.14)`}),
});

/** A terminal input line typing `prompt.text` (e.g. a slash command), caret blinking once it's done. No output. */
const PromptBody: React.FC<{prompt: NonNullable<WindowItem['prompt']>; skin?: WindowSkin}> = ({prompt, skin}) => {
  const {t} = useSeconds();
  const n = Math.max(0, Math.floor((t - prompt.at) * (prompt.cps ?? 30)));
  const typed = prompt.text.slice(0, n);
  const done = n >= prompt.text.length;
  const caret = !done || Math.floor((t - prompt.at) * 2.2) % 2 === 0;
  const fg = skin?.paper ?? '#E8EAF0', dim = skin?.muted ?? '#8A91A3';
  return (
    <div style={{position: 'absolute', inset: 0, background: skin?.ink ?? '#0F1117', display: 'flex', alignItems: 'center', padding: '0 34px'}}>
      <div style={{
        width: '100%', border: `2px solid ${alpha(dim, 0.55)}`, borderRadius: 14, padding: '26px 28px',
        fontFamily: MONO, fontWeight: 600, fontSize: 40, lineHeight: 1.35, color: fg, display: 'flex', gap: 18,
      }}>
        <span style={{color: dim}}>&gt;</span>
        <span style={{flex: 1, wordBreak: 'break-word'}}>
          {typed}
          <span style={{display: 'inline-block', width: '0.58em', height: '1.1em', marginLeft: 2, verticalAlign: '-0.2em',
            background: caret ? (skin?.hi ?? fg) : 'transparent'}} />
        </span>
      </div>
    </div>
  );
};

/** One window (or phone) card filling the given box. */
const Card: React.FC<{
  item: WindowItem; file?: string; chrome: NonNullable<WindowItem['chrome']>; box: {x: number; y: number; w: number; h: number};
  t0: number; t1: number; accent: string; skin?: WindowSkin;
}> = ({item, chrome, box, t0, t1, accent, skin}) => {
  if (chrome === 'phone') {
    // Device frame with the media's aspect ignored: tall portrait screen, centred in the box.
    const h = box.h, w = Math.min(box.w, h * 0.48);
    const bezel = 11;
    return (
      <div style={{...cardShell(accent, 46, skin), left: box.x + (box.w - w) / 2, top: box.y, width: w, height: h, background: '#0B0C10', padding: bezel}}>
        <div style={{position: 'relative', width: w - 2 * bezel - 4, height: h - 2 * bezel - 4, borderRadius: 34, overflow: 'hidden'}}>
          <Media item={item} vw={w - 2 * bezel - 4} vh={h - 2 * bezel - 4} t0={t0} t1={t1} accent={accent} dark skin={skin} />
          <div style={{position: 'absolute', top: 10, left: '50%', width: 74, height: 20, marginLeft: -37, borderRadius: 10, background: '#0B0C10'}} />
        </div>
      </div>
    );
  }
  const bar = BAR[chrome];
  return (
    <div style={{...cardShell(accent, 22, skin), left: box.x, top: box.y, width: box.w, height: box.h, background: chrome === 'terminal' ? '#0F1117' : '#FFFFFF'}}>
      {bar > 0 && <Bar chrome={chrome} url={item.url} />}
      <div style={{position: 'relative', width: box.w - 4, height: box.h - 4 - bar}}>
        {item.prompt
          ? <PromptBody prompt={item.prompt} skin={skin} />
          : <Media item={item} vw={box.w - 4} vh={box.h - 4 - bar} t0={t0} t1={t1} accent={accent} dark={chrome === 'terminal'} skin={skin} />}
        {item.credit && (
          <div style={{
            position: 'absolute', left: 14, bottom: 14, padding: '7px 13px', borderRadius: 8, whiteSpace: 'nowrap',
            background: alpha(skin?.paper ?? '#FFFFFF', 0.92), border: `1px solid ${alpha(skin?.ink ?? '#0A0A0F', 0.12)}`,
            fontFamily: MONO, fontWeight: 600, fontSize: 18, color: skin?.ink ?? '#3A4050', opacity: 0.85,
          }}>{item.credit}</div>
        )}
      </div>
    </div>
  );
};

const StatPill: React.FC<{stat: NonNullable<WindowItem['stat']>; accent: string; cx: number; y: number; skin?: WindowSkin}> = (
  {stat, accent, cx, y, skin},
) => {
  const {frame, fps, t} = useSeconds();
  if (t < stat.at) return null;
  const p = pop(frame, fps, stat.at);
  const c = interpolate(t, [stat.at + 0.05, stat.at + 0.75], [0, 1], {...clamp, easing: easeOut});
  return (
    <div style={{
      position: 'absolute', left: cx, top: y, transform: `translate(-50%, -50%) scale(${0.88 + 0.12 * p})`, opacity: Math.min(1, p * 1.6),
      display: 'flex', alignItems: 'baseline', gap: 16, padding: '18px 34px 20px', borderRadius: 30, whiteSpace: 'nowrap',
      background: skin?.ink ?? '#FFFFFF',
      boxShadow: skin ? `0 18px 50px ${alpha(skin.ink, 0.3)}` : `0 18px 50px rgba(10,16,40,0.26), 0 0 0 2px ${alpha(accent, 0.18)}`,
    }}>
      <span style={{fontFamily: HEAD, fontWeight: 800, fontSize: 78, letterSpacing: -2.5, lineHeight: 1, color: skin?.hi ?? accent,
        fontVariantNumeric: 'tabular-nums'}}>{countUp(stat.value, c)}</span>
      <span style={{fontFamily: skin ? MONO : BODY, fontWeight: 600, fontSize: skin ? 26 : 28, color: skin?.paper ?? '#3A4050'}}>{stat.label}</span>
    </div>
  );
};

/** Keycaps in a row under the card; each lights up (brand highlighter) from its `at` until the next one. */
const Keys: React.FC<{keys: NonNullable<WindowItem['keys']>; cx: number; y: number; skin?: WindowSkin}> = ({keys, cx, y, skin}) => {
  const {frame, fps, t} = useSeconds();
  const ink = skin?.ink ?? '#0A0A0F', paper = skin?.paper ?? '#F5F2EC', hi = skin?.hi ?? '#FFC145';
  const on = keys.reduce((k, x, i) => (x.at <= t ? i : k), -1);
  return (
    <div style={{position: 'absolute', left: cx, top: y, transform: 'translate(-50%, -50%)', display: 'flex', gap: 22}}>
      {keys.map((x, i) => {
        const p = t >= x.at ? pop(frame, fps, x.at) : 0;
        const lit = i === on;
        return (
          <div key={i} style={{display: 'flex', alignItems: 'center', gap: 12, padding: '10px 18px 10px 10px', borderRadius: 16,
            background: alpha(ink, 0.82), border: `2px solid ${alpha(paper, lit ? 0.5 : 0.16)}`,
            opacity: 0.45 + 0.55 * (lit ? 1 : t >= x.at ? 0.5 : 0), transform: `scale(${1 + 0.08 * Math.sin(Math.PI * Math.min(1, p))})`}}>
            <span style={{width: 58, height: 58, borderRadius: 11, display: 'grid', placeItems: 'center',
              background: lit ? hi : paper, color: ink, fontFamily: MONO, fontWeight: 800, fontSize: 32,
              boxShadow: `inset 0 -5px 0 ${alpha(ink, 0.22)}`}}>{x.k}</span>
            {x.label && <span style={{fontFamily: MONO, fontWeight: 600, fontSize: 28, color: paper}}>{x.label}</span>}
          </div>
        );
      })}
    </div>
  );
};

// ---------------------------------------------------------------- composition
export const InsertWindow: React.FC<WindowProps> = (props) => {
  const {t} = useSeconds();
  const {fps, durationInFrames} = useVideoConfig();
  const accent = accentOf(props.accent ?? BLUE);
  const full = props.layout === 'full';
  const items = [...(props.items ?? [])].sort((a, b) => a.at - b.at);
  const end = props.duration;
  const idx = items.reduce((k, it, i) => (it.at <= t ? i : k), -1);
  const hasHead = full && (props.step || props.title);
  // Card area (px): top layout leaves room for the ASS headline above and captions below.
  const top = Math.round((props.top ?? 0.17) * 1920);
  const gx = props.gutter ?? 65;
  const area = full
    ? {x: gx, y: hasHead ? 520 : 384, w: 1080 - 2 * gx, h: hasHead ? 670 : 806}
    : {x: gx, y: top, w: 1080 - 2 * gx, h: 864 - top};
  const out = full ? 1 : interpolate(t * fps, [durationInFrames - 7, durationInFrames - 1], [1, 0], clamp);

  const layer = (i: number) => {
    const it = items[i];
    const next = items[i + 1]?.at ?? end;
    const enterD = i === 0 ? 0.22 : 0.18;
    const p = ramp(t, it.at, enterD);
    const leave = items[i + 1] ? 1 - ramp(t, items[i + 1].at, 0.18) : 1;
    const scale = i === 0 ? 0.94 + 0.06 * p : 0.97 + 0.03 * p;
    const rise = i === 0 ? (1 - p) * 14 : 0;
    const chrome = it.chrome ?? 'browser';
    const side = it.side;
    const gap = 26;
    const sideW = side ? Math.round(area.h * 0.47) : 0;
    const main = side ? {...area, w: area.w - sideW - gap} : area;
    return (
      <AbsoluteFill key={i} style={{opacity: Math.min(p, leave), transform: `translateY(${rise}px) scale(${scale})`,
        transformOrigin: `${area.x + area.w / 2}px ${area.y + area.h / 2}px`}}>
        <Card item={it} chrome={chrome} box={main} t0={it.at} t1={next} accent={accent} skin={props.skin} />
        {side && (
          <Card item={{file: side.file, at: it.at, w: side.w, h: side.h, pan: false}} chrome={side.chrome ?? 'phone'}
            box={{x: area.x + area.w - sideW, y: area.y, w: sideW, h: area.h}} t0={it.at} t1={next} accent={accent} skin={props.skin} />
        )}
        {it.stat && <StatPill stat={it.stat} accent={accent} cx={area.x + area.w / 2} y={area.y + area.h} skin={props.skin} />}
        {it.keys && <Keys keys={it.keys} cx={area.x + area.w / 2} y={area.y + area.h + 62} skin={props.skin} />}
      </AbsoluteFill>
    );
  };

  const cur = idx >= 0 ? items[idx] : null;
  return (
    <AbsoluteFill style={{opacity: out}}>
      {full && <Backdrop file={cur?.file ?? items[0]?.file} />}
      {hasHead && (
        <div style={{position: 'absolute', left: 84, right: 84, top: 292, display: 'flex', flexDirection: 'column', gap: 26}}>
          {props.step && <StepPill step={props.step} accent={accent} />}
          {props.title && <Title title={props.title} emph={props.emph} accent={accent} shadow size={74} />}
        </div>
      )}
      {items.map((_, i) => (i === idx || i === idx - 1) && t >= items[i].at - 0.001 ? layer(i) : null)}
    </AbsoluteFill>
  );
};

/** Full layout backdrop: the current media, huge, blurred and darkened, drifting slowly, plus a vignette. */
const Backdrop: React.FC<{file?: string}> = ({file}) => {
  const {t} = useSeconds();
  const style: React.CSSProperties = {
    position: 'absolute', inset: -120, width: 'calc(100% + 240px)', height: 'calc(100% + 240px)', objectFit: 'cover',
    filter: 'blur(64px) brightness(0.36) saturate(1.25)', transform: `scale(${1.25 + 0.02 * Math.sin(t * 0.5)}) translateY(${Math.sin(t * 0.35) * 18}px)`,
  };
  return (
    <AbsoluteFill style={{background: '#07080D', overflow: 'hidden'}}>
      {file && (isVideo(file) ? <OffthreadVideo src={src(file)} muted style={style} /> : <Img src={src(file)} style={style} />)}
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 42%, rgba(0,0,0,0) 35%, rgba(0,0,0,0.62) 100%)'}} />
      <AbsoluteFill style={{background: `linear-gradient(180deg, ${alpha(INK.dark, 0.35)} 0%, transparent 30%, transparent 70%, ${alpha(INK.dark, 0.5)} 100%)`}} />
    </AbsoluteFill>
  );
};

export const windowDefaults: WindowProps = {
  duration: 6,
  layout: 'top',
  items: [
    {
      file: '_media/demo_terminal.svg', at: 0, chrome: 'terminal', url: 'pilot ~/projects/app',
      side: {file: '_media/demo_repo.svg', chrome: 'phone'},
      highlight: {x: 0.03, y: 0.52, w: 0.62, h: 0.06, at: 1.0},
    },
    {
      file: '_media/demo_repo.svg', at: 2.8, chrome: 'browser', url: 'code.example/orbit-labs/pocketpilot',
      highlight: {x: 0.62, y: 0.078, w: 0.17, h: 0.04, at: 3.4},
      stat: {value: '81.3k', label: 'stars in 3 weeks', at: 3.6},
    },
  ],
};
