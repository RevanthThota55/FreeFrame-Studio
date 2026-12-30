"""Sound-effects library: many takes of every kind of sound, so no two moments in a video sound the same.

  vw sfx synth [--n 10]                 original sounds made with numpy (ours, CC0): whooshes, risers, typing...
  vw sfx import <dir|zip> --source "Kenney UI Audio" [--license CC0] [--cat click]
                                        add a pack (any audio format); categories are guessed from file names
  vw sfx list [cat]                     categories, take counts, sources
  vw sfx preview <cat> [--tags soft]    every take of a category back to back (work/_sfx_preview/<cat>.wav)

Library: sfx/lib/<cat>/<name>.wav (48 kHz stereo, silence trimmed, level matched) + sfx/lib/library.json
(per take: cat, dur, peak = loudest moment, tags, source, license). render.py turns on-screen moments (cuts,
cards, callouts, typed lines...) into categories with `auto_events()`, then `build_bus()` draws a different take
for each one (seeded: renders stay deterministic), nudges its pitch/gain a little, lines its loudest moment up
with the moment on screen and mixes everything into one stem.
Across videos: sfx/lib/usage.json records the takes each video (output name) used, and a new video draws the
takes the last few videos did not use first, so consecutive videos never share the same sounds.
"""
import argparse
import datetime
import hashlib
import json
import random
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

from common import ROOT

LIB = ROOT / "sfx" / "lib"
MANIFEST = LIB / "library.json"
USAGE = LIB / "usage.json"   # {"videos": {<output stem>: {"first", "last", "takes"}}}
RECENT_VIDEOS = 6            # a new video steers clear of the takes these many earlier videos used
SR = 48000
AUDIO_EXT = {".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aif", ".aiff", ".opus"}

CATS = {
    "whoosh": "big air sweep: full-screen card in, scene change",
    "swish": "light, short air movement: visible jump cut",
    "swipe": "fast bright UI swipe: card over the speaker, lower third",
    "slide": "card / paper sliding into place: the next screenshot card",
    "page": "page flip, book open/close",
    "click": "UI or mouse click: chapter, button",
    "tick": "tiny tick: checklist row, counter step",
    "pop": "pop, bubble, pluck: callout word",
    "blip": "UI blip: open / close / maximise",
    "ding": "notification, bell, success: stat lands, CTA",
    "error": "wrong answer / buzz",
    "glitch": "digital glitch, stutter, scratch: pattern interrupt",
    "digital": "zaps, lasers, power-ups (sci-fi / game)",
    "hit": "impact / boom: hook, big reveal",
    "clank": "metal or glass impact",
    "riser": "build-up that ends on a hit",
    "drop": "downlifter / sub drop after a hit",
    "type": "keyboard typing burst: terminal, prompt being typed",
    "shutter": "camera shutter: screenshot",
    "coins": "coins / chips: money stats",
}

# Import: file-name keywords -> category, first match wins (tuned on Kenney's packs, works for most packs).
GUESS = [
    (r"whoosh|woosh|swoosh|transition", "whoosh"), (r"swish|swipe|cloth", "swish"),
    (r"card-(slide|shove|place|fan)|cards-pack|book-?place|slide|paper", "slide"), (r"book|page", "page"),
    (r"typ(e|ing)|keyboard|keystroke", "type"), (r"shutter|camera", "shutter"),
    (r"tick|scroll", "tick"), (r"click|select|toggle|switch|mouse|button", "click"),
    (r"glitch|scratch|stutter", "glitch"), (r"error|wrong|buzz|fail", "error"),
    (r"impact(metal|glass|tin|plate|mining)|metal|clank|clang", "clank"),
    (r"laser|zap|phaser|power-?up|phasejump|spacetrash|high(up|down)|low(down|random|threetone)|pepsound", "digital"),
    (r"confirm|glass|bong|bell|ding|chime|tone|success|notif", "ding"),
    (r"pluck|pop|bubble|drop_\d", "pop"), (r"maximi|minimi|open|close|back_|question|rollover|blip", "blip"),
    (r"impact|punch|hit|thud|boom|knock|slam", "hit"),
    (r"riser|rise|build|swell", "riser"), (r"downlifter|sub-?drop|fall", "drop"),
    (r"coin|chip|cash|money", "coins"),
]
SKIP = r"preview|footstep|dice|die-throw|door|creak|belt|leather|knife|chop|pot\d|latch"


# ---------------------------------------------------------------------------------------------- DSP helpers
def _t(n):
    return np.arange(n) / SR


def _env(n, peak=0.5, a=2.0, r=2.0):
    """Swell to the loudest point at `peak` (fraction of n), then fade; a/r shape the two sides."""
    x = np.linspace(0, 1, n)
    p = min(max(peak, 0.02), 0.98)
    return np.where(x < p, (x / p) ** a, ((1 - x) / (1 - p)) ** r)


def _fft_filter(x, gain):
    """Static filter: gain(freqs) applied on the whole (short) signal."""
    X = np.fft.rfft(x)
    return np.fft.irfft(X * gain(np.fft.rfftfreq(len(x), 1 / SR)), len(x))


def _hp(x, fc):
    return _fft_filter(x, lambda f: 1 / np.sqrt(1 + (fc / np.maximum(f, 1)) ** 4))


def _lp(x, fc):
    return _fft_filter(x, lambda f: 1 / np.sqrt(1 + (f / fc) ** 4))


def _bp(x, fc, q=2.0):
    return _fft_filter(x, lambda f: np.exp(-0.5 * (np.log2(np.maximum(f, 1) / fc) * q) ** 2))


def _pink(rng, n):
    return _fft_filter(rng.standard_normal(n), lambda f: 1 / np.sqrt(np.maximum(f, 20)))


def _sweep(x, centers, width_oct):
    """Time-varying band-pass (STFT): the noise band follows `centers` (Hz, one per sample)."""
    N, hop = 1024, 256
    win = np.hanning(N)
    pad = np.concatenate([np.zeros(N), x, np.zeros(N)])
    out, norm = np.zeros_like(pad), np.zeros_like(pad)
    f = np.fft.rfftfreq(N, 1 / SR)
    lf = np.log2(np.maximum(f, 1))
    for s in range(0, len(pad) - N, hop):
        fc = centers[min(max(s + N // 2 - N, 0), len(centers) - 1)]
        g = np.exp(-0.5 * ((lf - np.log2(fc)) / width_oct) ** 2)
        out[s:s + N] += np.fft.irfft(np.fft.rfft(pad[s:s + N] * win) * g, N) * win
        norm[s:s + N] += win ** 2
    return (out / np.maximum(norm, 1e-6))[N:N + len(x)]


def _glide(f0, f1, n, curve=1.0):
    """Sine whose pitch moves from f0 to f1 (exponentially; curve > 1 = late move)."""
    x = np.linspace(0, 1, n) ** curve
    return np.sin(2 * np.pi * np.cumsum(f0 * (f1 / f0) ** x) / SR)


def _pan(mono, start=0.0, end=None, haas=0.0):
    """Equal-power pan from start to end (-1 left .. 1 right), with an optional tiny inter-channel delay."""
    p = np.linspace(start, start if end is None else end, len(mono))
    ang = (p + 1) * np.pi / 4
    left, right = mono * np.cos(ang), mono * np.sin(ang)
    if haas:
        d = int(abs(haas) * SR)
        if haas > 0:
            right = np.concatenate([np.zeros(d), right[:-d or None]])
        else:
            left = np.concatenate([np.zeros(d), left[:-d or None]])
    return np.stack([left, right], 1) * np.sqrt(2)


def _verb(st, rng, mix=0.15, decay=0.35):
    """Small diffuse room: convolve with decaying, darkened noise (different per channel = width)."""
    if mix <= 0:
        return st
    st = st.copy()
    fo = min(int(0.02 * SR), len(st))  # dry sound must not stop dead under its own tail (audible click)
    st[len(st) - fo:] *= np.linspace(1, 0, fo)[:, None]
    m = int(decay * 4 * SR)
    t = _t(m)
    out = np.zeros((len(st) + m - 1, 2))
    for c in range(2):
        ir = _lp(rng.standard_normal(m), 5000) * np.exp(-t / decay * 3)
        ir /= np.sqrt((ir ** 2).sum()) + 1e-9
        L = len(st) + m - 1
        wet = np.fft.irfft(np.fft.rfft(st[:, c], L) * np.fft.rfft(ir, L), L)
        out[:, c] = wet * mix
        out[:len(st), c] += st[:, c] * (1 - mix * 0.5)
    tail = np.abs(out).max(1)
    last = len(tail) - np.argmax(tail[::-1] > 1e-4 * tail.max())
    return out[:max(last, len(st))]


def _st(mono):
    return np.stack([mono, mono], 1)


def _place(buf, clip, at):
    a = int(at * SR)
    b = min(len(buf), a + len(clip))
    if b > a:
        buf[a:b] += clip[:b - a]


# ---------------------------------------------------------------------------------------------- recipes
# Each recipe(rng, i) -> (stereo float array, tags). i lets a recipe cycle through its flavours.
def r_whoosh(rng, i):
    dur = rng.uniform(0.45, 1.1)
    n = int(dur * SR)
    peak = rng.uniform(0.35, 0.68)
    lo, hi = rng.uniform(220, 600), rng.uniform(1800, 6500)
    shape = _env(n, peak, rng.uniform(1.4, 2.6), rng.uniform(1.2, 2.4))
    src = _pink(rng, n) if i % 2 else rng.standard_normal(n)
    x = _sweep(src, lo * (hi / lo) ** shape, rng.uniform(0.6, 1.3)) * shape ** 1.2
    tags = ["airy"]
    if i % 3 == 0:  # heavy flavour: a low doppler body under the air
        f0 = rng.uniform(90, 140)
        x += _glide(f0, f0 * 0.5, n) * shape ** 2 * np.abs(x).max() * 0.9
        tags = ["heavy"]
    side = rng.choice([-1, 1])
    st = _pan(x, side * rng.uniform(0.4, 0.8), -side * rng.uniform(0.3, 0.8), haas=side * 0.0004)
    return _verb(st, rng, rng.uniform(0.1, 0.25), rng.uniform(0.2, 0.45)), tags + (["long"] if dur > 0.8 else [])


def r_swish(rng, i):
    n = int(rng.uniform(0.2, 0.42) * SR)
    peak = rng.uniform(0.35, 0.6)
    lo, hi = rng.uniform(600, 1300), rng.uniform(3500, 8500)
    shape = _env(n, peak, 1.8, 1.6)
    x = _sweep(rng.standard_normal(n), lo * (hi / lo) ** shape, rng.uniform(0.45, 0.9)) * shape
    side = rng.choice([-1, 1])
    return _verb(_pan(x, side * 0.35, -side * 0.35), rng, 0.08, 0.2), ["soft"]


def r_swipe(rng, i):
    n = int(rng.uniform(0.1, 0.22) * SR)
    t = np.linspace(0, 1, n)
    up = i % 2 == 0
    lo, hi = rng.uniform(1500, 3000), rng.uniform(6000, 11000)
    centers = lo * (hi / lo) ** (t if up else 1 - t)
    shape = _env(n, rng.uniform(0.55, 0.8), 1.5, 1.2)
    x = _sweep(rng.standard_normal(n), centers, rng.uniform(0.4, 0.7)) * shape
    if i % 3 == 1:  # faint tonal chirp
        x += (_glide(800, 2600, n) if up else _glide(2600, 800, n)) * shape * np.abs(x).max() * 0.25
    side = rng.choice([-1, 1])
    return _pan(x, side * 0.3, -side * 0.3), ["up" if up else "down"]


def r_riser(rng, i):
    dur = [1.0, 1.5, 2.0, 2.5, 3.0][i % 5] * rng.uniform(0.95, 1.05)
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    x = _sweep(rng.standard_normal(n), 400 * (rng.uniform(7000, 10000) / 400) ** t ** 1.5, 0.9) * t ** 2
    f0 = rng.uniform(110, 220)
    oct_ = rng.choice([1, 2])
    tone = sum(_glide(f0 * k, f0 * k * 2 ** oct_, n, 1.3) / k for k in (1, 2, 3, 4, 5))
    x = x / (np.abs(x).max() + 1e-9) + tone / np.abs(tone).max() * 0.35 * t ** 2.2
    if i % 2:  # accelerating tremolo
        rate = 3 + 15 * t ** 2
        x *= 1 - 0.35 * (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(rate) / SR))
    x[-int(0.005 * SR):] *= np.linspace(1, 0, int(0.005 * SR))
    return _verb(_pan(x, -0.2, 0.2), rng, 0.15, 0.4), ["long" if dur > 1.8 else "short"]


def r_drop(rng, i):
    dur = rng.uniform(0.9, 2.0)
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    sub = _glide(rng.uniform(120, 180), rng.uniform(32, 45), n, 0.6) * np.exp(-t * rng.uniform(1.5, 3))
    air = _sweep(rng.standard_normal(n), 6000 * (300 / 6000) ** t, 0.8) * (1 - t) ** 2
    x = sub + air / (np.abs(air).max() + 1e-9) * (0.15 if i % 2 else 0.4)
    return _verb(_pan(x, 0.2, -0.2), rng, 0.12, 0.5), ["sub"] if i % 2 else ["air"]


def r_hit(rng, i):
    kind = ["boom", "punch", "thud"][i % 3]
    dur = {"boom": rng.uniform(0.9, 1.6), "punch": rng.uniform(0.3, 0.45), "thud": rng.uniform(0.25, 0.4)}[kind]
    n = int(dur * SR)
    t = _t(n)
    f0 = {"boom": rng.uniform(130, 170), "punch": rng.uniform(170, 220), "thud": rng.uniform(110, 150)}[kind]
    f1 = rng.uniform(38, 55)
    freq = f1 + (f0 - f1) * np.exp(-t * 28)
    sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * (3.0 / dur))
    x = np.tanh(sub * rng.uniform(1.8, 3.5))
    body = _lp(rng.standard_normal(n), rng.uniform(600, 1400)) * np.exp(-t * 18)
    x += body / (np.abs(body).max() + 1e-9) * 0.35
    if kind != "thud":
        m = int(0.012 * SR)
        click = _hp(rng.standard_normal(m), 2000) * np.exp(-np.arange(m) / (0.003 * SR))
        x[:m] += click / np.abs(click).max() * (0.7 if kind == "punch" else 0.45)
    st = _verb(_st(x), rng, {"boom": 0.25, "punch": 0.12, "thud": 0.06}[kind], {"boom": 1.0}.get(kind, 0.3))
    return st, [kind, "soft" if kind == "thud" else "big"]


def r_type(rng, i):
    dur = rng.uniform(0.8, 2.2)
    n = int(dur * SR) + SR // 4
    buf = np.zeros((n, 2))
    at, k = 0.02, 0
    fast = i % 2 == 0
    while at < dur:
        space = k % rng.integers(6, 10) == 5
        m = int(0.045 * SR)
        tt = _t(m)
        bright = rng.uniform(2500, 5000)
        key = _bp(rng.standard_normal(m), bright, 1.5) * np.exp(-tt / 0.0025)
        key += np.sin(2 * np.pi * rng.uniform(1200, 2200) * tt) * np.exp(-tt / 0.004) * 0.5
        key += np.sin(2 * np.pi * rng.uniform(170, 320) * (0.7 if space else 1) * tt) * np.exp(-tt / 0.012) * (0.9 if space else 0.4)
        key = key / (np.abs(key).max() + 1e-9) * 10 ** (rng.uniform(-3, 1.5) / 20)
        st = _pan(key, rng.uniform(-0.3, 0.3))
        _place(buf, st, at)
        _place(buf, st * 0.22, at + rng.uniform(0.05, 0.09))  # key release
        gap = rng.gamma(4, (0.022 if fast else 0.032))
        at += min(max(gap, 0.055), 0.2) + (rng.uniform(0.15, 0.3) if rng.random() < 0.08 else 0)
        k += 1
    return _verb(buf, rng, 0.06, 0.12), ["fast" if fast else "slow"]


def r_shutter(rng, i):
    n = int(0.25 * SR)
    buf = np.zeros(n)

    def clack(scale):
        m = int(0.03 * SR)
        tt = _t(m)
        c = _bp(rng.standard_normal(m), rng.uniform(2500, 4500), 1.2) * np.exp(-tt / 0.003)
        c += np.sin(2 * np.pi * rng.uniform(3000, 4500) * tt) * np.exp(-tt / 0.006) * 0.6
        c += np.sin(2 * np.pi * rng.uniform(700, 1100) * tt) * np.exp(-tt / 0.012) * 0.5
        return c / np.abs(c).max() * scale

    gap = rng.uniform(0.045, 0.11)
    _place(buf, clack(1.0), 0.005)
    if i % 2:  # mechanism whirr between the two clacks
        m = int(gap * SR)
        w = _bp(rng.standard_normal(m), 1500, 1.5) * np.hanning(m) * 0.18
        _place(buf, w, 0.01)
    _place(buf, clack(rng.uniform(0.6, 0.85)), 0.005 + gap)
    return _verb(_st(buf), rng, 0.08, 0.15), []


def r_pop(rng, i):
    n = int(rng.uniform(0.08, 0.16) * SR)
    t = _t(n)
    f0 = rng.uniform(380, 1300)
    if i % 3 == 2:  # bubble: pitch rises
        x = np.sin(2 * np.pi * np.cumsum(f0 * (1 + 0.9 * (1 - np.exp(-t * 40)))) / SR) * np.exp(-t * 30)
        tags = ["bubble"]
    else:  # mouth pop: pitch drops into the note
        x = np.sin(2 * np.pi * np.cumsum(f0 * (1 + rng.uniform(0.8, 1.6) * np.exp(-t * 60))) / SR) * np.exp(-t * rng.uniform(26, 45))
        tags = ["pop"]
    m = int(0.004 * SR)
    x[:m] += _hp(rng.standard_normal(m), 1500) * 0.25
    return _st(x), tags + (["low"] if f0 < 650 else ["high"])


def r_tick(rng, i):
    n = int(0.05 * SR)
    t = _t(n)
    if i % 2:
        x = np.sin(2 * np.pi * rng.uniform(2500, 6000) * t) * np.exp(-t / rng.uniform(0.004, 0.008))
        tags = ["digital"]
    else:
        x = _bp(rng.standard_normal(n), rng.uniform(900, 1800), 4.0) * np.exp(-t / 0.008)
        tags = ["wood"]
    return _st(x), tags


def r_ding(rng, i):
    kind = ["bell", "notify", "marimba"][i % 3]
    n = int(rng.uniform(0.7, 1.4) * SR)
    t = _t(n)
    f = rng.uniform(600, 1250)
    if kind == "bell":  # Risset-style inharmonic partials
        parts = [(0.56, 1, 1.0), (0.92, 0.67, 0.9), (1.19, 1, 0.6), (1.71, 1.8, 0.5), (2.0, 2.7, 0.35), (2.74, 1.67, 0.3),
                 (3.0, 1.46, 0.25), (3.76, 1.33, 0.2), (4.07, 1.33, 0.15)]
        x = sum(np.sin(2 * np.pi * f * r * t) * np.exp(-t * 3 * d) * a for r, d, a in parts)
    elif kind == "notify":  # two soft notes, a third or fifth apart
        x = np.zeros(n)
        for k, ratio in enumerate([1, rng.choice([1.26, 1.335, 1.5])]):
            a = int(k * rng.uniform(0.08, 0.12) * SR)
            tt = t[:n - a]
            note = (np.sin(2 * np.pi * f * ratio * tt) + 0.3 * np.sin(4 * np.pi * f * ratio * tt)) * np.exp(-tt * 6)
            x[a:] += note * np.minimum(tt / 0.004, 1)
    else:  # marimba: fundamental + 4th partial, quick decay
        x = np.sin(2 * np.pi * f * 0.5 * t) * np.exp(-t * 7) + 0.4 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 20)
    return _verb(_st(x), rng, 0.18, 0.5), [kind]


def r_glitch(rng, i):
    total = rng.uniform(0.2, 0.5)
    buf = np.zeros((int(total * SR) + 100, 2))
    at, prev = 0.0, None
    while at < total:
        m = int(rng.uniform(0.02, 0.06) * SR)
        kind = rng.choice(["square", "crush", "gap", "repeat"], p=[0.35, 0.35, 0.1, 0.2])
        if kind == "repeat" and prev is not None:
            s = prev[:m] if len(prev) >= m else np.resize(prev, m)
        elif kind == "square":
            s = np.sign(np.sin(2 * np.pi * rng.uniform(200, 2000) * _t(m))) * 0.5
        elif kind == "crush":
            bits, hold = rng.integers(3, 6), rng.integers(4, 16)
            s = np.repeat(rng.standard_normal(m // hold + 1), hold)[:m]
            s = np.round(np.clip(s * 0.4, -1, 1) * 2 ** bits) / 2 ** bits
        else:
            s = np.zeros(m)
        fade = np.minimum(1, np.minimum(np.arange(m), np.arange(m)[::-1]) / (0.001 * SR))
        s = s * fade
        _place(buf, _pan(s, rng.uniform(-0.7, 0.7)), at)
        prev, at = s, at + m / SR
    return buf, []


def r_click(rng, i):
    n = int(0.16 * SR)
    buf = np.zeros(n)
    for k, scale in enumerate([1.0, rng.uniform(0.3, 0.5)]):  # press + release
        m = int(0.02 * SR)
        tt = _t(m)
        c = _bp(rng.standard_normal(m), rng.uniform(3000, 5500), 1.5) * np.exp(-tt / 0.0015)
        c += np.sin(2 * np.pi * rng.uniform(1500, 3000) * tt) * np.exp(-tt / 0.003) * 0.6
        _place(buf, c / np.abs(c).max() * scale, 0.003 + k * rng.uniform(0.06, 0.1))
    return _st(buf), ["mouse"]


RECIPES = {"whoosh": (r_whoosh, 12), "swish": (r_swish, 10), "swipe": (r_swipe, 10), "riser": (r_riser, 8),
           "drop": (r_drop, 6), "hit": (r_hit, 12), "type": (r_type, 8), "shutter": (r_shutter, 6),
           "pop": (r_pop, 10), "tick": (r_tick, 8), "ding": (r_ding, 9), "glitch": (r_glitch, 8), "click": (r_click, 6)}


# ---------------------------------------------------------------------------------------------- library files
def _trim_level(x, thresh_db=-50):
    """Trim leading/trailing silence, level-match (loudest 30 ms at -16 dBFS RMS, peaks under -1 dBFS)."""
    if x.ndim == 1:
        x = _st(x)
    env = np.abs(x).max(1)
    on = np.where(env > env.max() * 10 ** (thresh_db / 20))[0]
    if len(on):
        x = x[max(on[0] - int(0.003 * SR), 0):min(on[-1] + int(0.02 * SR), len(x))]
    w = int(0.03 * SR)
    mono = x.mean(1)
    rms = np.sqrt(np.convolve(mono ** 2, np.ones(w) / w, "same"))
    gain = min(10 ** (-16 / 20) / (rms.max() + 1e-9), 10 ** (-1 / 20) / (np.abs(x).max() + 1e-9))
    x = x * gain
    fi, fo = min(int(0.002 * SR), len(x)), min(int(0.01 * SR), len(x))
    x[:fi] *= np.linspace(0, 1, fi)[:, None]
    x[len(x) - fo:] *= np.linspace(1, 0, fo)[:, None]
    return x, float(np.argmax(rms) / SR)


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"sounds": []}


def save_manifest(m):
    m["sounds"].sort(key=lambda s: (s["cat"], s["id"]))
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")


def _add(m, cat, name, x, source, license_, tags):
    x, peak = _trim_level(x)
    d = LIB / cat
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}.wav"
    sf.write(f, x.astype(np.float32), SR, subtype="PCM_16")
    sid = f"{cat}/{name}"
    m["sounds"] = [s for s in m["sounds"] if s["id"] != sid]
    m["sounds"].append({"id": sid, "cat": cat, "file": f.relative_to(ROOT).as_posix(), "dur": round(len(x) / SR, 3),
                        "peak": round(peak, 3), "tags": tags, "source": source, "license": license_})


def synth(n_scale=1.0):
    m = load_manifest()
    total = 0
    for cat, (fn, count) in RECIPES.items():
        for i in range(max(1, round(count * n_scale))):
            rng = np.random.default_rng(int(hashlib.md5(f"{cat}{i}".encode()).hexdigest()[:8], 16))
            x, tags = fn(rng, i)
            _add(m, cat, f"ff_{cat}_{i + 1:02d}", x, "FreeFrame synth", "CC0 (original)", tags)
            total += 1
        print(f"  {cat:8s} {max(1, round(count * n_scale))} takes")
    save_manifest(m)
    print(f"Synthesised {total} sounds -> {LIB.relative_to(ROOT)}")


def decode(path):
    """Any audio file -> float32 stereo 48 kHz (ffmpeg)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                       capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def guess_cat(stem):
    s = stem.lower()
    if re.search(SKIP, s):
        return None
    return next((cat for pat, cat in GUESS if re.search(pat, s)), None)


def _tags_from_name(stem):
    s = stem.lower()
    return [w for w in ("heavy", "medium", "light", "soft", "metal", "glass", "wood", "punch", "plate", "low", "high")
            if w in s]


def import_pack(src, source, license_="CC0", cat=None):
    src = Path(src)
    slug = re.sub(r"[^a-z0-9]+", "-", source.lower()).strip("-")[:24]
    m = load_manifest()
    added, skipped = {}, []
    with tempfile.TemporaryDirectory() as td:
        if src.suffix.lower() == ".zip":  # extract audio members only, flat (never trust paths inside a zip)
            with zipfile.ZipFile(src) as z:
                for info in z.infolist():
                    name = Path(info.filename).name
                    if Path(name).suffix.lower() in AUDIO_EXT and not info.is_dir():
                        (Path(td) / name).write_bytes(z.read(info))
            files = sorted(Path(td).iterdir())
        else:
            files = sorted(p for p in src.rglob("*") if p.suffix.lower() in AUDIO_EXT)
        for f in files:
            c = cat or guess_cat(f.stem)
            if c is None:
                skipped.append(f.name)
                continue
            if c not in CATS:
                raise SystemExit(f"unknown category '{c}' (see `vw sfx list`)")
            name = f"{slug}_{re.sub(r'[^a-z0-9]+', '-', f.stem.lower()).strip('-')}"
            _add(m, c, name, decode(f), source, license_, _tags_from_name(f.stem))
            added[c] = added.get(c, 0) + 1
    save_manifest(m)
    print(f"Imported {sum(added.values())} sounds from {source}: " + ", ".join(f"{k} {v}" for k, v in sorted(added.items())))
    if skipped:
        print(f"  skipped {len(skipped)} (no category; pass --cat to force): {', '.join(skipped[:12])}"
              + (" ..." if len(skipped) > 12 else ""))


def list_lib(cat=None):
    sounds = load_manifest()["sounds"]
    if not sounds:
        print("Library is empty: run `vw sfx synth`, then `vw sfx import <pack.zip> --source ...`")
        return
    for c, desc in CATS.items():
        takes = [s for s in sounds if s["cat"] == c]
        if cat and c != cat:
            continue
        srcs = sorted({s["source"] for s in takes})
        print(f"{c:8s} {len(takes):4d}  {desc}" + (f"   [{', '.join(srcs)}]" if srcs else ""))
        if cat:
            for s in takes:
                print(f"    {s['id']:42s} {s['dur']:5.2f}s  peak {s['peak']:.2f}s  {' '.join(s['tags'])}")
    print(f"total {len(sounds)} sounds")


def preview(cat, tags=None, out=None):
    takes = [s for s in load_manifest()["sounds"] if s["cat"] == cat and (not tags or set(tags) <= set(s["tags"]))]
    if not takes:
        raise SystemExit(f"no takes for {cat} {tags or ''}")
    clips = [sf.read(ROOT / s["file"], always_2d=True)[0] for s in takes]
    gap = np.zeros((int(0.35 * SR), 2))
    x = np.concatenate([c for clip in clips for c in (clip, gap)])
    out = Path(out) if out else ROOT / "work" / "_sfx_preview" / f"{cat}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, x.astype(np.float32), SR)
    print(f"{len(takes)} takes -> {out}")
    for s in takes:
        print(f"  {s['id']}")


# ---------------------------------------------------------------------------------------------- placing sounds
# On-screen moment -> (category, volume, tags). Volumes are relative to the level-matched library takes.
ROLES = {
    "hook": ("hit", 0.40, ["big"]),        # hook overlay
    "headline": ("hit", 0.36, ["soft"]),   # headline title on the opening frame: a low thump, not a boom
    "insert": ("whoosh", 0.32, None),      # full-screen insert comes in
    "card": ("swipe", 0.30, None),         # card / stat over the speaker (alpha insert), lower third
    "item": ("slide", 0.50, None),         # the next card inside a Window insert
    "row": ("tick", 0.40, None),           # checklist row / tree folder / timeline track lights up
    "typing": ("type", 0.32, None),        # a terminal prompt being typed
    "success": ("ding", 0.20, None),       # terminal success line
    "stat": ("ding", 0.24, None),          # a number lands (stat pill, Stat counter)
    "callout": ("pop", 0.38, None),
    "chapter": ("click", 0.40, None),
    "behind": ("hit", 0.45, ["big"]),
    "cta": ("ding", 0.30, None),
    "cut": ("swish", 0.20, None),          # visible jump cut (framing changes); never under a full-screen insert
    "out": (None, 0.22, None),             # leaving a full-screen insert (off by default: "out": "swish")
}
PRIORITY = {"hook": 0, "headline": 0, "behind": 0, "insert": 1, "cta": 1, "card": 2, "item": 2, "stat": 2, "callout": 2,
            "chapter": 2, "success": 3, "row": 3, "typing": 3, "out": 4, "cut": 4}


def auto_events(segs, overlays, inserts, cfg, punch=0.0):
    """On-screen moments of a rendered timeline -> SFX events {t, role, cat, volume, tags[, d, align]}.

    cfg = motion.auto_sfx: true, or {"volume": 1.0, "gap": 0.3, "cuts": "auto"|true|false,
    "roles": {"insert": "slide" | false | {"cat", "volume", "tags"}}}.
    """
    cfg = cfg if isinstance(cfg, dict) else {}
    roles = dict(ROLES)
    for k, v in (cfg.get("roles") or {}).items():
        base = roles.get(k, (None, 0.3, None))
        if v is False or v is None:
            roles[k] = (None, base[1], None)
        elif isinstance(v, str):
            roles[k] = (v, base[1], None)
        else:
            roles[k] = (v.get("cat", base[0]), v.get("volume", base[1]), v.get("tags", base[2]))
    ev = []

    def add(role, t, **kw):
        if t is not None and t >= 0:
            ev.append({"role": role, "t": round(t, 3), **kw})

    full = [(b["t"], b["t"] + b["d"]) for b in inserts if not b.get("alpha")]
    for b in inserts:
        t0, p = b["t"], b.get("props") or {}
        add("card" if b.get("alpha") else "insert", t0)
        if not b.get("alpha"):
            add("out", t0 + b["d"])
        tpl = b.get("template", "")
        if tpl.endswith("Window"):
            for k, it in enumerate(p.get("items", [])):
                if k and it.get("at", 0) > 0.15:
                    add("item", t0 + it["at"])
                if it.get("stat"):
                    add("stat", t0 + it["stat"].get("at", 0))
        elif tpl.endswith("Terminal"):
            for ln in p.get("lines", []):
                kind = ln.get("kind", "prompt")
                if kind == "prompt":
                    add("typing", t0 + ln.get("at", 0), d=round(len(ln.get("text", "")) / 28 + 0.05, 2), align="start")
                elif kind == "success":
                    add("success", t0 + ln.get("at", 0))
        elif tpl.endswith(("Checklist", "Tree", "Timeline")):
            for it in p.get("items") or p.get("children") or p.get("tracks") or []:
                add("row", t0 + it.get("at", 0))
        elif tpl.endswith("Stat"):
            at = p.get("at", 0.25)
            add("stat", t0 + at + max(0.8, min(2.2, b["d"] - at - 0.6)))
    for o in overlays:
        ty = o["type"]
        if ty in ("hook", "behind", "callout", "chapter", "cta"):
            add(ty, o["t"])
        elif ty == "headline":
            add("headline" if o["t"] < 1.0 else "card", o["t"])
        elif ty == "lower_third":
            add("card", o["t"])
    cuts = cfg.get("cuts", "auto")
    if cuts:
        last = -9.0
        for a, b in zip(segs, segs[1:]):
            t = b["out"]
            jump = abs(b["s"] - a["e"]) > 0.02  # contiguous source = no visible cut
            reframe = a.get("zoom_used") != b.get("zoom_used") or a.get("face_y") != b.get("face_y")
            visible = jump and (cuts is True or punch > 0 or reframe)
            hidden = any(s - 0.05 <= t <= e + 0.05 for s, e in full)
            if visible and not hidden and t - last >= 1.5:
                add("cut", t)
                last = t
    # Busy moments: keep the more important sound when two land within `gap` seconds.
    gap = cfg.get("gap", 0.3)
    ev.sort(key=lambda e: (e["t"], PRIORITY.get(e["role"], 5)))
    kept = []
    for e in ev:
        clash = [k for k in kept if abs(k["t"] - e["t"]) < gap]
        if clash:
            if all(PRIORITY.get(e["role"], 5) < PRIORITY.get(k["role"], 5) for k in clash):
                kept = [k for k in kept if k not in clash] + [e]
            continue
        kept.append(e)
    vol = cfg.get("volume", 1.0)
    out = []
    for e in sorted(kept, key=lambda e: e["t"]):
        cat, v, tags = roles.get(e["role"], (None, 0.3, None))
        if cat:
            out.append({**e, "cat": cat, "volume": round(v * vol, 3), **({"tags": tags} if tags else {})})
    return out


# Without a library (fresh clone before `vw sfx synth`): fall back to the original seven files.
LEGACY = {"whoosh": "whoosh", "swish": "whoosh", "swipe": "whoosh", "slide": "whoosh", "pop": "pop", "blip": "pop",
          "hit": "impact", "ding": "chime", "click": "click", "tick": "click", "riser": "riser"}


def recent_takes(seed):
    """take id -> how many videos ago it was last used (1 = the video before this one), from the usage ledger.
    'Before' means first rendered earlier than this video, so re-rendering a video draws the same takes again."""
    if not seed or not USAGE.exists():
        return {}
    vids = json.loads(USAGE.read_text(encoding="utf-8")).get("videos", {})
    mine = vids.get(seed, {}).get("first")
    older = sorted((v for k, v in vids.items() if k != seed and (mine is None or v["first"] < mine)),
                   key=lambda v: v["first"], reverse=True)[:RECENT_VIDEOS]
    age = {}
    for i, v in enumerate(older, 1):
        for tid in v["takes"]:
            age.setdefault(tid, i)
    return age


def log_usage(seed, takes):
    if not seed:
        return
    u = json.loads(USAGE.read_text(encoding="utf-8")) if USAGE.exists() else {"videos": {}}
    now = datetime.datetime.now().isoformat(timespec="milliseconds")
    v = u["videos"].setdefault(seed, {"first": now})
    v.update(last=now, takes=sorted(set(takes)))
    USAGE.write_text(json.dumps(u, indent=1), encoding="utf-8")


class Picker:
    """Deals takes like cards: every take of a category is used once (seeded shuffle) before any repeats.
    `recent` (from recent_takes) puts takes the last videos used at the bottom of the deck: unused ones come first,
    then the ones used longest ago."""

    def __init__(self, seed, recent=None):
        self.rng = random.Random(seed)
        self.sounds = load_manifest()["sounds"]
        self.recent = recent or {}
        self.decks, self.last, self.used = {}, {}, {}

    def pick(self, cat, tags=None):
        key = (cat, tuple(tags or ()))
        if not self.decks.get(key):
            pool = [s for s in self.sounds if s["cat"] == cat and set(tags or ()) <= set(s["tags"])] or \
                   [s for s in self.sounds if s["cat"] == cat]
            if not pool:
                f = ROOT / "sfx" / f"{LEGACY.get(cat, cat)}.wav"
                return {"id": f.stem, "file": f.relative_to(ROOT).as_posix(), "peak": 0.0, "legacy": True} if f.exists() else None
            self.rng.shuffle(pool)
            pool.sort(key=lambda s: self.recent.get(s["id"], RECENT_VIDEOS + 1))  # stable: the deck pops from the end
            if len(pool) > 1 and pool[-1]["id"] == self.last.get(key):  # no back-to-back repeat across reshuffles
                pool[0], pool[-1] = pool[-1], pool[0]
            self.decks[key] = pool
        deck = self.decks[key]
        # tagged picks (hit+soft, hit+big) deal from their own decks: still take the least-used card in this video
        i = min(range(len(deck)), key=lambda j: (self.used.get(deck[j]["id"], 0), -j))
        s = deck.pop(i)
        self.last[key] = s["id"]
        self.used[s["id"]] = self.used.get(s["id"], 0) + 1
        return s


def _read(path, cache={}):
    if path not in cache:
        x, sr = sf.read(ROOT / path, always_2d=True)
        if x.shape[1] == 1:
            x = np.repeat(x, 2, 1)
        if sr != SR:
            x = np.stack([np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x[:, c])
                          for c in range(2)], 1)
        cache[path] = x[:, :2]
    return cache[path]


def build_bus(events, total, out_wav, seed="", humanize=True, ledger=True):
    """Mix every event into one stereo stem. Event: {t, volume} + one of {file} (used as is), {id}, {cat[, tags]};
    optional d (cut to length), align: "peak" (default for library takes: the loudest moment lands on t) | "start".
    seed = the video's output name; with `ledger` its takes are logged and steered away from other videos' takes.
    Returns the events with the take each one got (+ "age" when a take was also in one of the last videos)."""
    recent = recent_takes(seed) if ledger else {}
    picker = Picker(seed, recent)
    by_id = {s["id"]: s for s in picker.sounds}
    rng = random.Random(f"{seed}/humanize")
    buf = np.zeros((int((total + 4) * SR), 2))
    placed = []
    for e in events:
        if e.get("file"):
            take = {"id": Path(e["file"]).stem, "file": e["file"], "peak": 0.0, "legacy": True}
        elif e.get("id"):
            take = by_id.get(e["id"])
            if not take:
                raise ValueError(f"sfx id '{e['id']}' not in the library (see `vw sfx list`)")
        else:
            take = picker.pick(e["cat"], e.get("tags"))
        if not take:
            print(f"  sfx: no sound for '{e.get('cat')}' (run `vw sfx synth`)")
            continue
        x = _read(take["file"])
        gain = e.get("volume", 0.6)
        rate = 1.0
        if humanize and not take.get("legacy") and e.get("humanize", True):
            rate = 2 ** (rng.uniform(-0.8, 0.8) / 12)  # +-0.8 semitone, +-1.5 dB: repeats never sound identical
            gain *= 10 ** (rng.uniform(-1.5, 1.5) / 20)
            if rate != 1.0:
                idx = np.arange(0, len(x) - 1, rate)
                x = np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(2)], 1)
        if e.get("d"):
            m = min(len(x), int(e["d"] * SR))
            x = x[:m].copy()
            fo = min(int(0.04 * SR), m)
            x[m - fo:] *= np.linspace(1, 0, fo)[:, None]
        lead = 0.0 if e.get("align", "peak" if not take.get("legacy") else "start") == "start" else take["peak"] / rate
        start = e["t"] - lead
        if start < 0:  # too close to the start: drop the head so the peak still lands on t
            x, start = x[int(-start * SR):], 0.0
        _place(buf, x * gain, start)
        placed.append({**{k: v for k, v in e.items() if k not in ("tags",)}, "take": take["id"],
                       **({"age": recent[take["id"]]} if take["id"] in recent else {})})
    if ledger:
        log_usage(seed, [p["take"] for p in placed if "/" in p["take"]])
    buf = buf[:int(total * SR)]
    pk = np.abs(buf).max() if len(buf) else 0
    if pk > 0.95:  # soft-limit pile-ups instead of clipping
        buf = np.tanh(buf / pk * 1.5) / np.tanh(1.5) * 0.95
    Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, buf.astype(np.float32), SR)
    return placed


def summary(placed):
    cats = {}
    for p in placed:
        c = p.get("cat") or "file"
        cats.setdefault(c, set()).add(p["take"])
    n = {c: sum(1 for p in placed if (p.get("cat") or "file") == c) for c in cats}
    shared = len({p["take"] for p in placed if "age" in p})
    return ", ".join(f"{c} x{n[c]} ({len(t)} take{'s' if len(t) > 1 else ''})" for c, t in sorted(cats.items())) + \
        f"; {shared} take{'s' if shared != 1 else ''} shared with the last {RECENT_VIDEOS} videos"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synth")
    s.add_argument("--n", type=float, default=1.0, help="scale the number of takes per category")
    i = sub.add_parser("import")
    i.add_argument("src", help="folder or .zip of audio files")
    i.add_argument("--source", required=True, help='pack name for the credits, e.g. "Kenney UI Audio"')
    i.add_argument("--license", default="CC0")
    i.add_argument("--cat", choices=list(CATS), help="put every file in this category (default: guess from names)")
    ls = sub.add_parser("list")
    ls.add_argument("cat", nargs="?")
    p = sub.add_parser("preview")
    p.add_argument("cat", choices=list(CATS))
    p.add_argument("--tags", nargs="*")
    p.add_argument("--out")
    a = ap.parse_args(argv)
    if a.cmd == "synth":
        synth(a.n)
    elif a.cmd == "import":
        import_pack(a.src, a.source, a.license, a.cat)
    elif a.cmd == "list":
        list_lib(a.cat)
    else:
        preview(a.cat, a.tags, a.out)


if __name__ == "__main__":
    main()
