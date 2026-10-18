"""Refresh the prompt-motion.com reference index (titles, tags, links) + preview frames into work/_refs (gitignored)."""
import json, re, sys, urllib.request, concurrent.futures as cf, os
from pathlib import Path
UA={"User-Agent":"Mozilla/5.0"}
get=lambda u: urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30).read()
home=get("https://prompt-motion.com/").decode("utf-8","replace")
slugs=sorted(set(re.findall(r'href="(/[a-z0-9_-]+-[0-9a-f]{6})"',home)))
TAGS=['Product UI','Phone','Charts','Diagrams','Kinetic type','Shapes','Particles','Characters','Photos','Music','Code']
def one(s):
    h=get("https://prompt-motion.com"+s).decode("utf-8","replace")
    m=re.search(r'<script type="application/ld\+json">(.*?)</script>',h,re.S)
    ld=json.loads(m.group(1)) if m else {}
    tags=[t for t in TAGS if f">{t}<" in h]
    return {"url":"https://prompt-motion.com"+s,"title":ld.get("name"),"author":(ld.get("creator") or {}).get("name"),
            "size":f'{ld.get("width")}x{ld.get("height")}',"date":ld.get("uploadDate"),"tags":tags,
            "poster":(ld.get("thumbnailUrl") or [None])[0],"video":ld.get("contentUrl")}
with cf.ThreadPoolExecutor(10) as ex: items=list(ex.map(one,slugs))
OUT = Path(__file__).resolve().parents[3] / "work" / "_refs" / "prompt-motion"
os.makedirs(OUT / "posters", exist_ok=True)
def dl(it):
    i,x=it
    if x["poster"]:
        open(OUT / "posters" / f"{i:03d}.webp","wb").write(get(x["poster"]))
with cf.ThreadPoolExecutor(10) as ex: list(ex.map(dl,enumerate(items)))
json.dump(items,open(Path(__file__).with_name("prompt-motion-index.json"),"w",encoding="utf-8"),indent=1,ensure_ascii=False)
print(len(items),"items", sum(1 for f in os.listdir("posters")),"posters")
