"""Animated captions + motion graphics as one ASS subtitle file (rendered by libass in ffmpeg).

libass shapes Devanagari and Telugu correctly (HarfBuzz), supports per-word colour/scale
animation (\\t), movement (\\move), fades, rotation and vector drawings (\\p1), which is
enough for word-highlight captions, hook titles, lower thirds, callouts and progress bars.
"""
from common import LANG_FONTS

# Colours are ASS &HBBGGRR&
WHITE, BLACK = "&HFFFFFF&", "&H000000&"
COLORS = {
    "yellow": "&H00E6FF&", "green": "&H66FF22&", "cyan": "&HFFE600&",
    "red": "&H3C3CFF&", "orange": "&H0090FF&", "pink": "&HB45AFF&", "white": WHITE,
}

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
}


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
        col = COLORS.get(o.get("color", "yellow"), o.get("color", COLORS["yellow"]))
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
    return ev


def progress_bar_event(W, H, total, color="yellow"):
    h = max(6, int(H * 0.006))
    col = COLORS.get(color, COLORS["yellow"])
    return (0, total, "Shape",
            f"{{\\pos(0,{H - h})\\c{col}\\clip(0,0,0,{H})\\t(0,{int(total * 1000)},\\clip(0,0,{W},{H}))\\p1}}"
            f"m 0 0 l {W} 0 {W} {h} 0 {h}{{\\p0}}")


def write_ass(path, W, H, lang, words, style="bold_pop", overlays=(), progress_bar=False,
              total=0.0, captions=True):
    st = STYLES[style]
    font = LANG_FONTS.get(lang, LANG_FONTS["en"])
    size = int(H * st["size"]) if H > W else int(H * st["size"] * 1.05)
    # Indic scripts need a little less size + more line height to keep matras readable.
    if lang in ("hi", "te"):
        size = int(size * 0.92)
    hook_size = int(min(W, H) * (0.095 if H > W else 0.075))
    styles = [
        f"Style: Caption,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
        f"{st['outline']},{st['shadow']},5,40,40,40,1",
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
        events += [(s, e, stl, txt, 0) for s, e, stl, txt in caption_events(words, W, H, lang, style)]
    events += [(s, e, stl, txt, 2) for s, e, stl, txt in overlay_events(overlays, W, H, lang, total)]
    if progress_bar:
        s, e, stl, txt = progress_bar_event(W, H, total)
        events.append((s, e, stl, txt, 1))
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
