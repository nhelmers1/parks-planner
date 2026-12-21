"""Turn the raw downloads in data/raw/ into the files the app reads.

Outputs:
  data/parks.json          one record per park: fields, summary, tags, key locations
  data/boundaries.geojson  park outlines, keyed by park id
  data/review/tags_review.csv  tag scores for a person to check

Which parks are included: every NPS Data API park whose code matches an
official boundary in the NPS Land Resources Division layer, plus a few
official units listed in EXTRA_UNITS that have no boundary yet. Sub-units
with their own boundary (Lake Chelan inside North Cascades, for example)
are folded into their parent park.
"""
import csv
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regions import regions_for  # noqa: E402
from categories import as_json as categories_json, slug, sub_id  # noqa: E402
from tags import TAGS, score_park, score_subs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT_PARKS = ROOT / "data" / "parks.json"
OUT_BOUNDS = ROOT / "data" / "boundaries.geojson"
OUT_PHOTOS = ROOT / "data" / "photos.json"
OUT_REVIEW = ROOT / "data" / "review" / "tags_review.csv"
OVERRIDES = ROOT / "data" / "tag_overrides.json"
SUB_OVERRIDES = ROOT / "data" / "sub_overrides.json"
# Hand fixes to single sub-categories of automatically scored parks (other subs stay automatic).
SUB_PATCHES = ROOT / "data" / "sub_patches.json"

# API park code -> boundary unit codes, where the two sources disagree.
BOUNDARY_ALIASES = {
    "mamc": ["MABE"], "thje": ["JEFM"], "obed": ["OBRI"], "seki": ["SEQU", "KICA"],
    "valr": ["PERL"], "nama": ["MALL"], "nace": ["NACA"],
    # sub-units with their own boundary, folded into the parent park
    "grte": ["JODR"], "timu": ["FOCA"], "crmo": ["CRMP"], "noca": ["LACH", "ROLA"],
    "sacn": ["LOSA"], "dewa": ["DELA"],
}
# Official units with no boundary in the layer yet.
EXTRA_UNITS = {"colt", "para"}
# Official units in the boundary layer with no NPS Data API record.
BOUNDARY_ONLY_UNITS = {"RRBH"}

TYPE_GROUPS = [
    ("National Park", r"^National (and State )?Parks?( (&|and) Preserve)?$"),
    ("Trail", r"Trail"),
    ("Parkway", r"Parkway"),
    ("Battlefield or Military", r"Battlefield|Military"),
    ("Memorial", r"Memorial"),
    ("Historic Site or Park", r"Histor"),
    ("National Monument", r"Monument"),
    ("Seashore or Lakeshore", r"Seashore|Lakeshore"),
    ("River", r"River|Riverway"),
    ("Recreation Area", r"Recreation Area"),
    ("Preserve or Reserve", r"Preserve|Reserve"),
]

PLACE_KINDS = [
    ("Entrance", r"\bentrance\b|entrance station", 90),
    ("Visitor center", r"visitor (center|contact)|information center", 85),
    ("Trailhead", r"trailhead", 60),
    ("Viewpoint", r"overlook|viewpoint|vista|scenic view|point\b", 50),
    ("Highlight", r"\bfalls\b|waterfall|geyser|\barch\b|summit|peak|canyon|cave|beach|lake\b|grove|dunes?", 45),
    ("Campground", r"campground", 40),
    ("Historic site", r"histor|\bhouse\b|\bfort\b|battlefield|monument", 30),
]
MAX_LOCATIONS = 15


def to_float(value):
    try:
        f = float(value)
        return None if math.isnan(f) else round(f, 5)
    except (TypeError, ValueError):
        return None


def load(name):
    return json.loads((RAW / name).read_text())


def clean_text(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s).strip()


def short_summary(desc: str, limit: int = 320) -> str:
    desc = clean_text(desc)
    if len(desc) <= limit:
        return desc
    sentences = re.split(r"(?<=[.!?])\s+", desc)
    out = ""
    for s in sentences:
        if len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    return out or desc[:limit].rsplit(" ", 1)[0] + "…"


def singular(unit_type: str) -> str:
    t = unit_type or ""
    if t in ("Other Designations", "National Trails System", "Affiliated Areas"):
        return ""
    return re.sub(r"(Park|Site|Monument|Memorial|Preserve|Area|Battlefield|Seashore|Lakeshore|River|Trail|"
                  r"Reserve|Parkway)s\b", r"\1", t).replace("Rivers", "River")


def designation_for(park: dict, bnd_types: list, known: list) -> str:
    d = (park.get("designation") or "").strip()
    if d and not d.lower().startswith("part of"):
        return d
    name = park.get("fullName", "")
    for k in known:
        if name.endswith(k):
            return k
    for t in bnd_types:
        s = singular(t)
        if s:
            return s
    return "Other"


def type_group(designation: str) -> str:
    for group, pattern in TYPE_GROUPS:
        if re.search(pattern, designation, re.I):
            return group
    return "Other"


def merge_geometries(geoms: list) -> dict:
    polys = []
    for g in geoms:
        if not g:
            continue
        if g["type"] == "Polygon":
            polys.append(g["coordinates"])
        elif g["type"] == "MultiPolygon":
            polys.extend(g["coordinates"])
    if not polys:
        return None
    return {"type": "MultiPolygon", "coordinates": polys}


def bbox(geom: dict):
    xs, ys = [], []
    for poly in geom["coordinates"]:
        for ring in poly:
            for x, y in ring:
                xs.append(x)
                ys.append(y)
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


def place_kind(title: str, tags: list):
    hay = " ".join([title] + tags)
    for kind, pattern, weight in PLACE_KINDS:
        if re.search(pattern, hay, re.I):
            return kind, weight
    return "Point of interest", 10


def close(a, b, meters=200):
    dlat = (a["lat"] - b["lat"]) * 111_000
    dlon = (a["lon"] - b["lon"]) * 111_000 * math.cos(math.radians(a["lat"]))
    return dlat * dlat + dlon * dlon < meters * meters


def key_locations(code: str, vcs: list, places: list) -> list:
    cands = []
    for v in vcs:
        lat, lon = to_float(v.get("latitude")), to_float(v.get("longitude"))
        if lat is None or lon is None:
            continue
        cands.append({"name": clean_text(v["name"]), "kind": "Visitor center", "lat": lat, "lon": lon, "_w": 100})
    for p in places:
        lat, lon = to_float(p.get("latitude")), to_float(p.get("longitude"))
        if lat is None or lon is None or p.get("isOpenToPublic") == "0":
            continue
        title = clean_text(p.get("title"))
        if re.search(r"toilet|restroom|parking lot|vault|bear aware|picnic", title, re.I):
            continue
        kind, w = place_kind(title, p.get("tags") or [])
        cands.append({"name": title, "kind": kind, "lat": lat, "lon": lon, "_w": w})
    cands.sort(key=lambda c: (-c["_w"], c["name"]))
    chosen = []
    for c in cands:
        if any(close(c, k) for k in chosen):
            continue
        chosen.append(c)
        if len(chosen) >= MAX_LOCATIONS:
            break
    for c in chosen:
        del c["_w"]
    return chosen


def main() -> int:
    api_parks = load("nps_parks.json")["data"]
    vcs = load("nps_visitorcenters.json")["data"]
    places = load("nps_places.json")["data"]
    bounds = load("nps_boundaries.geojson")["features"]
    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    sub_overrides = json.loads(SUB_OVERRIDES.read_text()) if SUB_OVERRIDES.exists() else {}
    sub_patches = json.loads(SUB_PATCHES.read_text()) if SUB_PATCHES.exists() else {}

    by_unit = {}
    for f in bounds:
        by_unit.setdefault(f["properties"]["UNIT_CODE"], []).append(f)

    vcs_by_park, places_by_park = {}, {}
    for v in vcs:
        for c in v["parkCodes"]:
            vcs_by_park.setdefault(c, []).append(v)
    for p in places:
        for c in p["parkCodes"]:
            places_by_park.setdefault(c, []).append(p)

    known_designations = sorted({p["designation"] for p in api_parks if p.get("designation")
                                 and not p["designation"].lower().startswith("part of")},
                                key=len, reverse=True)

    parks, features, used_units = [], [], set()
    photos = {}
    for p in api_parks:
        code = p["parkCode"]
        units = BOUNDARY_ALIASES.get(code, []) + ([code.upper()] if code.upper() in by_unit else [])
        units = [u for u in dict.fromkeys(units) if u in by_unit]
        if not units and code not in EXTRA_UNITS:
            continue
        used_units.update(units)
        unit_feats = [f for u in units for f in by_unit[u]]
        geom = merge_geometries([f["geometry"] for f in unit_feats])
        designation = designation_for(p, [f["properties"]["UNIT_TYPE"] for f in unit_feats], known_designations)
        states = [s for s in (p.get("states") or "").split(",") if s]
        lat, lon = to_float(p.get("latitude")), to_float(p.get("longitude"))
        box = bbox(geom) if geom else None
        if (lat is None or lon is None) and box:
            lon, lat = round((box[0] + box[2]) / 2, 5), round((box[1] + box[3]) / 2, 5)
        park_places = places_by_park.get(code, [])
        tags = score_park(p, park_places)
        tags.update(overrides.get(code, {}))
        subs, tags = score_subs(p, park_places, tags, main_is_fixed=code in overrides)
        if code in sub_overrides:
            # Hand-scored parks: every sub-category is set by hand; unlisted ones are 0.
            subs = {k: 0 for k in subs}
        for key, value in {**sub_overrides.get(code, {}), **sub_patches.get(code, {})}.items():
            subs[key] = value
            cat = key.split("/", 1)[0]
            tags[cat] = max(tags[cat], value)
        parks.append({
            "id": code,
            "name": clean_text(p["fullName"]),
            "designation": designation,
            "type": type_group(designation),
            "agency": "NPS",
            "states": states,
            "regions": regions_for(states),
            "lat": lat,
            "lon": lon,
            "bbox": box,
            "hasBoundary": geom is not None,
            "url": p.get("url"),
            "summary": short_summary(p.get("description")),
            "tags": {slug(t): v for t, v in tags.items() if v},
            "subs": {sub_id(*k.split("/", 1)): v for k, v in subs.items() if v},
            "trailheads": sum(1 for x in park_places if re.search(r"trailhead", x.get("title") or "", re.I)),
            "locations": key_locations(code, vcs_by_park.get(code, []), park_places),
        })
        if geom:
            features.append({"type": "Feature", "properties": {"id": code}, "geometry": geom})
        pics = [{"u": i["url"], "t": clean_text(i.get("title") or i.get("altText") or ""),
                 "c": clean_text(i.get("credit") or "")}
                for i in (p.get("images") or []) if (i.get("url") or "").startswith("https://")][:5]
        if pics:
            photos[code] = pics

    for unit in sorted(BOUNDARY_ONLY_UNITS - used_units):
        feats = by_unit.get(unit)
        if not feats:
            continue
        props = feats[0]["properties"]
        geom = merge_geometries([f["geometry"] for f in feats])
        box = bbox(geom)
        states = [s for s in re.split(r"[-,]", props.get("STATE") or "") if s]
        designation = singular(props["UNIT_TYPE"]) or "Other"
        code = unit.lower()
        parks.append({
            "id": code, "name": props["UNIT_NAME"], "designation": designation, "type": type_group(designation),
            "agency": "NPS", "states": states, "regions": regions_for(states),
            "lat": round((box[1] + box[3]) / 2, 5), "lon": round((box[0] + box[2]) / 2, 5), "bbox": box,
            "hasBoundary": True, "url": f"https://www.nps.gov/{code}/index.htm", "summary": "",
            "tags": {slug(t): v for t, v in overrides.get(code, {}).items() if v},
            "subs": {},
            "trailheads": 0, "locations": [],
        })
        features.append({"type": "Feature", "properties": {"id": code}, "geometry": geom})

    parks.sort(key=lambda x: x["name"])
    fetched = load("nps_parks.json")["fetchedAt"]
    OUT_PARKS.write_text(json.dumps({
        "generatedAt": fetched, "source": "NPS Data API and NPS Land Resources Division boundaries",
        "categories": categories_json(), "parks": parks,
    }, separators=(",", ":"), ensure_ascii=False))
    OUT_BOUNDS.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    OUT_PHOTOS.write_text(json.dumps(photos, separators=(",", ":"), ensure_ascii=False))

    OUT_REVIEW.parent.mkdir(parents=True, exist_ok=True)
    with OUT_REVIEW.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "type", "states"] + TAGS)
        for x in parks:
            w.writerow([x["id"], x["name"], x["type"], " ".join(x["states"])] + [x["tags"].get(slug(t), 0) for t in TAGS])

    print(f"Wrote {len(parks)} parks, {len(features)} boundaries "
          f"({OUT_BOUNDS.stat().st_size // 1024} KB), unused boundary units: "
          f"{sorted(set(by_unit) - used_units - BOUNDARY_ONLY_UNITS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
