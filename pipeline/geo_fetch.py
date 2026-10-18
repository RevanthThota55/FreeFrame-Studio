"""One-time download of city road/water geometry from OpenStreetMap (Overpass API) for map animations.

  python geo_fetch.py --name hyderabad --bbox 17.20 78.18 17.62 78.72
Data © OpenStreetMap contributors (ODbL) — credit "© OpenStreetMap" on screen when used.
"""
import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

from common import MODELS

QUERY = """[out:json][timeout:120];
(
  way["highway"~"^(motorway|trunk|primary|secondary)$"]({s},{w},{n},{e});
  way["natural"="water"]["name"]({s},{w},{n},{e});
  relation["natural"="water"]["name"]({s},{w},{n},{e});
);
out geom;"""


def fetch(name, s, w, n, e):
    q = QUERY.format(s=s, w=w, n=n, e=e)
    req = urllib.request.Request("https://overpass-api.de/api/interpreter",
                                 data=urllib.parse.urlencode({"data": q}).encode(),
                                 headers={"User-Agent": "offline-video-workflow/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    out = MODELS / "geo" / f"{name}_osm.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data), encoding="utf-8")
    print(f"{len(data['elements'])} elements -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("S", "W", "N", "E"), required=True)
    a = ap.parse_args()
    fetch(a.name, *a.bbox)
