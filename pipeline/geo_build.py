"""Turn India / Telangana / Hyderabad geodata into compact, pre-projected SVG paths for Remotion.

Projection: x = (lon - LON0) * cos(LAT0) * K,  y = -(lat - LAT0) * K   (K px per degree at zoom 1).
Output: motion/src/<brand>/geo.json  {india, states, telangana, tsDistricts, hydDistrict, roads{...}, lakes, points}
"""
import json
import math
import sys
from pathlib import Path

from shapely.geometry import LineString, MultiPolygon, Polygon, shape
from shapely.ops import unary_union

from common import MODELS, ROOT

LON0, LAT0, K = 80.0, 22.0, 34.0
COS = math.cos(math.radians(LAT0))


def proj(lon, lat):
    return (lon - LON0) * COS * K, -(lat - LAT0) * K


def ring_path(coords, nd):
    pts = [proj(x, y) for x, y in coords]
    return "M" + "L".join(f"{x:.{nd}f} {y:.{nd}f}" for x, y in pts) + "Z"


def poly_path(geom, nd=2):
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    out = []
    for p in polys:
        if p.area < 1e-5:
            continue
        out.append(ring_path(p.exterior.coords, nd))
        for r in p.interiors:
            if Polygon(r).area > 1e-4:
                out.append(ring_path(r.coords, nd))
    return "".join(out)


def line_path(coords, nd=3):
    pts = [proj(x, y) for x, y in coords]
    return "M" + "L".join(f"{x:.{nd}f} {y:.{nd}f}" for x, y in pts)


def main(out_dir):
    geo = MODELS / "geo"
    india = json.load(open(geo / "india.geojson", encoding="utf-8"))["features"]
    ts = json.load(open(geo / "telangana.geojson", encoding="utf-8"))["features"]

    by_state = {}
    for f in india:
        by_state.setdefault(f["properties"]["st_nm"], []).append(shape(f["geometry"]).buffer(0))
    states = {k: unary_union(v) for k, v in by_state.items()}
    country = unary_union(list(states.values())).buffer(0.02).buffer(-0.02)
    ts_geoms = [shape(f["geometry"]).buffer(0) for f in ts]
    telangana = unary_union(ts_geoms)
    hyd = next(shape(f["geometry"]) for f in ts if f["properties"]["district"].lower().startswith("hyderabad"))

    data = {
        "proj": {"lon0": LON0, "lat0": LAT0, "k": K, "cos": COS},
        "india": poly_path(country.simplify(0.02), 1),
        "states": [poly_path(g.simplify(0.03), 1) for n, g in states.items() if n.lower() not in ("telangana", "andhra pradesh")]
                  + [poly_path(states[n].simplify(0.03), 1) for n in states if n.lower() == "andhra pradesh"],
        "telangana": poly_path(telangana.simplify(0.004), 2),
        "tsDistricts": [poly_path(g.simplify(0.006), 2) for g in ts_geoms],
        "hydDistrict": poly_path(hyd.simplify(0.0008), 3),
    }

    osm = json.load(open(geo / "hyderabad_osm.json", encoding="utf-8"))["elements"]
    roads = {"orr": [], "major": [], "primary": [], "secondary": []}
    lakes = []
    for el in osm:
        tags = el.get("tags", {})
        if el["type"] == "way" and "highway" in tags and "geometry" in el:
            coords = [(p["lon"], p["lat"]) for p in el["geometry"]]
            if len(coords) < 2:
                continue
            ls = LineString(coords).simplify(0.00025)
            name = tags.get("name", "") + tags.get("ref", "")
            cls = ("orr" if "Outer Ring" in name or "ORR" in name else
                   "major" if tags["highway"] in ("motorway", "trunk") else tags["highway"])
            roads.setdefault(cls, []).append(line_path(ls.coords))
        elif tags.get("natural") == "water":
            rings = []
            if el["type"] == "way" and "geometry" in el:
                rings = [[(p["lon"], p["lat"]) for p in el["geometry"]]]
            elif el["type"] == "relation":
                rings = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in el.get("members", [])
                         if m.get("role") == "outer" and "geometry" in m]
            for r in rings:
                if len(r) > 3:
                    pg = Polygon(r)
                    if pg.is_valid and pg.area > 2e-6:
                        lakes.append({"name": tags.get("name", ""), "area": pg.area,
                                      "d": ring_path(pg.simplify(0.0002).exterior.coords, 3)})
    lakes.sort(key=lambda l: -l["area"])
    data["roads"] = {k: "".join(v) for k, v in roads.items()}
    data["lakes"] = [l["d"] for l in lakes[:40]]

    pts = {
        "Delhi": (77.21, 28.61), "Mumbai": (72.88, 19.07), "Bengaluru": (77.59, 12.97), "Chennai": (80.27, 13.08),
        "Kolkata": (88.36, 22.57), "Ahmedabad": (72.57, 23.02), "Pune": (73.86, 18.52), "Jaipur": (75.79, 26.91),
        "Lucknow": (80.95, 26.85), "Bhopal": (77.41, 23.26), "Guwahati": (91.74, 26.14), "Kochi": (76.27, 9.93),
        "Hyderabad": (78.4867, 17.385), "Charminar": (78.4747, 17.3616), "HITEC City": (78.3772, 17.4435),
        "Hussain Sagar": (78.4738, 17.4239), "Secunderabad": (78.4983, 17.4399), "Gachibowli": (78.3489, 17.4401),
        "Airport": (78.4294, 17.2403), "Warangal": (79.5941, 17.9689), "Karimnagar": (79.1288, 18.4386),
        "Nizamabad": (78.0941, 18.6725), "Khammam": (80.1514, 17.2473),
    }
    data["points"] = {k: [round(c, 3) for c in proj(*v)] for k, v in pts.items()}
    bb = lambda g: [round(c, 2) for c in (*proj(g.bounds[0], g.bounds[3]), *proj(g.bounds[2], g.bounds[1]))]
    data["bbox"] = {"india": bb(country), "telangana": bb(telangana), "hyderabad": bb(hyd)}

    out = Path(out_dir) / "geo.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.2f} MB); roads:",
          {k: len(v) for k, v in roads.items()}, "lakes:", len(data["lakes"]), "bbox:", data["bbox"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "motion" / "src" / "maps")
