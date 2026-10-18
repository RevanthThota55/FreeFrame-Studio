"""Original, royalty-free music beds and SFX, synthesised offline with numpy.

Everything here is generated from scratch, so it is safe for ads and monetised videos
(no samples, no licences, no attribution).

  python synth_music.py bed  --bpm 112 --dur 21.6 --out music/bed.wav [--mood bright|chill|dark]
  python synth_music.py sfx  --outdir sfx
"""
import argparse
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
rng = np.random.default_rng(7)


def env(n, a=0.005, d=0.2, s=0.0, r=0.05, hold=None):
    """Simple ADSR envelope of n samples."""
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    hold_n = max(n - a_n - d_n - r_n, 0) if hold is None else int(hold * SR)
    e = np.concatenate([np.linspace(0, 1, a_n, endpoint=False), np.linspace(1, s, d_n, endpoint=False),
                        np.full(hold_n, s), np.linspace(s, 0, r_n)])
    return np.pad(e, (0, max(n - len(e), 0)))[:n]


def lowpass(x, cutoff):
    # one-pole low-pass, cheap and smooth
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def saw(freq, n, detune=0.0):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for d in (-detune, 0.0, detune) if detune else (0.0,):
        out += 2 * ((t * freq * (1 + d)) % 1) - 1
    return out / (3 if detune else 1)


def kick(n=int(0.45 * SR)):
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    click = rng.standard_normal(n) * np.exp(-t * 400) * 0.25
    return np.tanh((body + click) * 1.8) * 0.9


def clap(n=int(0.3 * SR)):
    t = np.arange(n) / SR
    noise = highpass(rng.standard_normal(n), 900)
    e = sum(np.exp(-np.maximum(t - o, 0) * 60) * (t >= o) for o in (0, 0.011, 0.022)) / 3
    return noise * (e + np.exp(-t * 18) * 0.3) * 0.5


def hat(n=int(0.06 * SR), open_=False):
    n = int((0.25 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    return highpass(rng.standard_normal(n), 7000) * np.exp(-t * (14 if open_ else 70)) * 0.35


def note_freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


CHORDS = {  # roots + triad (midi) for a 4-bar loop
    "bright": [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [55, 60, 64]), (55, [55, 59, 62])],  # Am F C G
    "chill": [(50, [53, 57, 60]), (55, [55, 59, 62]), (48, [52, 55, 59]), (57, [57, 60, 64])],
    "dark": [(45, [57, 60, 64]), (41, [53, 57, 60]), (43, [55, 58, 62]), (40, [52, 55, 59])],
}


def place(buf, clip, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(clip))
    buf[i:j] += clip[: j - i]


def bed(bpm=112, dur=21.6, mood="bright", intro_bars=1, outro_hit=None):
    n = int(dur * SR)
    beat = 60 / bpm
    bar = beat * 4
    drums, bass, keys, pad = (np.zeros(n) for _ in range(4))
    K, C, H, HO = kick(), clap(), hat(), hat(open_=True)
    chords = CHORDS[mood]
    nbars = int(np.ceil(dur / bar))
    for b in range(nbars):
        t0 = b * bar
        root, triad = chords[b % 4]
        full = b >= intro_bars
        for q in range(4):
            tq = t0 + q * beat
            if full:
                place(drums, K, tq)
                if q in (1, 3):
                    place(drums, C, tq)
            for e in range(2):
                place(drums, H * (0.9 if e else 0.6), tq + e * beat / 2)
            if full and q == 3:
                place(drums, HO * 0.5, tq + beat / 2)
        # bass: syncopated 8ths on the root
        if full:
            for e in (0, 1.5, 2, 3, 3.5):
                ln = int(beat * 0.45 * SR)
                s = saw(note_freq(root - 12), ln) * env(ln, 0.003, 0.15, 0.5, 0.05)
                place(bass, lowpass(s, 380) * 0.55, t0 + e * beat)
        # plucky arpeggio in 16ths
        pattern = [0, 1, 2, 1, 2, 0, 1, 2]
        for k in range(16):
            m = triad[pattern[k % 8]] + (12 if k % 8 >= 4 else 0)
            ln = int(beat * 0.5 * SR)
            s = (np.sign(np.sin(2 * np.pi * note_freq(m) * np.arange(ln) / SR)) * 0.4 + saw(note_freq(m), ln) * 0.6)
            s = lowpass(s * env(ln, 0.002, 0.12, 0.0, 0.02), 2600 if full else 1400) * 0.16
            place(keys, s, t0 + k * beat / 4)
        # pad chord for the whole bar
        ln = int(bar * SR)
        p = sum(saw(note_freq(m), ln, detune=0.004) for m in triad)
        place(pad, lowpass(p * env(ln, 0.25, 0.3, 0.7, 0.4), 900) * 0.07, t0)
    # sidechain-style pump on pad/keys from the kick grid
    t = np.arange(n) / SR
    phase = (t % beat) / beat
    pump = np.clip(0.35 + phase * 2.2, 0, 1)
    pump[t < intro_bars * bar] = 1.0
    mix = drums * 0.9 + bass + (keys + pad) * pump
    if outro_hit is not None:  # final impact + let it ring
        hit = np.zeros(n)
        place(hit, kick() * 1.2, outro_hit)
        ln = int(2.0 * SR)
        root, triad = chords[0]
        ch = sum(saw(note_freq(m), ln, detune=0.006) for m in triad + [root])
        place(hit, lowpass(ch * env(ln, 0.005, 1.6, 0.0, 0.3), 1800) * 0.12, outro_hit)
        cut = int(outro_hit * SR)
        mix[cut:] *= np.linspace(1, 0.15, n - cut)
        mix += hit
    mix = np.tanh(mix * 1.1)
    mix *= env(n, 0.02, 0.0, 1.0, 1.2, hold=dur - 1.3)
    stereo = np.stack([mix, np.roll(mix, int(0.0007 * SR))], axis=1)  # slight width
    return stereo / (np.abs(stereo).max() + 1e-9) * 0.9


def sub808(freq, n, glide_from=None):
    t = np.arange(n) / SR
    f = np.full(n, freq) if glide_from is None else freq + (glide_from - freq) * np.exp(-t * 18)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return np.tanh(s * 2.2) * np.exp(-t * 2.2) * env(n, 0.003, 0.05, 1.0, 0.06)


def snare(n=int(0.28 * SR)):
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5
    noise = highpass(rng.standard_normal(n), 1500) * np.exp(-t * 22)
    return (tone + noise) * 0.55


def impact(dur=2.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * np.cumsum(30 + 90 * np.exp(-t * 9)) / SR) * np.exp(-t * 1.6)
    crack = lowpass(rng.standard_normal(n), 3500) * np.exp(-t * 7) * 0.5
    return np.tanh((boom + crack) * 1.6) * 0.9


def modern(dur, bpm=124, drops=(), breaks=(), end_hit=None, mood="bright"):
    """Modern ad bed: intro pad/hats, drops with 808 + claps + trap hats, breakdowns with risers.

    drops: times (s) where the full beat (re)starts with an impact.
    breaks: (start, end) ranges where drums drop out and a riser builds to `end`.
    """
    n = int(dur * SR)
    beat = 60 / bpm
    bar = beat * 4
    drums, bass, keys, pad, fx = (np.zeros(n) for _ in range(5))
    K, C, SN, H, HO = kick(), clap(), snare(), hat(), hat(open_=True)
    chords = CHORDS[mood]
    first_drop = drops[0] if drops else 0.0
    in_break = lambda tt: any(a <= tt < b for a, b in breaks)
    full = lambda tt: tt >= first_drop and not in_break(tt) and (end_hit is None or tt < end_hit)
    step = beat / 4
    k = 0
    while k * step < dur:
        tt = k * step
        s16 = k % 16
        if full(tt):
            if s16 in (0, 6, 10):                        # syncopated kick
                place(drums, K, tt)
            if s16 in (4, 12):
                place(drums, C * 0.9, tt)
                place(drums, SN * 0.5, tt)
            vel = 0.5 if s16 % 2 else 0.8
            place(drums, H * vel, tt)
            if s16 in (14, 15) and (k // 16) % 2 == 1:   # trap hat roll at the end of every 2nd bar
                place(drums, H * 0.6, tt + step / 3)
                place(drums, H * 0.5, tt + 2 * step / 3)
        elif tt < first_drop or in_break(tt):
            if s16 % 4 == 2:
                place(drums, H * 0.35, tt)                # intro/breakdown: offbeat hats only
        k += 1
    for b in range(int(np.ceil(dur / bar))):
        t0 = b * bar
        root, triad = chords[b % 4]
        # 808 notes: root on 1, octave glide on the "and" of 3
        for e, glide in ((0, None), (2.5, root + 12)):
            tt = t0 + e * beat
            if full(tt):
                ln = int((beat * (2.4 if e == 0 else 1.4)) * SR)
                place(bass, sub808(note_freq(root - 24), ln, None if glide is None else note_freq(glide - 24)) * 0.55, tt)
        # chord stabs on the off-beats (sidechained later), pluck hook in 8ths
        for e in (0.5, 1.5, 2.75, 3.5):
            tt = t0 + e * beat
            ln = int(beat * 0.35 * SR)
            st = sum(saw(note_freq(m + 12), ln, detune=0.006) for m in triad) * env(ln, 0.002, 0.18, 0.0, 0.03)
            place(keys, lowpass(st, 3200 if full(tt) else 1200) * 0.1, tt)
        hook = [triad[0] + 24, triad[2] + 12, triad[1] + 24, triad[2] + 12, triad[0] + 24, triad[1] + 12, triad[2] + 12, triad[1] + 24]
        for i, m in enumerate(hook):
            tt = t0 + i * beat / 2
            if full(tt) and i not in (3, 7):
                ln = int(beat * 0.4 * SR)
                pl = np.sin(2 * np.pi * note_freq(m) * np.arange(ln) / SR) * env(ln, 0.001, 0.2, 0.0, 0.02)
                place(keys, pl * 0.11, tt)
        ln = int(bar * SR)
        p = sum(saw(note_freq(m), ln, detune=0.005) for m in triad)
        place(pad, lowpass(p * env(ln, 0.3, 0.3, 0.75, 0.4), 700 if full(t0) else 1100) * 0.08, t0)
    # risers into each break end, impacts on drops / end hit
    for a, b2 in breaks:
        r = riser(max(b2 - a, 0.6))
        place(fx, r[:, 0] * 1.4, b2 - len(r) / SR)
    for d in list(drops) + ([end_hit] if end_hit else []):
        place(fx, impact() * 0.8, d)
    t = np.arange(n) / SR
    phase = (t % beat) / beat
    pump = np.where([full(x) for x in t[:: SR // 100]], 1, 0).repeat(SR // 100)[:n]
    pump = np.pad(pump, (0, n - len(pump)))
    duck = 1 - pump * (1 - np.clip(0.3 + phase * 2.6, 0, 1))
    mix = drums * 0.85 + bass + (keys + pad) * duck + fx
    if end_hit is not None:
        cut = int(end_hit * SR)
        root, triad = chords[0]
        ln = n - cut
        ch = sum(saw(note_freq(m), ln, detune=0.006) for m in triad + [root - 12])
        mix[cut:] = mix[cut:] * 0.25 + lowpass(ch * env(ln, 0.01, 0.6, 0.35, 1.0), 1400) * 0.1
    mix = np.tanh(mix * 1.15)
    mix *= env(n, 0.05, 0.0, 1.0, 1.0, hold=dur - 1.1)
    stereo = np.stack([mix, np.roll(mix, int(0.0006 * SR))], axis=1)
    return stereo / (np.abs(stereo).max() + 1e-9) * 0.9


def whoosh(dur=0.55):
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    sweep = np.zeros(n)
    acc, cut = 0.0, 300 + 5200 * np.sin(np.pi * t / dur) ** 2
    for i in range(n):  # time-varying low-pass sweep
        a = np.exp(-2 * np.pi * cut[i] / SR)
        acc = (1 - a) * noise[i] + a * acc
        sweep[i] = acc
    out = sweep * np.sin(np.pi * t / dur) ** 1.5
    return np.stack([out * np.linspace(1.2, 0.6, n), out * np.linspace(0.6, 1.2, n)], 1) * 0.9 / np.abs(out).max()


def pop(freq=900):
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * np.cumsum(freq * (1 + 1.2 * np.exp(-t * 60))) / SR) * np.exp(-t * 38)
    return np.stack([s, s], 1) * 0.8


def chime():
    n = int(1.4 * SR)
    t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) * a for f, d, a in
            ((1318.5, 3.0, 0.5), (1975.5, 4.0, 0.3), (2637, 6.0, 0.18), (659.3, 2.5, 0.35)))
    return np.stack([s, s], 1) * 0.7


def riser(dur=1.2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = highpass(rng.standard_normal(n), 2000) * (t / dur) ** 2 * 0.4
    s += np.sin(2 * np.pi * np.cumsum(200 + 1400 * (t / dur) ** 2) / SR) * (t / dur) ** 2 * 0.25
    return np.stack([s, s], 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bed")
    b.add_argument("--bpm", type=float, default=112)
    b.add_argument("--dur", type=float, required=True)
    b.add_argument("--mood", default="bright", choices=list(CHORDS))
    b.add_argument("--outro-hit", type=float, help="seconds: big final hit (e.g. at the CTA)")
    b.add_argument("--out", required=True)
    m = sub.add_parser("modern")
    m.add_argument("--bpm", type=float, default=124)
    m.add_argument("--dur", type=float, required=True)
    m.add_argument("--drops", type=float, nargs="*", default=[])
    m.add_argument("--breaks", type=float, nargs="*", default=[], help="pairs: start end start end ...")
    m.add_argument("--end-hit", type=float)
    m.add_argument("--mood", default="bright", choices=list(CHORDS))
    m.add_argument("--out", required=True)
    s = sub.add_parser("sfx")
    s.add_argument("--outdir", default="sfx")
    a = ap.parse_args()
    if a.cmd == "modern":
        br = list(zip(a.breaks[::2], a.breaks[1::2]))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        sf.write(a.out, modern(a.dur, a.bpm, a.drops, br, a.end_hit, a.mood), SR)
        print("wrote", a.out)
    elif a.cmd == "bed":
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        sf.write(a.out, bed(a.bpm, a.dur, a.mood, outro_hit=a.outro_hit), SR)
        print("wrote", a.out)
    else:
        d = Path(a.outdir)
        d.mkdir(parents=True, exist_ok=True)
        for name, clip in {"whoosh": whoosh(), "pop": pop(), "pop_low": pop(520), "chime": chime(), "riser": riser()}.items():
            sf.write(d / f"{name}.wav", clip, SR)
            print("wrote", d / f"{name}.wav")
