"""Mix + mux audio onto a muted Remotion render (voiceover, ducked music, SFX on beats, -14 LUFS).

  envs\\main\\Scripts\\python.exe motion\\mix.py --video work\\ad.mp4 --vo work\\vo.wav --music music\\bed.wav \\
      --sfx whoosh@4.05:0.55 pop@4.6:0.3 chime@14.25 --out output\\Ad.mp4

SFX are files in sfx/ (make them with pipeline/synth_music.py sfx); "name@seconds[:volume]".
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", required=True)
    ap.add_argument("--vo", help="voiceover; assumed already polished by pipeline/voice_polish.py")
    ap.add_argument("--vo-raw", action="store_true", help="VO is unprocessed: apply a basic clean-up chain here")
    ap.add_argument("--music")
    ap.add_argument("--music-volume", type=float, default=0.5)
    ap.add_argument("--sfx", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.video],
                               capture_output=True, text=True).stdout.strip())
    inputs, fc, mix = ["-i", a.video], [], []
    n = 1
    if a.vo:
        inputs += ["-i", a.vo]
        chain = ("highpass=f=80,equalizer=f=3500:t=q:w=1.2:g=2,acompressor=threshold=-20dB:ratio=3.5:attack=5:release=110:makeup=3,"
                 if a.vo_raw else "")
        fc.append(f"[{n}:a]aresample=48000:resampler=soxr,pan=stereo|c0=c0|c1=c0,{chain}loudnorm=I=-15:TP=-2[vo]")
        fc.append("[vo]asplit=2[vo1][vokey]")
        mix.append("[vo1]")
        n += 1
    if a.music:
        inputs += ["-i", a.music]
        fc.append(f"[{n}:a]aresample=48000,volume={a.music_volume}[mus]")
        if a.vo:
            fc.append("[mus][vokey]sidechaincompress=threshold=0.035:ratio=5:attack=12:release=300[musd]")
            mix.append("[musd]")
        else:
            mix.append("[mus]")
        n += 1
    elif a.vo:
        fc.append("[vokey]anullsink")
    for i, spec in enumerate(a.sfx):
        name, rest = spec.split("@")
        t, _, vol = rest.partition(":")
        inputs += ["-i", str(ROOT / "sfx" / f"{name}.wav")]
        ms = int(float(t) * 1000)
        fc.append(f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={vol or 0.5}[s{i}]")
        mix.append(f"[s{i}]")
        n += 1
    if not mix:
        sys.exit("nothing to mix: pass --vo, --music or --sfx")
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=longest:normalize=0,"
              f"loudnorm=I=-14:TP=-2:LRA=9,alimiter=limit=0.79:level=false,atrim=0:{dur}[aout]")
    cmd = (["ffmpeg", "-y", "-v", "error"] + inputs +
           ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]",
            "-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "18", "-b:v", "0",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart",
            "-t", str(dur), a.out])
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        sys.exit(p.stderr[-3000:])
    print("wrote", a.out)


if __name__ == "__main__":
    main()
