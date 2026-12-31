"""Build data/lands.json and data/lands_boundaries.geojson from data/raw/lands/.

Adds national forests and grasslands, Forest Service recreation areas and
monuments, BLM monuments and conservation areas, and wilderness areas.

Duplicates are removed:
  - an area that is really an NPS park already in the app (same name, or
    mostly inside the park, like a park's own wilderness) is dropped;
  - the same area from two sources (same name and overlapping, or nearly the
    same outline) is kept once.
Areas inside other areas (a wilderness inside a national forest) are separate
places and both stay.

Recreation.gov (RIDB) adds descriptions, activities, photos and campgrounds.
Interest scores come from the same rules as the NPS parks (scripts/tags.py).
"""
import collections
import json
import re
import sys
from pathlib import Path

from shapely.geometry import shape, mapping, Point, MultiPolygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tags import score_park, score_subs  # noqa: E402
from categories import CATEGORIES as TAGS  # noqa: E402
from regions import regions_for  # noqa: E402
from photo_check import pick as pick_photos  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "lands"
OUT = ROOT / "data" / "lands.json"
OUT_BOUNDS = ROOT / "data" / "lands_boundaries.geojson"
OUT_PHOTOS = ROOT / "data" / "lands_photos.json"
STATES = Path(__file__).resolve().parent / "data" / "us_states.geojson"
SIMPLIFY = 0.005  # degrees, about 500 m: fine for the map, keeps the file small
MAX_LOCATIONS = 15

USFS_DESIGNATED = r"Recreation Area|Scenic Area|Monument|Protection Area|Scenic Recreation|Volcanic"
BLM_DESIG = {
    "BLM_MON": "National Monument", "BLM_NM": "National Monument", "BLM_NCA": "National Conservation Area",
    "BLM_NSA": "National Scenic Area", "BLM_ONA": "Outstanding Natural Area", "BLM_NA": "National Conservation Area",
    "BLM_CMPA": "Cooperative Management and Protection Area", "BLM_FR": "Forest Reserve",
}
BLM_NCAS = {"beaver dam wash", "red cliffs", "gila box riparian", "las cienegas", "san pedro riparian",
            "john wesley powell", "numunaa nobe", "red rock canyon", "black rock desert high rock canyon", "black mountain pistones", "sloan canyon", "steese"}
# Extra clues from a public-land area's name and write-up (these are often short).
LAND_HINTS = [
    ("Water sports", r"\bcanoe|kayak|paddl", 7), ("Lakes", r"\bcanoe area|\blakes?\b", 5),
    ("Wildlife", r"swamp|wetland|marsh|\bherons?\b|\belk\b|bighorn|grizzl|caribou|wildlife", 5),
    ("Rivers", r"wild and scenic|\briver\b", 4), ("Desert", r"\bdesert\b|sagebrush|mesa", 5),
    ("Canyons", r"\bcanyons?\b|gorge", 5), ("Stargazing", r"dark sk(y|ies)|stargaz", 7),
]
TYPE_FOR = {
    "National Forest": "National Forest or Grassland", "National Grassland": "National Forest or Grassland",
    "Wilderness": "Wilderness", "National Monument": "National Monument",
    "National Recreation Area": "Recreation Area",
}
PRIORITY = {"National Monument": 0, "Recreation Area": 1, "Scenic or Conservation Area": 2,
            "Wilderness": 3, "National Forest or Grassland": 4}
AGENCY_NAMES = {"FS": "USFS", "BLM": "BLM", "FWS": "FWS", "NPS": "NPS"}
# RIDB activities -> the NPS activity names the tag rules know
ACT_MAP = {
    "HIKING": ["Hiking"], "BACKPACKING": ["Backcountry Hiking", "Hiking"], "CAMPING": ["Camping"],
    "WILDLIFE VIEWING": ["Wildlife Watching"], "BIRDING": ["Birdwatching"], "BIRD WATCHING": ["Birdwatching"],
    "STARGAZING": ["Stargazing"], "CLIMBING": ["Climbing"], "ROCK CLIMBING": ["Climbing"], "MOUNTAIN CLIMBING": ["Mountain Climbing"],
    "CAVING": ["Caving"], "PADDLING": ["Canoeing"], "CANOEING": ["Canoeing"], "KAYAKING": ["Canoeing"],
    "WHITEWATER RAFTING": ["Whitewater Rafting"], "RAFTING": ["Whitewater Rafting"], "SWIMMING": ["Freshwater Swimming"],
    "AUTO TOURING": ["Scenic Driving"], "SCENIC DRIVE": ["Scenic Driving"], "TUBING": ["Tubing"],
    "SNORKELING": ["Snorkeling"], "SURFING": ["Surfing"], "HORSE CAMPING": ["Camping"],
}
FACILITY_KINDS = [
    ("Visitor center", r"visitor (center|centre)|information (center|station)|ranger station", 95),
    ("Trailhead", r"trailhead|\bTH\b", 60),
    ("Viewpoint", r"overlook|viewpoint|vista", 50),
    ("Campground", r"campground|camp\b|cabin|lookout|yurt|group site|rv park", 45),
    ("Highlight", r"\bfalls\b|hot springs?|lake\b|beach|cave", 40),
]
SKIP_FACILITY = r"permit|ticket|pass\b|lottery|parking|toilet|restroom|boat ramp|launch|day use|picnic|fee"


# Forest Service recreation sites (from the overnight research run): kind, weight, extra activities
USFS_SITE_KINDS = {
    "TRAILHEAD": ("Trailhead", 62, ["Hiking"]),
    "CAMPGROUND": ("Campground", 46, ["Camping"]), "GROUP CAMPGROUND": ("Campground", 40, ["Camping"]),
    "HORSE CAMP": ("Campground", 38, ["Camping", "Horse Trekking"]), "CAMPING AREA": ("Campground", 30, ["Camping"]),
    "LOOKOUT/CABIN": ("Campground", 44, ["Camping"]),
    "INTERPRETIVE VISITOR CENTER (MAJOR)": ("Visitor center", 95, []),
    "INTERPRETIVE VISITOR CENTER (MINOR)": ("Visitor center", 90, []),
    "OBSERVATION SITE": ("Viewpoint", 52, ["Scenic Driving"]), "INTERPRETIVE SITE": ("Viewpoint", 36, []),
    "SWIMMING SITE": ("Highlight", 40, ["Freshwater Swimming"]), "CLIMBING AREA": ("Highlight", 38, ["Climbing"]),
    "WILDLIFE VIEWING SITE": ("Highlight", 38, ["Wildlife Watching"]),
    "BOATING SITE": (None, 0, ["Canoeing"]), "FISHING SITE": (None, 0, ["Fishing"]),
    "SKI AREA ALPINE": (None, 0, ["Skiing"]), "SKI AREA NORDIC": (None, 0, ["Cross-Country Skiing"]),
    "SNOWPARK": (None, 0, ["Snowshoeing"]), "SNOWPLAY AREA": (None, 0, ["Snowshoeing"]),
}
SITE_HIGHLIGHT = r"hot springs?|\bfalls\b|\blake\b|\bcave\b|arch\b|natural bridge|overlook|vista|summit|peak\b"


def load_usfs_sites():
    """Open Forest Service sites as {name, kind, weight, acts, lat, lon}."""
    path = RAW / "usfs_sites.json"
    if not path.exists():
        return []
    out = []
    for r in json.loads(path.read_text()):
        if (r.get("development_status") or "EXISTING") != "EXISTING":
            continue
        kind, w, acts = USFS_SITE_KINDS.get((r.get("site_type") or "").upper(), (None, 0, []))
        name = (r.get("public_site_name") or r.get("site_name") or "").strip()
        if not name or r.get("_lat") is None:
            continue
        if re.search(SITE_HIGHLIGHT, name, re.I) and kind in (None, "Campground", "Viewpoint"):
            kind, w = ("Highlight", 48) if kind != "Viewpoint" else (kind, w)
        if name.isupper():
            name = name.title()
        out.append({"name": tidy_name(name), "kind": kind, "w": w, "acts": acts, "lat": r["_lat"], "lon": r["_lon"]})
    return out


def wilderness_story(raw):
    """The area's own write-up from its wilderness.net page, without the site's stock text."""
    if not raw:
        return ""
    t = raw
    m = re.search(r"threats wilderness areas face today ?\.?", t)
    if m:
        t = t[m.end():]
    t = re.split(r"\nLeave No Trace\n|\nLocation\nMaps\n", t)[0]
    lines = [x.strip() for x in t.split("\n") if len(x.strip()) > 40]
    return " ".join(lines).strip()


GENERIC = {"national", "forest", "forests", "grassland", "grasslands", "area", "recreation", "monument", "conservation",
           "scenic", "the", "and", "of", "in", "mount", "mt"}


def wiki_fits(name, title):
    """A Wikipedia article fits only if every word of its title is in the area's name
    ("Columbia River Gorge" fits; "Grand Island Township" or "Red Rock Canyon" don't)."""
    norm = lambda s: set(re.findall(r"[a-z]{3,}", s.lower().replace("–", " ").replace("mt.", "mount"))) - GENERIC
    t, n = norm(re.sub(r"\(.*?\)", "", title)), norm(name)
    return bool(t) and t <= n


def clean_text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"#+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def short_summary(desc, limit=320):
    desc = clean_text(desc)
    if len(desc) <= limit:
        return desc
    out = ""
    for sent in re.split(r"(?<=[.!?])\s+", desc):
        if len(out) + len(sent) + 1 > limit:
            break
        out = f"{out} {sent}".strip()
    return out or desc[:limit].rsplit(" ", 1)[0] + "…"


def tidy_name(n):
    n = re.sub(r"\s+", " ", (n or "").strip())
    if n.isupper():
        n = n.title().replace(" Of ", " of ").replace(" And ", " and ").replace(" The ", " the ")
    return n


DESIG_WORDS = (r"national (forests?|grasslands?|monument|recreation area|scenic area|conservation area|park|preserve|"
               r"volcanic monument|protection area)|wilderness( area)?|outstanding natural area|"
               r"cooperative management and protection area|forest reserve|and preserve|nca|nm\b")


def core(name):
    n = name.lower().replace("&", "and")
    n = re.sub(DESIG_WORDS, " ", n)
    n = re.sub(r"[^a-z0-9 ]", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_geo(name):
    p = RAW / f"{name}.geojson"
    return json.loads(p.read_text())["features"] if p.exists() else []


def geom_of(features):
    shapes = []
    for f in features:
        if not f.get("geometry"):
            continue
        try:
            g = shape(f["geometry"])
            if not g.is_valid:
                g = g.buffer(0)
            if not g.is_empty:
                shapes.append(g)
        except Exception:  # noqa: BLE001
            continue
    if not shapes:
        return None
    return unary_union(shapes)


def collect_units():
    units = []

    def add(uid, name, desig, agency, feats, extra=None):
        g = geom_of(feats)
        if g is None or g.area <= 0:
            return
        units.append({"id": uid, "name": name, "designation": desig, "agency": agency, "geom": g, **(extra or {})})

    for f in load_geo("usfs_forests"):
        p = f["properties"]
        name = tidy_name(p.get("forestname"))
        add(f"fs-{p.get('forestorgcode') or slug(name)}", name,
            "National Forests" if name.endswith("Forests") else "National Forest", "USFS", [f])
    for f in load_geo("usfs_grasslands"):
        name = tidy_name(f["properties"].get("grasslandname"))
        add(f"fs-{slug(core(name))}-ng", name, "National Grassland", "USFS", [f])

    by_name = {}
    types = {}
    for f in load_geo("usfs_designated"):
        p = f["properties"]
        t = p.get("areatype") or ""
        types[t] = types.get(t, 0) + 1
        if not re.search(USFS_DESIGNATED, t, re.I):
            continue
        name = tidy_name(p.get("fullname") or p.get("areaname"))
        by_name.setdefault(name, (t, []))[1].append(f)
    print("Forest Service designated area types:", dict(sorted(types.items(), key=lambda x: -x[1])))
    for name, (t, feats) in by_name.items():
        desig = re.sub(r"\s*\(.*\)", "", t).strip()
        name = re.sub(r"\s*\(National\)", "", name).strip()
        # "Ashley Karst National Recreation and Geologic Area National Recreation Area" -> drop the repeat
        if name.endswith(" " + desig) and re.search(r"\bNational\b", name[: -len(desig)]):
            name = name[: -len(desig)].strip()
        if not re.search(r"National|Area|Monument", name):
            name = f"{name} {desig}"
        add(f"fs-{slug(core(name) or name)}", name, desig, "USFS", feats)

    by_name = {}
    for f in load_geo("blm_nlcs"):
        p = f["properties"]
        name = tidy_name(p.get("NCA_NAME") or p.get("Label"))
        code = p.get("sma_code") or ""
        if not name or re.search(r"designated road", name, re.I):
            continue
        by_name.setdefault(name, (code, p.get("STATE_ADMN"), []))[2].append(f)
    for name, (code, st, feats) in by_name.items():
        # The layer's type codes are unreliable (some NCAs are coded as monuments, some blank),
        # so go by the name first, then a short list of known conservation areas.
        if re.search(r"national monument", name, re.I):
            desig = "National Monument"
        elif re.search(r"conservation area|\bnca\b", name, re.I) or core(name) in BLM_NCAS:
            desig = "National Conservation Area"
        elif re.search(r"outstanding natural area", name, re.I):
            desig = "Outstanding Natural Area"
        elif re.search(r"scenic area", name, re.I):
            desig = "National Scenic Area"
        elif code in ("BLM_NSA", "BLM_ONA", "BLM_CMPA", "BLM_FR"):
            desig = BLM_DESIG[code]
        else:
            desig = "National Monument"
        if not re.search(r"national|natural area|management|reserve|nca\b", name, re.I):
            name = f"{name} {desig}"
        add(f"blm-{slug(core(name) or name)}", name, desig, "BLM", feats)

    by_wid = {}
    for f in load_geo("wilderness"):
        p = f["properties"]
        by_wid.setdefault(p.get("WID") or p.get("NAME"), []).append(f)
    for wid, feats in by_wid.items():
        p = feats[0]["properties"]
        name = tidy_name(p.get("NAME"))
        add(f"wild-{wid}", name, "Wilderness", AGENCY_NAMES.get(p.get("Agency"), p.get("Agency") or ""), feats, {
            "wildUrl": p.get("URL"), "wildDesc": p.get("Descriptio"), "wildImg": p.get("ImagePath"),
            "wildState": p.get("STATE"), "year": p.get("YearDesign")})

    units = [u for u in units if core(u["name"])]  # nameless records ("National Monument")
    for u in units:
        d = u["designation"]
        u["type"] = TYPE_FOR.get(d) or ("National Forest or Grassland" if "Forest" in d or "Grassland" in d
                                        else "Recreation Area" if "Recreation" in d
                                        else "National Monument" if "Monument" in d
                                        else "Scenic or Conservation Area")
    return units


def drop_duplicates(units, nps_parks, nps_shapes):
    # 1. Already an NPS park in the app.
    nps_core = {}
    for p in nps_parks:
        nps_core.setdefault(core(p["name"]), []).append(p["id"])
    nps_ids = [pid for pid in nps_shapes]
    nps_geoms = [nps_shapes[pid] for pid in nps_ids]
    tree = STRtree(nps_geoms)
    kept, dropped = [], []
    for u in units:
        g = u["geom"]
        reason = None
        for pid in nps_core.get(core(u["name"]), []):
            # Same name AND largely the same land (Olympic National Forest is not Olympic National Park).
            if pid in nps_shapes and (nps_shapes[pid].intersection(g).area >= 0.3 * min(g.area, nps_shapes[pid].area)
                                      or (u["designation"] == "National Monument" and nps_shapes[pid].distance(g) < 0.05)):
                reason = f"same as NPS {pid}"
        if not reason:
            for i in tree.query(g):
                inter = nps_geoms[i].intersection(g).area
                if inter >= 0.6 * g.area:
                    reason = f"inside NPS {nps_ids[i]}"
                    break
        if reason:
            dropped.append((u["name"], reason))
        else:
            kept.append(u)

    # 2. The same place from two sources.
    kept.sort(key=lambda u: (PRIORITY.get(u["type"], 9), -u["geom"].area))
    final = []
    geoms = []
    for u in kept:
        g = u["geom"]
        dup = None
        for v, vg in zip(final, geoms):
            if not vg.intersects(g):
                continue
            same_name = core(v["name"]) == core(u["name"]) and core(u["name"])
            inter = vg.intersection(g).area
            iou = inter / (vg.area + g.area - inter)
            if (same_name and v["type"] == u["type"]) or iou >= 0.85:
                dup = v
                break
        if dup:
            dup["geom"] = unary_union([dup["geom"], g]) if core(dup["name"]) == core(u["name"]) else dup["geom"]
            dup.setdefault("alsoKnownAs", []).append(u["name"])
            for k in ("wildUrl", "wildDesc", "wildImg", "wildState"):
                if u.get(k) and not dup.get(k):
                    dup[k] = u[k]
            dropped.append((u["name"], f"same as {dup['name']}"))
            continue
        final.append(u)
        geoms.append(g)
    return final, dropped


def near_box(g, pt, pad):
    minx, miny, maxx, maxy = g.bounds
    return minx - pad <= pt.x <= maxx + pad and miny - pad <= pt.y <= maxy + pad


def states_of(g, state_shapes):
    out = []
    for code, sg in state_shapes:
        if sg.intersects(g):
            a = sg.intersection(g).area
            if a >= 0.03 * g.area or a > 0.05:
                out.append((a, code))
    return [c for _, c in sorted(out, reverse=True)]


def round_coords(c):
    if isinstance(c[0], (list, tuple)):
        return [round_coords(x) for x in c]
    return [round(c[0], 3), round(c[1], 3)]


def facility_kind(name, ftype):
    hay = f"{name} {ftype or ''}"
    if re.search(SKIP_FACILITY, name, re.I) and not re.search(r"campground|trailhead|visitor", name, re.I):
        return None
    for kind, pat, w in FACILITY_KINDS:
        if re.search(pat, hay, re.I):
            return kind, w
    if (ftype or "") == "Campground":
        return "Campground", 45
    return None


def main():
    units = collect_units()
    print(f"Collected {len(units)} areas")
    parks = json.loads((ROOT / "data" / "parks.json").read_text())["parks"]
    nps_shapes = {}
    for f in json.loads((ROOT / "data" / "boundaries.geojson").read_text())["features"]:
        g = shape(f["geometry"])
        nps_shapes[f["properties"]["id"]] = g if g.is_valid else g.buffer(0)
    units, dropped = drop_duplicates(units, parks, nps_shapes)
    print(f"Kept {len(units)} areas, dropped {len(dropped)} duplicates")
    for name, why in dropped[:400]:
        print("  dup:", name, "->", why)

    state_shapes = [(f["properties"]["s"], shape(f["geometry"]).buffer(0))
                    for f in json.loads(STATES.read_text())["features"]]

    recs = json.loads((RAW / "ridb_recareas.json").read_text()) if (RAW / "ridb_recareas.json").exists() else []
    facs = json.loads((RAW / "ridb_facilities.json").read_text()) if (RAW / "ridb_facilities.json").exists() else []
    rec_by_core = {}
    for r in recs:
        rec_by_core.setdefault(core(r["name"]), []).append(r)

    # facilities into areas
    simple = [u["geom"] for u in units]
    tree = STRtree(simple)
    fac_by_unit = {}
    for f in facs:
        try:
            lat, lon = float(f.get("lat") or 0), float(f.get("lon") or 0)
        except ValueError:
            continue
        if not lat or not lon:
            continue
        k = facility_kind(f.get("name") or "", f.get("type"))
        if not k:
            continue
        pt = Point(lon, lat)
        for i in tree.query(pt):
            if simple[i].contains(pt):
                fac_by_unit.setdefault(i, []).append({"name": tidy_name(f["name"]), "kind": k[0], "lat": round(lat, 5),
                                                      "lon": round(lon, 5), "_w": k[1]})

    # Forest Service sites: inside an area, or (for wilderness) a trailhead just outside the line,
    # which is how you usually get in.
    sites = load_usfs_sites()
    acts_by_unit = {}
    for st in sites:
        pt = Point(st["lon"], st["lat"])
        for i in tree.query(pt.buffer(0.02)):
            g = simple[i]
            inside = g.contains(pt)
            if not inside and not (units[i]["type"] == "Wilderness" and st["kind"] == "Trailhead" and g.distance(pt) < 0.02):
                continue
            if inside:
                acts_by_unit.setdefault(i, []).extend(st["acts"])
            if st["kind"]:
                fac_by_unit.setdefault(i, []).append({"name": st["name"], "kind": st["kind"], "lat": round(st["lat"], 5),
                                                      "lon": round(st["lon"], 5), "_w": st["w"]})
    print(f"Forest Service sites: {len(sites)}, placed in {len(fac_by_unit)} areas")
    wild_text = json.loads((RAW / "wild_text.json").read_text()) if (RAW / "wild_text.json").exists() else {}
    wiki = json.loads((RAW / "wiki_text.json").read_text()) if (RAW / "wiki_text.json").exists() else {}

    from lands_relief import relief_for
    relief = relief_for([{"properties": {"id": u["id"]}, "geometry": mapping(u["geom"].simplify(0.01))} for u in units])
    print(f"Relief for {len(relief)} areas")
    out, features, photos = [], [], {}
    matched = 0
    for i, u in enumerate(units):
        g = u["geom"]
        states = states_of(g, state_shapes)
        if not states and u.get("wildState"):
            states = [s.strip() for s in re.split(r"[,/ ]+", u["wildState"]) if len(s.strip()) == 2]
        rec = None
        for r in rec_by_core.get(core(u["name"]), []):
            try:
                pt = Point(float(r["lon"]), float(r["lat"]))
            except (TypeError, ValueError):
                pt = None
            if pt is None or not float(r["lat"] or 0) or near_box(g, pt, 0.3):
                if not rec or len(r.get("desc") or "") > len(rec.get("desc") or ""):
                    rec = r
        if rec:
            matched += 1
        story = wilderness_story(wild_text.get(u["id"].split("-", 1)[1])) if u["id"].startswith("wild-") else ""
        desc = clean_text((rec or {}).get("desc"))
        if len(story) > len(desc):
            desc = story
        wk = wiki.get(u["id"]) or {}
        if wk.get("title") and not wiki_fits(u["name"], wk["title"]):
            wk = {}
        if len(desc) < 40:
            desc = ""  # "." and other stubs
        if wk.get("text") and len(desc) < 200:
            desc = clean_text(wk["text"])
        desc = desc or clean_text(u.get("wildDesc"))
        acts = []
        for a in (rec or {}).get("acts", []):
            acts += ACT_MAP.get((a or "").upper(), [])
        if u["type"] == "Wilderness":
            acts += ["Hiking", "Backcountry Hiking", "Camping"]
        acts += acts_by_unit.get(i, [])
        locs = sorted(fac_by_unit.get(i, []), key=lambda c: (-c["_w"], c["name"]))
        chosen = []
        for c in locs:
            if any(abs(c["lat"] - k["lat"]) < 0.002 and abs(c["lon"] - k["lon"]) < 0.002 for k in chosen):
                continue
            chosen.append(c)
            if len(chosen) >= MAX_LOCATIONS:
                break
        for c in chosen:
            c.pop("_w", None)
        c = g.representative_point()
        minx, miny, maxx, maxy = g.bounds
        fake = {"fullName": u["name"], "description": desc, "designation": u["designation"],
                "activities": [{"name": a} for a in sorted(set(acts))], "topics": [],
                "latitude": c.y, "longitude": c.x, "states": ",".join(states)}
        places = [{"title": f"{x['name']} {x['kind']}", "tags": [x["kind"]]} for x in locs]
        tags = score_park(fake, places)
        if u["type"] == "National Forest or Grassland":
            tags["Forests"] = max(tags.get("Forests", 0), 7 if "Forest" in u["designation"] else 0)
            tags["Camping"] = max(tags.get("Camping", 0), 6)
        if u["type"] == "Wilderness":
            tags["Hiking"] = max(tags.get("Hiking", 0), 6)
        hay = f"{u['name']} {desc}"
        for tag, pat, pts in LAND_HINTS:
            if re.search(pat, hay, re.I):
                tags[tag] = max(tags.get(tag, 0), pts)
        # Mountains from the lay of the land: how much the ground rises across the area.
        basis = {}
        lo_hi = relief.get(u["id"])
        if lo_hi:
            rise = lo_hi[1] - lo_hi[0]
            terrain = 10 if rise > 2000 else 9 if rise > 1500 else 8 if rise > 1100 else 6 if rise > 800 \
                else 4 if rise > 500 else 2 if rise > 250 else 0
            if lo_hi[1] > 3500:
                terrain = min(10, terrain + 1)
            # The ground itself is the best judge here; long write-ups mention "mountains" loosely.
            tags["Mountains"] = terrain
            basis["Mountains"] = ("Terrain", terrain)
        if tags.get("Desert", 0) <= 1:
            tags["Desert"] = 0  # a stray point from rough geography, not real desert
        subs, tags = score_subs(fake, places, tags, main_is_fixed=False)
        # Long wilderness write-ups trip word rules meant for short park blurbs: keep a few honest.
        if not re.search(r"\bocean|\bsea\b|\bbeach|seashore|\bcoast", hay, re.I):
            tags["Coast and beaches"] = 0
        if not re.search(r"canyon|gorge", hay, re.I):
            tags["Canyons"] = 0
        for t in ("History", "Indigenous history and culture", "Military history"):
            if t in tags:
                tags[t] = min(tags[t], 5)
        if lo_hi:
            tags["Mountains"] = terrain
        # "about 130 lakes", "hundreds of high alpine lakes": a real lake country.
        m = re.search(r"\b(hundreds|dozens|[\d,]{2,})\s+(?:of\s+)?(?:\w+\s+){0,3}lakes\b", hay, re.I)
        if m:
            n = m.group(1).lower()
            big = n == "hundreds" or (n.replace(",", "").isdigit() and int(n.replace(",", "")) >= 50)
            tags["Lakes"] = max(tags.get("Lakes", 0), 9 if big else 7)
        subs = {k: v for k, v in subs.items() if tags.get(k.split("/", 1)[0])}
        sm = g.simplify(SIMPLIFY, preserve_topology=True)
        if sm.geom_type == "MultiPolygon":
            parts = [x for x in sm.geoms if x.area > SIMPLIFY * SIMPLIFY * 4]  # drop specks
            if parts:
                sm = MultiPolygon(parts)
        if sm.is_empty:
            sm = g
        gj = mapping(sm)
        gj = {"type": gj["type"], "coordinates": round_coords(gj["coordinates"])}
        url = (rec or {}).get("url") or u.get("wildUrl")
        if url:
            url = re.sub(r"^http://", "https://", url.strip())
        rec_url = f"https://www.recreation.gov/camping/gateways/{rec['id']}" if rec else None
        entry = {
            "id": u["id"], "name": u["name"], "designation": u["designation"], "type": u["type"],
            "agency": u["agency"], "states": states, "regions": regions_for(states),
            "lat": round(c.y, 5), "lon": round(c.x, 5),
            "bbox": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
            "hasBoundary": True, "url": url, "recUrl": rec_url,
            "summary": short_summary(desc),
            "summarySource": "Wikipedia" if wk.get("text") and desc == clean_text(wk["text"]) else None,
            "tags": {slug_tag(t): v for t, v in tags.items() if v},
            "basis": {slug_tag(t): [lab, v] for t, (lab, v) in basis.items() if tags.get(t) and v},
            "subs": {sub_slug(k): v for k, v in subs.items() if v},
            "trailheads": sum(1 for x in locs if x["kind"] == "Trailhead"),
            "locations": chosen,
            "acres": round(g.area * 111 * 111 * 247.1 * abs(__import__("math").cos(__import__("math").radians(c.y)))),
        }
        if not entry["summary"]:
            who = {"USFS": "the Forest Service", "BLM": "the Bureau of Land Management",
                   "FWS": "the Fish and Wildlife Service"}.get(u["agency"], u["agency"])
            entry["summary"] = (f"A {u['designation'].rstrip('s').lower()} of about {entry['acres']:,} acres"
                                f"{' in ' + ', '.join(states) if states else ''}, managed by {who}.")
            nk = collections.Counter(x["kind"] for x in locs)
            bits = [f"{n} {k.lower()}{'s' if n > 1 else ''}" for k, n in
                    (("Trailhead", nk["Trailhead"]), ("Campground", nk["Campground"])) if n]
            if bits:
                entry["summary"] += f" It has {' and '.join(bits)}."
        if u.get("alsoKnownAs"):
            entry["aka"] = u["alsoKnownAs"][:3]
        out.append(entry)
        features.append({"type": "Feature", "properties": {"id": u["id"]}, "geometry": gj})
        pics = [m for m in (rec or {}).get("media", []) if (m.get("u") or "").startswith("https://")]
        if not pics and (u.get("wildImg") or "").startswith("https://") and "NoPicture" not in u["wildImg"]:
            pics = [{"u": u["wildImg"], "t": u["name"], "c": "wilderness.net"}]
        pics = pick_photos(u["id"], pics)
        if pics:
            photos[u["id"]] = pics[:5]

    out.sort(key=lambda x: x["name"])
    fetched = json.loads((RAW / "fetched.json").read_text()).get("fetchedAt") if (RAW / "fetched.json").exists() else None
    OUT.write_text(json.dumps({"generatedAt": fetched, "source": "USDA Forest Service, BLM, wilderness.net, Recreation.gov",
                               "parks": out}, separators=(",", ":"), ensure_ascii=False))
    OUT_BOUNDS.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    OUT_PHOTOS.write_text(json.dumps(photos, separators=(",", ":"), ensure_ascii=False))
    by_type = {}
    for x in out:
        by_type[x["type"]] = by_type.get(x["type"], 0) + 1
    print(f"Wrote {len(out)} areas {by_type}; Recreation.gov matched {matched}; "
          f"outlines {OUT_BOUNDS.stat().st_size // 1024} KB; photos for {len(photos)}")


def slug_tag(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def sub_slug(k):
    cat, sub = k.split("/", 1)
    return f"{slug_tag(cat)}/{slug_tag(sub)}"


if __name__ == "__main__":
    main()
