"""Compare small matched areas of two local SDR video exports. No editor or write access needed."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import numpy as np

def probe(path):
    if not Path(path).is_file():
        raise ValueError(f"Missing local video {path}")
    data=json.loads(subprocess.check_output([
        "ffprobe","-v","error","-select_streams","v:0","-show_entries",
        "stream=width,height,pix_fmt,color_space,color_transfer,color_primaries,color_range,avg_frame_rate,time_base:stream_side_data=rotation:packet=pts",
        "-of","json",str(Path(path).resolve())],timeout=45))
    stream=data["streams"][0]
    if any(v.get("rotation",0) for v in stream.get("side_data_list",[])):
        raise ValueError("Resolve orientation and crop before comparing")
    return stream,sorted(int(p["pts"]) for p in data["packets"])

def check_pair(a,b):
    for stream,pts in (a,b):
        if any(stream.get(k)!="bt709" for k in ("color_space","color_transfer","color_primaries")) or stream.get("color_range")!="tv":
            raise ValueError("Only video-range Rec.709 SDR pairs are supported. No automatic log or HDR interpretation.")
        if stream["pix_fmt"] not in ("yuv420p10le","yuv420p"):
            raise ValueError("Use standard 8 or 10 bit 4:2:0 SDR exports")
        fps=Fraction(stream["avg_frame_rate"])
        step=1/(fps*Fraction(stream["time_base"]))
        if not pts or pts[0] or any(abs(t-round(i*step))>0 for i,t in enumerate(pts)):
            raise ValueError("Require constant frame rate and zero start")
    if a!=b:
        raise ValueError("Presentation timestamps or stream properties differ. Verify the cut and use aligned exports.")
    return fps

def box(rect,grid,size):
    x0,y0,x1,y1=rect
    w,h=grid
    if not (0<=x0<x1<=w and 0<=y0<y1<=h and w*size[1]==h*size[0]):
        raise ValueError("Invalid rectangle or mismatched aspect ratio")
    r=tuple(round(v*size[j%2]/grid[j%2]) for j,v in enumerate(rect))
    if r[0]>=r[2] or r[1]>=r[3]:
        raise ValueError("Empty region")
    return r

def decode(path,k,fps,size,nvdec=False):
    w,h=size
    args=["ffmpeg","-nostdin","-v","error","-threads","2","-filter_threads","1"]
    if nvdec:
        args+=["-hwaccel","cuda"]
    args+=["-ss",f"{float(k/fps):.8f}","-noautorotate","-i",str(Path(path).resolve()),
           "-map","0:v:0","-an","-dn","-sn","-frames:v","1","-vf",
           "scale=in_color_matrix=bt709:in_range=tv:out_range=full:flags=accurate_rnd+full_chroma_int,format=rgb48le",
           "-threads","1","-f","rawvideo","pipe:1"]
    raw=subprocess.check_output(args,timeout=35)
    return np.frombuffer(raw,dtype="<u2").reshape(h,w,3)

def sample(frame,rect):
    x,y,X,Y=rect
    # Mean encoded RGB, in 8-bit-equivalent units for readability. No JPEG or browser conversion.
    return (frame[y:Y,x:X].mean((0,1))/257).round(3)

def compare(plan,nvdec=False):
    paths=[plan["a"],plan["b"]]
    a,b=map(probe,paths)
    fps=check_pair(a,b)
    size=[a[0]["width"],a[0]["height"]]
    rows=[]
    for point in plan["samples"]:
        k=point["frame"]
        if type(k) is not int or not 0<=k<len(a[1]):
            raise ValueError("Frame outside timeline")
        rects={name:box(points,plan["grid"],size) for name,points in point["boxes"].items()}
        if not rects:
            raise ValueError("No sample regions")
        values=[]
        for path in paths:
            pic=decode(path,k,fps,size,nvdec)
            values.append({name:sample(pic,rc) for name,rc in rects.items()})
            del pic
        for name,rect in rects.items():
            one,two=[v[name] for v in values]
            r,g,bv=two-one
            rows.append(dict(frame=k,seconds=round(float(k/fps),3),role=point.get("role",""),region=name,rect=rect,
                             a=one.tolist(),b=two.tolist(),delta_G_minus_B=round(float(g-bv),2),
                             delta_G_minus_R=round(float(g-r),2)))
    if not rows:
        raise ValueError("Empty comparison")
    return dict(stream=a[0],matched_timestamps=len(a[1]),question=plan.get("question",""),
                units="mean encoded RGB on 0 to 255 scale, deltas are B version minus A version",rows=rows)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan",type=Path)
    cli.add_argument("--nvdec",action="store_true",help="Use the NVIDIA hardware video decoder")
    opt=cli.parse_args()
    print(json.dumps(compare(json.loads(opt.plan.read_text(encoding="utf-8-sig")),opt.nvdec),indent=2))
