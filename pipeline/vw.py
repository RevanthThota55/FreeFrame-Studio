"""One entry point for the offline video workflow.

  vw prep   <video> --lang en|hi|te      transcribe + face-track + first-cut plans (reel & youtube)
  vw auto   <video> --lang .. --format reel|youtube   prep + render the automatic cut in one go
  vw render <edit.json>                   render a plan to output/
  vw voice  enroll|say ...                cloned voice (see voice.py -h)
  vw studio [--port 7878]                 FreeFrame Studio dashboard in your browser
"""
import argparse
import sys
from pathlib import Path

from autoedit import make_plan
from common import job_dir, probe
from reframe import track_faces
from render import render
from transcribe import transcribe


def prep(video, lang, prompt=None):
    info = probe(video)
    print(f"Source: {info['width']}x{info['height']} @ {info['fps']:.2f}fps, {info['duration']:.1f}s")
    transcribe(video, lang, prompt=prompt)
    track_faces(video)
    plans = [make_plan(video, "reel"), make_plan(video, "youtube")]
    jd = job_dir(video)
    print(f"\nReady for editing. Transcript: {jd / 'transcript.md'}\nPlans: " + ", ".join(p.name for p in plans))
    return plans


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "studio":
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "studio"))
        sys.argv = sys.argv[1:]
        import server
        server.main()
        return
    if len(sys.argv) > 1 and sys.argv[1] == "voice":
        import runpy
        script = Path(__file__).with_name("voice.py")
        sys.argv = [str(script)] + sys.argv[2:]
        runpy.run_path(str(script), run_name="__main__")
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("video")
    p.add_argument("--lang", required=True, choices=["en", "hi", "te"])
    p.add_argument("--prompt", help="names/jargon to help spelling")
    q = sub.add_parser("auto")
    q.add_argument("video")
    q.add_argument("--lang", required=True, choices=["en", "hi", "te"])
    q.add_argument("--format", default="reel", choices=["reel", "youtube", "square"])
    q.add_argument("--style")
    r = sub.add_parser("render")
    r.add_argument("plan")
    a = ap.parse_args()
    if a.cmd == "prep":
        prep(a.video, a.lang, a.prompt)
    elif a.cmd == "auto":
        if not (job_dir(a.video) / "transcript.json").exists():
            transcribe(a.video, a.lang)
        render(make_plan(a.video, a.format, style=a.style))
    elif a.cmd == "render":
        render(a.plan)


if __name__ == "__main__":
    main()
