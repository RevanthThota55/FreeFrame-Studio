"""Animated captions + motion graphics as one ASS subtitle file (rendered by libass in ffmpeg).

libass shapes Devanagari and Telugu correctly (HarfBuzz), supports per-word colour/scale
animation (\\t), movement (\\move), fades, rotation and vector drawings (\\p1), which is
enough for word-highlight captions, hook titles, lower thirds, callouts, chapter pills and progress bars.
"""
from functools import lru_cache

from common import FONTS, LANG_FONTS

# Colours are ASS &HBBGGRR&
WHITE, BLACK = "&HFFFFFF&", "&H000000&"
COLORS = {
    "yellow": "&H00E6FF&", "green": "&H66FF22&", "cyan": "&HFFE600&",
    "red": "&H3C3CFF&", "orange": "&H0090FF&", "pink": "&HB45AFF&", "white": WHITE, "blue": "&HFF7B2F&",
}


def ass_color(c, default="yellow"):
    """Colour name, "#RRGGBB" or an ASS literal -> ASS &HBBGGRR&."""
    c = c or default
    if c in COLORS:
        return COLORS[c]
    if isinstance(c, str) and c.startswith("#") and len(c) == 7:
        return f"&H{c[5:7]}{c[3:5]}{c[1:3]}&".upper()
    return c

STYLES = {
    # Reels/Shorts: big, few words, active word coloured + popped.
    "bold_pop": {"size": 0.058, "max_words": 3, "max_chars": 18, "y": 0.70, "outline": 7, "shadow": 3,
                 "upper": True, "pop": True, "highlight": "yellow"},
    # Same idea, green highlight.
    "hormozi": {"size": 0.062, "max_words": 2, "max_chars": 14, "y": 0.66, "outline": 8, "shadow": 4,
                "upper": True, "pop": True, "highlight": "green"},
    # YouTube/podcast: smaller lower captions, sentence case, gentle highlight.
    "clean": {"size": 0.062, "max_words": 7, "max_chars": 42, "y": 0.88, "outline": 4, "shadow": 2,
              "upper": False, "pop": False, "highlight": "yellow"},
    # Plain phrase subtitles, no word highlight.
    "minimal": {"size": 0.055, "max_words": 8, "max_chars": 46, "y": 0.90, "outline": 3, "shadow": 1,
                "upper": False, "pop": False, "highlight": None},
    # Reels: one word at a time, sentence case; emphasised words switch to an italic serif in the accent colour.
    "word": {"size": 0.05, "max_words": 1, "max_chars": 24, "y": 0.72, "outline": 3, "shadow": 0,
             "upper": False, "pop": True, "highlight": None, "font": "Montserrat ExtraBold"},
    # Reels: 2-4 word phrases laid out centred, each word fading in from a blur in place as it is spoken;
    # "ink" dark (on a light wall) or light; emphasised words in the italic serif accent.
    "reveal": {"size": 0.04, "max_words": 4, "max_chars": 22, "y": 0.52, "outline": 0, "shadow": 0,
               "upper": False, "pop": False, "highlight": None, "font": "Montserrat ExtraBold"},
}

EMPH_FONT = "Instrument Serif"  # italic display serif for emphasised Latin-script words
CHIP_FONT = "Montserrat ExtraBold"
FONT_FILES = {"Montserrat Black": "Montserrat-Black.ttf", "Montserrat ExtraBold": "Montserrat-ExtraBold.ttf",
              "Montserrat Bold": "Montserrat-Bold.ttf", "Instrument Serif": "InstrumentSerif-Italic.ttf",
              # static instances of OFL brand fonts (no italic exists for these: brand captions emphasise by
              # weight, "emph_italic": false, plus an underline bar)
              "Bricolage Display ExtraBold": "BricolageDisplay-ExtraBold.ttf",
              "Bricolage Display SemiBold": "BricolageDisplay-SemiBold.ttf",
              "JetBrains Mono SemiBold": "JetBrainsMono-SemiBold.ttf"}
BRAND_KEYS = ("font", "emph_font", "emph_italic", "emph_scale", "emph_bar", "ink_color")  # plan "captions" -> reveal
PUNCT = ".,!?;:\"'“”‘’()[]…-–—।"
INK = "&H1A1410&"


def _win_height(path):
    """(usWinAscent + usWinDescent) / unitsPerEm from the font's OS/2 and head tables, or None."""
    import struct
    data = path.read_bytes()
    tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack(">I", data[20 + 16 * i:24 + 16 * i])[0]
              for i in range(struct.unpack(">H", data[4:6])[0])}
    if b"OS/2" not in tables or b"head" not in tables:
        return None
    o, h = tables[b"OS/2"], tables[b"head"]
    win = sum(struct.unpack(">HH", data[o + 74:o + 78]))
    return win / struct.unpack(">H", data[h + 18:h + 20])[0]


@lru_cache(None)
def _pil_font(name):
    """(PIL font at 100 px/em, line height in em as libass sizes it). libass makes the OS/2 win ascent+descent
    equal the ASS font size; PIL's metrics are hhea, which differ a lot for some fonts (Bricolage 1.2 vs 1.56)."""
    from PIL import ImageFont
    path = FONTS / FONT_FILES[name]
    f = ImageFont.truetype(str(path), 100)
    asc, desc = f.getmetrics()
    return f, _win_height(path) or (asc + desc) / 100


def baseline_offset(font, fs):
    """Baseline y below the vertical centre of a line set at ASS size fs (\\an5 centres the hhea ascent + descent)."""
    f, k = _pil_font(font)
    asc, desc = f.getmetrics()
    return fs * (asc - desc) / (2 * 100 * k)


def text_width(text, font, fs):
    """Rendered width (px) of text at ASS size fs. libass sizes a font by ascent+descent, not the em."""
    f, k = _pil_font(font)
    return f.getlength(text) * fs / (100 * k)


def rrect(w, h, r):
    """ASS vector drawing of a w x h rounded rectangle (corner radius r), origin top-left."""
    c = r * 0.5523  # cubic-bezier handle length for a quarter circle
    path = ["m", r, 0, "l", w - r, 0, "b", w - r + c, 0, w, r - c, w, r, "l", w, h - r,
            "b", w, h - r + c, w - r + c, h, w - r, h, "l", r, h, "b", r - c, h, 0, h - r + c, 0, h - r,
            "l", 0, r, "b", 0, r - c, r - c, 0, r, 0]
    return " ".join(v if isinstance(v, str) else str(round(v)) for v in path)


def norm(w):
    return w.lower().strip(PUNCT)


def emphasis_set(words, phrases=(), times=(), auto=True):
    """Word indices to emphasise: phrase matches (case/punctuation-insensitive), words spoken at the given
    output times, and (auto) anything with a digit in it."""
    keys = [norm(w["w"]) for w in words]
    hit = set()
    for ph in phrases:
        toks = [norm(x) for x in str(ph).split() if norm(x)]
        for i in range(len(keys) - len(toks) + 1):
            if toks and keys[i:i + len(toks)] == toks:
                hit.update(range(i, i + len(toks)))
    for t in times:
        i = next((i for i, w in enumerate(words) if w["s"] - 0.05 <= t <= w["e"] + 0.05), None)
        if i is not None:
            hit.add(i)
    if auto:
        hit.update(i for i, k in enumerate(keys) if any(ch.isdigit() for ch in k))
    return hit


def esc(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def ts(t):
    t = max(t, 0)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def group_words(words, max_words, max_chars, max_gap=0.45):
    groups, cur = [], []
    for w in words:
        if cur:
            text_len = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            gap = w["s"] - cur[-1]["e"]
            if len(cur) >= max_words or text_len > max_chars or gap > max_gap or cur[-1]["w"][-1:] in ".?!,।":
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def word_events(words, W, H, size, emph, accent="yellow"):
    """One word on screen at a time; each lands with a small rise + scale. Emphasised words switch to the
    italic serif in the accent colour (Latin script) or just the accent colour + size (Indic scripts)."""
    x, y = W // 2, int(H * STYLES["word"]["y"])
    col = ass_color(accent)
    events = []
    for i, w in enumerate(words):
        nxt = words[i + 1]["s"] if i + 1 < len(words) else w["e"] + 1.0
        e = nxt if nxt - w["e"] < 0.6 else w["e"] + 0.3  # vanish during real pauses
        text = esc(w["w"].strip().strip(",.।"))
        if e - w["s"] < 0.02 or not text:
            continue
        lead = f"{{\\move({x},{y + 14},{x},{y},0,90)\\fad(40,0)\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)"
        if i in emph:
            lead += (f"\\fn{EMPH_FONT}\\i1\\b0\\fs{int(size * 1.4)}\\c{col}" if text.isascii()
                     else f"\\fs{int(size * 1.15)}\\c{col}")
        events.append((w["s"], e, "Caption", lead + "}" + text))
    return events


DARK_INK = "&H1C1A18&"


def reveal_line(tokens, i, fade=True):
    """One line of a progressive reveal: tokens before i solid, token i fading in from a blur, the rest invisible
    (still laid out, so the line never shifts). tokens = [(text, tags, resting_blur)]."""
    out = []
    for j, (text, tags, blur) in enumerate(tokens):
        if j < i:
            a = f"\\alpha&H00&\\blur{blur}"
        elif j == i:
            a = (f"\\alpha&HB0&\\blur{blur + 5}\\t(0,140,\\alpha&H00&\\blur{blur})" if fade
                 else f"\\alpha&H00&\\blur{blur}")
        else:
            a = "\\alpha&HFF&"
        out.append(f"{{{tags}{a}}}{text}")
    return " ".join(out)


def ink(mode, colour=None):
    """(tags, resting blur) for dark ink on a light wall, or light ink with a soft dark halo."""
    if mode == "light":
        return f"\\c{colour or '&HFFFFFF&'}\\bord2\\3c&H000000&\\3a&HA0&\\shad0", 3
    return f"\\c{colour or DARK_INK}\\bord0\\shad0", 0


def reveal_events(words, W, H, size, emph, accent="blue", ink_mode="dark", y=None, light_spans=(), light_y=None,
                  font=None, emph_font=None, emph_italic=True, emph_scale=1.22, emph_bar=None, ink_color=None):
    """Phrase captions (2-4 words) centred as a whole; each word fades in from a blur, in place, as it's spoken.
    Inside light_spans (e.g. full-screen dark inserts) the ink turns light and the line moves to light_y.
    Emphasised words switch to emph_font (italic serif by default) in the accent colour. With emph_bar they keep
    the ink colour and a thin bar in that colour wipes in under them instead (in light ink the word itself takes
    the bar colour, no bar)."""
    st = STYLES["reveal"]
    col = ass_color(accent, "blue")
    bar = ass_color(emph_bar) if emph_bar else None
    dark = ass_color(ink_color) if ink_color else None
    font = font or st["font"]
    emph_font = emph_font or EMPH_FONT
    events = []
    # A phrase never straddles a layout change (e.g. into a full-screen insert): split it where the span starts/ends.
    cuts = sorted({b for span in light_spans for b in span})
    groups = []
    for g in group_words(words, st["max_words"], st["max_chars"]):
        cur = [g[0]]
        for w in g[1:]:
            if any(cur[-1]["s"] < c <= w["s"] for c in cuts):
                groups.append(cur)
                cur = []
            cur.append(w)
        groups.append(cur)
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 1.0
        g_end = min(g[-1]["e"] + 0.3, nxt)
        light = any(a <= g[0]["s"] < b for a, b in light_spans)
        mode = "light" if light else ink_mode
        py = int(H * ((light_y if light and light_y else y) or st["y"]))
        idx0 = words.index(g[0])
        tokens, faces = [], []
        for k, w in enumerate(g):
            text = esc(w["w"].strip().strip(",.।"))
            emphasised = idx0 + k in emph
            styled = emphasised and text.isascii()
            colour = (bar if light else None) if bar else col
            tags, blur = ink(mode, colour if emphasised and colour else (dark if mode != "light" else None))
            fs = int(size * emph_scale) if styled else size
            face = (f"\\fn{emph_font}\\i{int(emph_italic)}\\b0\\fs{fs}" if styled
                    else f"\\fn{font}\\i0\\b{int(font not in FONT_FILES or font == st['font'])}\\fs{size}")
            tokens.append((text, face + tags, blur))
            faces.append((emph_font if styled else font, fs, styled))
        if bar and not light and any(e for _, _, e in faces) and all(f in FONT_FILES for f, _, _ in faces):
            # word boxes along the centred line (each space is set in the font of the word before it)
            widths = [text_width(t, f, fs) for (t, _, _), (f, fs, _) in zip(tokens, faces)]
            spaces = [text_width(" ", f, fs) for f, fs, _ in faces[:-1]]
            x = W / 2 - (sum(widths) + sum(spaces)) / 2
            base = py + max(baseline_offset(f, fs) for f, fs, _ in faces)
            for k, ((f, fs, e), wd) in enumerate(zip(faces, widths)):
                if e:
                    bh = max(6, int(fs * 0.2))
                    bx, by, bw = int(x - fs * 0.04), int(base - bh * 0.8), int(wd + fs * 0.08)
                    events.append((g[0]["s"] if k == 0 else g[k]["s"], g_end, "Shape",
                                   f"{{\\pos({bx},{by})\\c{bar}\\clip({bx},0,{bx},{H})"
                                   f"\\t(0,180,0.5,\\clip({bx},0,{bx + bw},{H}))\\p1}}{rrect(bw, bh, bh // 2)}{{\\p0}}"))
                x += wd + (spaces[k] if k < len(spaces) else 0)
        for i, w in enumerate(g):
            s = g[0]["s"] if i == 0 else w["s"]
            e = g[i + 1]["s"] if i + 1 < len(g) else g_end
            if e - s >= 0.02:
                events.append((s, e, "Caption", f"{{\\an5\\pos({W // 2},{py})}}" + reveal_line(tokens, i)))
    return events


def headline_events(o, t, e, W, H, ink_mode="dark"):
    """Two-line hook title: line 1 in the heavy sans, line 2 in the italic serif on an accent box that wipes
    open; both reveal word by word in about a second. {"type": "headline", "text": .., "box": .., "y": 0.11}
    Brand overrides: "font" (line 1), "box_font", "box_italic" (default true), "box_ink" (box text colour,
    default white), "box_scale" (line 2 size / line 1, default 1.32), "ink_color" (line 1 dark ink)."""
    col = ass_color(o.get("color"), "blue")
    f1, f2 = o.get("font", CHIP_FONT), o.get("box_font", EMPH_FONT)
    fs1 = int(H * o.get("size", 0.04))
    fs2 = int(fs1 * o.get("box_scale", 1.32))
    cx, y1 = W // 2, int(H * o.get("y", 0.11))
    y2 = y1 + int(fs1 * 1.45)
    mode = o.get("ink", ink_mode)
    tags1, blur1 = ink(mode, ass_color(o["ink_color"]) if o.get("ink_color") and mode != "light" else None)
    l1 = [(esc(x), f"\\fn{f1}\\i0\\b{int(f1 == CHIP_FONT)}\\fs{fs1}{tags1}", blur1) for x in o.get("text", "").split()]
    l2 = [(esc(x), f"\\fn{f2}\\i{int(o.get('box_italic', True))}\\b0\\fs{fs2}\\c{ass_color(o.get('box_ink'), 'white')}"
                   f"\\bord0\\shad0", 0) for x in o.get("box", "").split()]
    step = o.get("step", 0.07)
    fade = "\\fad(0,200)"
    ev = []
    for i in range(len(l1)):
        s0 = t + i * step
        ev.append((s0, e if i == len(l1) - 1 else s0 + step, "Caption",
                   f"{{\\an5\\pos({cx},{y1}){fade if i == len(l1) - 1 else ''}}}" + reveal_line(l1, i)))
    if l2:
        tb = t + len(l1) * step
        bw = int(text_width(" ".join(x for x, _, _ in l2), f2, fs2) + fs2 * 0.7)
        bh = int(fs2 * 1.08)
        bx, by = cx - bw // 2, y2 - bh // 2
        ev.append((tb, e, "Shape", f"{{\\pos({bx},{by})\\c{col}{fade}\\clip({bx},0,{bx},{H})"
                                    f"\\t(0,200,0.5,\\clip({bx},0,{bx + bw},{H}))\\p1}}{rrect(bw, bh, 4)}{{\\p0}}"))
        for i in range(len(l2)):
            s0 = tb + 0.12 + i * step
            ev.append((s0, e if i == len(l2) - 1 else s0 + step, "Caption",
                       f"{{\\an5\\pos({cx},{y2}){fade if i == len(l2) - 1 else ''}}}" + reveal_line(l2, i)))
    return ev


def caption_events(words, W, H, lang, style_name="bold_pop"):
    st = STYLES[style_name]
    hl = COLORS.get(st["highlight"]) if st["highlight"] else None
    upper = st["upper"] and lang == "en"
    x, y = W // 2, int(H * st["y"])
    events = []
    groups = group_words(words, st["max_words"], st["max_chars"])
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 1.0
        g_end = min(g[-1]["e"] + 0.35, nxt)
        texts = [esc(w["w"].upper() if upper else w["w"]) for w in g]
        if not hl:
            events.append((g[0]["s"], g_end, "Caption", f"{{\\pos({x},{y})}}" + " ".join(texts)))
            continue
        for i, w in enumerate(g):
            s = g[0]["s"] if i == 0 else w["s"]
            e = g[i + 1]["s"] if i + 1 < len(g) else g_end
            if e - s < 0.02:
                continue
            parts = []
            for j, t in enumerate(texts):
                if j == i:
                    scale = "" if (i == 0 and st["pop"]) else ("\\fscx112\\fscy112" if st["pop"] else "")
                    parts.append(f"{{\\c{hl}{scale}}}{t}{{\\c{WHITE}\\fscx100\\fscy100}}")
                else:
                    parts.append(t)
            if i == 0 and st["pop"]:
                # Group entrance: rise 24 px with an overshoot scale, so each new line lands with energy.
                lead = (f"{{\\move({x},{y + 24},{x},{y},0,120)"
                        "\\fscx70\\fscy70\\t(0,110,\\fscx106\\fscy106)\\t(110,180,\\fscx100\\fscy100)")
            else:
                lead = f"{{\\pos({x},{y})"
            events.append((s, e, "Caption", lead + "}" + " ".join(parts)))
    return events


def overlay_events(overlays, W, H, lang, total):
    """Motion-graphics overlays. Each overlay has output-timeline 't' (seconds) and 'd' duration."""
    ev = []
    font = LANG_FONTS.get(lang, LANG_FONTS["en"])
    vertical = H > W
    for o in overlays:
        t, d = o["t"], o.get("d", 2.5)
        if t < 0:
            t = max(total + t, 0)
        e = min(t + d, total)
        kind = o["type"]
        col = ass_color(o.get("color"), "yellow")
        text = esc(o.get("text", ""))
        if kind == "hook":
            # Big boxed title that pops in at the top of the frame.
            y = int(H * (0.16 if vertical else 0.12))
            ev.append((t, e, "Hook",
                       f"{{\\pos({W // 2},{y})\\fad(80,200)\\fscx60\\fscy60\\t(0,140,\\fscx108\\fscy108)"
                       f"\\t(140,220,\\fscx100\\fscy100)\\3c{col}}}{text}"))
        elif kind == "callout":
            # Single punchy word/phrase centre screen with a slight rotation snap.
            y = int(H * (0.42 if vertical else 0.45))
            ev.append((t, e, "Callout",
                       f"{{\\pos({W // 2},{y})\\fad(60,120)\\frz-8\\fscx40\\fscy40"
                       f"\\t(0,120,\\frz3\\fscx115\\fscy115)\\t(120,200,\\frz0\\fscx100\\fscy100)\\c{col}}}{text}"))
        elif kind == "lower_third":
            # Accent bar + name + subtitle sliding in from the left.
            bx = int(W * 0.06)
            by = int(H * (0.60 if vertical else 0.78))
            bar_w, bar_h = int(W * (0.62 if vertical else 0.34)), int(H * 0.008)
            ev.append((t, e, "Shape",
                       f"{{\\pos({bx},{by})\\c{col}\\fad(100,250)\\clip(0,0,0,{H})"
                       f"\\t(0,300,\\clip(0,0,{W},{H}))\\p1}}m 0 0 l {bar_w} 0 {bar_w} {bar_h} 0 {bar_h}{{\\p0}}"))
            ev.append((t + 0.1, e, "LowerTitle",
                       f"{{\\move({bx - 60},{by - 12},{bx},{by - 12},0,260)\\fad(150,250)}}{esc(o.get('title', ''))}"))
            if o.get("subtitle"):
                ev.append((t + 0.2, e, "LowerSub",
                           f"{{\\move({bx - 60},{by + bar_h + 10},{bx},{by + bar_h + 10},0,260)\\fad(150,250)}}"
                           f"{esc(o['subtitle'])}"))
        elif kind == "cta":
            y = int(H * (0.30 if vertical else 0.20))
            ev.append((t, e, "Hook",
                       f"{{\\pos({W // 2},{y})\\fad(100,200)\\fscx50\\fscy50\\t(0,180,\\fscx100\\fscy100)"
                       f"\\3c{col}}}{text}"))
        elif kind == "text":
            # Free text at normalized position: {"x":0.5,"y":0.2,"size":0.05}
            px, py = int(W * o.get("x", 0.5)), int(H * o.get("y", 0.2))
            size = int(H * o.get("size", 0.045))
            ev.append((t, e, "Caption", f"{{\\pos({px},{py})\\fs{size}\\fad(120,120)\\c{col}}}{text}"))
        elif kind == "headline":
            ev += headline_events(o, t, e, W, H)
        elif kind == "chapter":
            if "d" not in o:  # holds until the next chapter starts (or the end)
                later = [x["t"] for x in overlays if x["type"] == "chapter" and x["t"] > t]
                e = min(later) if later else total
            ev += chapter_events(o, t, e, W, H, ass_color(o.get("color"), "orange"))
    return ev


def chapter_events(o, t, e, W, H, col):
    """'STEP 2/4 · TOOLS' pill (top-left, inside the Reels safe zone) that wipes open, a segmented step
    track under it, and an optional line of text that types itself out."""
    fs = int(min(W, H) * 0.036)
    x0, y0 = int(W * 0.07), int(H * (0.155 if H > W else 0.07))
    head = f"STEP {o.get('step', 1)}/{o.get('of', 4)}"
    tail = f"  ·  {esc(o['label']).upper()}" if o.get("label") else ""
    padx, ph = int(fs * 0.85), int(fs * 1.9)
    pw = int(text_width(head + tail, CHIP_FONT, fs) + 2 * padx)
    wipe = f"\\clip({x0},0,{x0},{H})\\t(0,260,0.5,\\clip(0,0,{W},{H}))"
    ev = [(t, e, "Shape", f"{{\\pos({x0},{y0})\\c{col}\\fad(0,180){wipe}\\p1}}{rrect(pw, ph, ph / 2)}{{\\p0}}"),
          (t + 0.08, e, "Chip", f"{{\\pos({x0 + padx},{y0 + ph // 2})\\fad(120,180)\\c{INK}}}{head}"
                                f"{{\\1a&H50&}}{tail}")]
    # Step track: one short bar per step; done steps solid, the current one fills in, upcoming ones dim.
    n, cur = int(o.get("of", 4)), int(o.get("step", 1))
    bw, bh, gap = int(fs * 1.5), max(5, fs // 6), int(fs * 0.3)
    by = y0 + ph + int(fs * 0.45)
    for k in range(n):
        bx = x0 + k * (bw + gap)
        bar = f"{rrect(bw, bh, bh / 2)}"
        if k + 1 < cur:
            ev.append((t + 0.1, e, "Shape", f"{{\\pos({bx},{by})\\c{col}\\fad(120,180)\\p1}}{bar}{{\\p0}}"))
        else:
            ev.append((t + 0.1, e, "Shape", f"{{\\pos({bx},{by})\\c&HFFFFFF&\\1a&HB0&\\fad(120,180)\\p1}}{bar}{{\\p0}}"))
        if k + 1 == cur:
            ev.append((t + 0.25, e, "Shape", f"{{\\pos({bx},{by})\\c{col}\\fad(0,180)\\clip({bx},0,{bx},{H})"
                                             f"\\t(0,450,0.6,\\clip({bx},0,{bx + bw},{H}))\\p1}}{bar}{{\\p0}}"))
    # Optional typed line, e.g. the search/prompt the speaker is describing.
    line = esc(o.get("text", ""))
    if line:
        tfs = int(fs * 1.25)
        tfs = int(min(tfs, tfs * (W - 2 * x0) / max(text_width(line, CHIP_FONT, tfs), 1)))
        ty = by + bh + int(tfs * 1.1)
        cps, start = o.get("cps", 30), t + 0.35
        for k in range(1, len(line) + 1):
            s0, s1 = start + (k - 1) / cps, (start + k / cps) if k < len(line) else e
            if s0 < e:
                caret = "{\\1a&H40&}|" if k < len(line) else ""
                ev.append((s0, min(s1, e), "Chip", f"{{\\pos({x0},{ty})\\fs{tfs}\\c&HFFFFFF&\\bord3\\3c&H000000&"
                                                    f"\\3a&H90&\\blur2}}{line[:k]}{caret}"))
    return ev


def write_behind_ass(path, W, H, items, total):
    """Giant words that sit BEHIND the speaker (render.py lays the person cut-out over this layer)."""
    font = "Montserrat Black"
    events = []
    for o in items:
        t, e = o["t"], min(o["t"] + o.get("d", 2.5), total)
        text = esc(o.get("text", "")).upper()
        fs = int(H * o.get("size", 0.15))
        fs = int(min(fs, fs * W * 0.92 / max(text_width(text, font, fs), 1)))
        col = ass_color(o.get("color"), "red")
        ms = int((e - t) * 1000)
        events.append((t, e, "Behind", f"{{\\pos({W // 2},{int(H * o.get('y', 0.27))})\\c{col}\\fad(50,140)"
                                       f"\\fscx122\\fscy122\\t(0,150,\\fscx100\\fscy100)"
                                       f"\\t(150,{ms},\\fscx105\\fscy105)\\fs{fs}}}{text}"))
    styles = [f"Style: Behind,{font},{int(H * 0.15)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,"
              f"100,100,0,0,1,0,0,5,0,0,0,1"]
    write_doc(path, W, H, styles, [(s, e, stl, txt, 0) for s, e, stl, txt in events])


def progress_bar_event(W, H, total, color="yellow"):
    h = max(6, int(H * 0.006))
    col = COLORS.get(color, COLORS["yellow"])
    return (0, total, "Shape",
            f"{{\\pos(0,{H - h})\\c{col}\\clip(0,0,0,{H})\\t(0,{int(total * 1000)},\\clip(0,0,{W},{H}))\\p1}}"
            f"m 0 0 l {W} 0 {W} {h} 0 {h}{{\\p0}}")


def write_ass(path, W, H, lang, words, style="bold_pop", overlays=(), progress_bar=False,
              total=0.0, captions=True, emphasis=(), emphasis_times=(), accent="yellow", reveal=None,
              auto_emphasis=True):
    """auto_emphasis: also emphasise every word with a digit in it.
    reveal (style "reveal" only): {"ink": "dark"|"light", "y", "light_spans": [(t0, t1)], "light_y"} + optional
    brand keys "font", "emph_font", "emph_italic", "emph_scale", "emph_bar", "ink_color" (see reveal_events)."""
    st = STYLES[style]
    font = LANG_FONTS.get(lang, LANG_FONTS["en"])
    cap_font = st.get("font", font) if lang == "en" else font
    size = int(H * st["size"]) if H > W else int(H * st["size"] * 1.05)
    # Indic scripts need a little less size + more line height to keep matras readable.
    if lang in ("hi", "te"):
        size = int(size * 0.92)
    hook_size = int(min(W, H) * (0.095 if H > W else 0.075))
    styles = [
        f"Style: Caption,{cap_font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
        f"{st['outline']},{st['shadow']},5,40,40,40,1",
        f"Style: Chip,{CHIP_FONT},{int(min(W, H) * 0.036)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,"
        f"100,100,0,0,1,0,0,4,0,0,0,1",
        f"Style: Hook,{font},{hook_size},&H00000000,&H00FFFFFF,&H0000E6FF,&H00000000,-1,0,0,0,100,100,0,0,3,"
        f"18,0,5,60,60,60,1",
        f"Style: Callout,{font},{int(hook_size * 1.5)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,"
        f"100,100,0,0,1,9,5,5,40,40,40,1",
        f"Style: LowerTitle,{font},{int(hook_size * 0.95)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,"
        f"100,100,0,0,1,4,3,1,40,40,40,1",
        f"Style: LowerSub,{font},{int(hook_size * 0.62)},&H00E0E0E0,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,"
        f"100,100,0,0,1,3,2,7,40,40,40,1",
        "Style: Shape,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    ]
    events = []
    if captions:
        emph = emphasis_set(words, emphasis, emphasis_times, auto=auto_emphasis)
        r = reveal or {}
        cap = (word_events(words, W, H, size, emph, accent) if style == "word"
               else reveal_events(words, W, H, size, emph, accent, r.get("ink", "dark"), r.get("y"),
                                  r.get("light_spans", ()), r.get("light_y"),
                                  **{k: r[k] for k in BRAND_KEYS if r.get(k) is not None}) if style == "reveal"
               else caption_events(words, W, H, lang, style))
        events += [(s, e, stl, txt, 0 if stl == "Shape" else 1) for s, e, stl, txt in cap]  # text over its bars
    events += [(s, e, stl, txt, 2) for s, e, stl, txt in overlay_events(overlays, W, H, lang, total)]
    if progress_bar:
        s, e, stl, txt = progress_bar_event(W, H, total)
        events.append((s, e, stl, txt, 1))
    write_doc(path, W, H, styles, events)


def write_doc(path, W, H, styles, events):
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        *styles, "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for s, e, stl, txt, layer in sorted(events, key=lambda x: x[0]):
        if e > s:
            lines.append(f"Dialogue: {layer},{ts(s)},{ts(e)},{stl},,0,0,0,,{txt}")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")


def write_srt(path, words, lang, max_words=7, max_chars=42):
    """Plain .srt for uploading as YouTube closed captions."""
    def srt_ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    out = []
    for i, g in enumerate(group_words(words, max_words, max_chars), 1):
        out += [str(i), f"{srt_ts(g[0]['s'])} --> {srt_ts(g[-1]['e'] + 0.2)}", " ".join(w["w"] for w in g), ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
