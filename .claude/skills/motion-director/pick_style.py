"""Pick a visual style that is far from the last few videos, and log what was used.

  python pick_style.py suggest --brief "game scripts studio launch" [--fit games,tech] [--n 3]
  python pick_style.py card <style-id>                         # print one style card
  python pick_style.py log --project my-launch --style terminal-crt --palette 1 --faces vt323,jetbrains \
                           --transitions "ascii-resolve,degauss" --notes "..."
  python pick_style.py history

Scoring: distance on style axes (bg, type, texture, hue, dim, energy) to the last 4 logged videos,
with the most recent weighted highest; styles used in the last 5 videos are excluded; palette
variant and type faces rotate so even a reused style looks different.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(encoding="utf-8")
STYLES = json.loads((HERE / "styles.json").read_text(encoding="utf-8"))["styles"]
HIST = HERE / "history.json"
BY_ID = {s["id"]: s for s in STYLES}


def history():
    return json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []


def dist(a, b):
    A, B = a["axes"], b["axes"]
    d = sum(1.0 for k in ("bg", "type", "texture", "hue", "dim") if A[k] != B[k])
    d += abs(A["energy"] - B["energy"]) / 2
    return d


def suggest(brief, fit, n):
    h = history()
    recent = [BY_ID[x["style"]] for x in h[-4:] if x["style"] in BY_ID][::-1]
    banned = {x["style"] for x in h[-5:]}
    seed = int(hashlib.sha1((brief + str(len(h))).encode()).hexdigest(), 16)
    scored = []
    for i, s in enumerate(STYLES):
        if s["id"] in banned:
            continue
        novelty = sum(dist(s, r) * w for r, w in zip(recent, (1.0, 0.6, 0.35, 0.2))) if recent else 3.0
        relevance = sum(1 for f in fit if f and f.lower() in (s["best_for"] + " " + s["name"]).lower())
        jitter = ((seed >> (i % 60)) & 7) / 20  # deterministic tie-breaker per brief
        scored.append((novelty + 1.5 * relevance + jitter, s))
    scored.sort(key=lambda x: -x[0])
    for score, s in scored[:n]:
        used = sum(1 for x in h if x["style"] == s["id"])
        pal = used % len(s["palettes"])
        print(f"\n== {s['id']}  (score {score:.2f}, used {used}x -> palette #{pal})")
        print(f"   {s['name']}: {s['best_for']}")
        print(f"   palette: {' '.join(s['palettes'][pal])}")
        print(f"   faces:   {s['faces']}")
        print(f"   motion:  {s['motion']}")
    if h:
        last = h[-1]
        print(f"\nLast video: {last['project']} -> {last['style']} (transitions: {last.get('transitions', '')}). Do not reuse its signature moves.")


def card(sid):
    print(json.dumps(BY_ID[sid], indent=2, ensure_ascii=False))


def log(a):
    h = history()
    h.append({"project": a.project, "style": a.style, "palette": a.palette, "faces": a.faces,
              "transitions": a.transitions, "notes": a.notes, "date": time.strftime("%Y-%m-%d")})
    HIST.write_text(json.dumps(h, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"logged {a.project} -> {a.style}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suggest"); s.add_argument("--brief", default=""); s.add_argument("--fit", default=""); s.add_argument("--n", type=int, default=3)
    c = sub.add_parser("card"); c.add_argument("id")
    l = sub.add_parser("log")
    for k in ("project", "style"):
        l.add_argument(f"--{k}", required=True)
    l.add_argument("--palette", type=int, default=0); l.add_argument("--faces", default=""); l.add_argument("--transitions", default=""); l.add_argument("--notes", default="")
    sub.add_parser("history")
    a = ap.parse_args()
    if a.cmd == "suggest":
        suggest(a.brief, [f.strip() for f in a.fit.split(",")], a.n)
    elif a.cmd == "card":
        card(a.id)
    elif a.cmd == "log":
        log(a)
    else:
        for x in history():
            print(x["date"], x["project"], "->", x["style"], "|", x.get("transitions", ""))
