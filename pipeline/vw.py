"""One entry point for the offline video workflow.

  vw prep   <video> --lang en|hi|te      transcribe + face-track + first-cut plans (reel & youtube)
  vw auto   <video> --lang .. --format reel|youtube   prep + render the automatic cut in one go
  vw render <edit.json>                   render a plan to output/
  vw qa     <edit.json | video.mp4>       delivery check: format, loudness, cuts, dead air, SFX sync, frame sheet
  vw voice  enroll|say ...                cloned voice (see voice.py -h)
  vw ref    <url> [<url> ...] [--style n]  download reference reels/videos into reference/ (yt-dlp)
  vw style  [name]                        list named editing styles, or show one
  vw sfx    synth|import|list|preview      sound-effects library (see sfx.py -h)
  vw studio [--port 7878]                 FreeFrame Studio dashboard in your browser
  vw library scan|search|show|note|status  private visual library and original time ranges
  vw cinema cues|render ...               music cues or a portrait timeline export
  vw cinema render ... --independent-cuts   prepare for later exact shot replacements
  vw director scan|plan|review|compare|vote|history|undo   private creative direction and feedback
  vw film --help          compare directions and produce a checked Studio film
  vw opener --help        prepare, lock, decide, publish or review a private opening trial
  vw blood                run the optional frame timing and colour tests
  vw blood compare|bench  check a revision or benchmark the picture comparison
  vw blood freeze|revise|rebench  capture an approved plan or rebuild only changed groups
  vw blood revise ... --exact --allow START END   replace whole shots and check every protected frame
  vw blood prepare|prepbench  prepare a camera shot or compare four preparation paths
  vw gpu prepare|bench    try NVIDIA decoding with OpenCV or compare against CPU decoding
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
    if len(sys.argv) > 1 and sys.argv[1] == "opener":
        import opener_trial
        return opener_trial.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "gpu":
        import gpu_prepare
        return gpu_prepare.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "blood":
        import blood_check
        return blood_check.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "film":
        import director_production
        return director_production.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "director":
        import director
        director.main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "cinema":
        import cinema
        cinema.main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "library":
        import footage
        footage.main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "studio":
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "studio"))
        sys.argv = sys.argv[1:]
        import server
        server.main()
        return
    if len(sys.argv) > 1 and sys.argv[1] == "ref":
        import ref
        ref.main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "style":
        import ref
        ref.style_main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "qa":
        import qa
        qa.main(sys.argv[2:])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "sfx":
        import sfx
        sfx.main(sys.argv[2:])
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
