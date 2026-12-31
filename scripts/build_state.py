"""State parks for the app, from PAD-US outlines (fetch_state_parks.py) plus Wikipedia
write-ups and OpenStreetMap places (fetch_state_extra.py).

  python scripts/build_state.py --units   # merge parcels into parks -> data/raw/state/units.json
  python scripts/build_state.py           # full build -> data/state_parks.json, state_boundaries.geojson, state_photos.json

Every state park is kept. Other state-run areas (recreation areas, natural areas,
forest preserves...) are kept only if they have their own Wikipedia article, which
catches Enchanted Rock or the Adirondacks without thousands of boat ramps.
"""
import collections
import json
import math
import os
import re
import sys
from pathlib import Path

from shapely.geometry import shape, mapping, Point, MultiPolygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tags import score_park, score_subs  # noqa: E402
from regions import regions_for  # noqa: E402
from designations import plain_designation  # noqa: E402
from photo_check import pick as pick_photos  # noqa: E402
from build_lands import (LAND_HINTS, short_summary, clean_text, wiki_fits, round_coords, slug_tag, sub_slug,  # noqa: E402
                         tidy_name)

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "state"
UNITS = RAW / "units.json"
OUT = ROOT / "data" / "state_parks.json"
OUT_BOUNDS = ROOT / "data" / "state_boundaries.geojson"
OUT_PHOTOS = ROOT / "data" / "state_photos.json"
SIMPLIFY = 0.002
MAX_LOCATIONS = 12
STATE_NAMES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
               "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
               "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
               "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
               "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
               "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
               "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
               "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
               "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
               "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "VI": "Virgin Islands", "GU": "Guam"}
PROVINCE_NAMES = {"AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
                  "NL": "Newfoundland and Labrador", "NT": "Northwest Territories", "NS": "Nova Scotia", "NU": "Nunavut",
                  "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec", "SK": "Saskatchewan", "YT": "Yukon"}
# Same steps for Canada (DATASET=canada): national and provincial parks from CPCAD, see fetch_canada.py.
DATASET = os.environ.get("DATASET", "state")
CANADA = DATASET == "canada"
if CANADA:
    RAW = ROOT / "data" / "raw" / "canada"
    UNITS = RAW / "units.json"
    OUT = ROOT / "data" / "canada_parks.json"
    OUT_BOUNDS = ROOT / "data" / "canada_boundaries.geojson"
    OUT_PHOTOS = ROOT / "data" / "canada_photos.json"
    STATE_NAMES = PROVINCE_NAMES
# And Europe (DATASET=europe): national parks from Wikidata with OSM/WDPA outlines, see fetch_europe.py.
# A European park's "state" is its country's 3-letter code (2-letter ones would clash with US states).
# DATASET=world is the same for the rest of the world's national parks (fetch_europe.py with DATASET=world).
EUROPE = DATASET in ("europe", "world")
WORLDNP = DATASET == "world"
if EUROPE:
    from fetch_europe import COUNTRIES as EU_COUNTRIES
    RAW = ROOT / "data" / "raw" / DATASET
    UNITS = RAW / "units.json"
    OUT = ROOT / "data" / f"{DATASET}_parks.json"
    OUT_BOUNDS = ROOT / "data" / f"{DATASET}_boundaries.geojson"
    OUT_PHOTOS = ROOT / "data" / f"{DATASET}_photos.json"
    STATE_NAMES = {k: v[1] for k, v in EU_COUNTRIES.items()}
# And UNESCO World Heritage sites, worldwide (DATASET=heritage), see fetch_heritage.py. Outside the
# US and Canada a site's "state" is its country's 3-letter code, as in Europe.
HERITAGE = DATASET == "heritage"
WORLD = json.loads((ROOT / "scripts" / "data" / "world_countries.json").read_text())
if HERITAGE:
    RAW = ROOT / "data" / "raw" / "heritage"
    UNITS = RAW / "units.json"
    OUT = ROOT / "data" / "heritage_parks.json"
    OUT_BOUNDS = ROOT / "data" / "heritage_boundaries.geojson"
    OUT_PHOTOS = ROOT / "data" / "heritage_photos.json"
    STATE_NAMES = {**{v["a3"]: v["n"] for v in WORLD.values()}, **STATE_NAMES, **PROVINCE_NAMES}
OSM_KINDS = {"trailhead": ("Trailhead", 60), "visitor": ("Visitor center", 95), "camp": ("Campground", 45),
             "view": ("Viewpoint", 50), "falls": ("Highlight", 55), "beach": ("Highlight", 35), "peak": ("Highlight", 30),
             "cave": ("Highlight", 45), "arch": ("Highlight", 50), "spring": ("Highlight", 40)}


def norm(name):
    n = name.lower().replace("st.", "state").replace("&", "and")
    return re.sub(r"[^a-z0-9]+", " ", n).strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# Typos in the source data that would also stop the Wikipedia match.
NAME_FIXES = {"Ricketts Glenn": "Ricketts Glen"}


def tidy(name):
    name = re.sub(r"\s+", " ", (name or "").strip())
    name = re.sub(r"\bSt\.? Pk\b|\bSP\b$", "State Park", name)
    name = re.sub(r"\s*-\s*Iansr\b.*$", "", name, flags=re.I)  # Ice Age Reserve pieces of Devils Lake
    name = re.sub(r"\bSp$", "State Park", name)  # Maryland's "Calvert Cliffs Sp"
    # Pieces of a park listed separately ("Pilot Mountain State Park Registered Heritage Area"): fold into the park.
    name = re.sub(r"\b(State Park)\b\s*[-–(]?\s*(?!Trail\b)[^()]*?\b(Heritage Area|Wetlands|Natural Area|Hardwoods|"
                  r"Scenic Reserve|Expansion|Addition|Annex|Unit|Tract|Parcel)\b.*$", r"\1", name)
    for bad, good in NAME_FIXES.items():
        name = name.replace(bad, good)
    return tidy_name(name.title() if name.isupper() else name)


def make_units():
    raw = json.loads((RAW / "padus_state.json").read_text())["features"]
    groups = collections.OrderedDict()
    for f in raw:
        p = f["properties"]
        name = tidy(p.get("Unit_Nm") or p.get("Loc_Nm") or "")
        st = (p.get("State_Nm") or "").strip()
        if not name or len(name) < 4 or not st:
            continue
        try:
            g = shape(f["geometry"])
            g = g if g.is_valid else g.buffer(0)
        except Exception:  # noqa: BLE001
            continue
        if g.is_empty:
            continue
        k = (norm(name), st)
        u = groups.setdefault(k, {"name": name, "state": st, "parts": [], "acres": 0, "sp": False, "desig": collections.Counter(),
                                  "manager": p.get("Loc_Mang") or ""})
        u["parts"].append(g)
        u["acres"] += p.get("GIS_Acres") or 0
        u["sp"] |= p.get("Des_Tp") == "SP" or bool(re.search(r"\bState Park\b", name))
        u["desig"][p.get("Loc_Ds") or ("State Park" if p.get("Des_Tp") == "SP" else "State land")] += 1
    units = []
    for (n, st), u in groups.items():
        g = unary_union(u["parts"])
        desig = "State Park" if u["sp"] else u["desig"].most_common(1)[0][0]
        m = re.search(r"state (beach|recreation area|natural area|historic \w+|forest|preserve)", u["name"], re.I)
        if m and not u["sp"]:
            desig = m.group(0).title()
        # Fishing spots and boat ramps that some states file as parks.
        if re.search(r"fishing|fishermans?|\baccess\b|\bpier\b|boat (ramp|launch)|replacement", u["name"], re.I) or (
                "State Park" not in u["name"] and re.search(
                    r"\bstreets?\b|plaza|community garden|corridor [iv]+$|\(.*addition\)|addition$|expansion$", u["name"], re.I)):
            continue
        # Hunting, fishing and timber land isn't what people mean by a park.
        if not u["sp"] and re.search(r"wildlife|game|hunting|fishing|trust|land board|habitat|access|mitigation|"
                                     r"timber|school|^\d+$|^[A-Z]{2,4}$|state land$|prison|correctional|department of|commission|"
                                     r"agricultural|experimental|sovereign|university|biological station", desig + " " + u["name"], re.I):
            continue
        c = g.representative_point()
        units.append({"id": f"sp-{slug(u['name'])}-{st.lower()}", "name": u["name"], "state": st, "sp": u["sp"],
                      "designation": desig, "acres": round(u["acres"]), "manager": u["manager"],
                      "lat": round(c.y, 5), "lon": round(c.x, 5), "bbox": [round(x, 4) for x in g.bounds],
                      "geom": mapping(g)})
    return units


CA_LOC = {1: "AB", 2: "BC", 3: "MB", 4: "NB", 5: "NL", 6: "NT", 7: "NS", 8: "NU", 9: "ON", 10: "PE", 11: "QC",
          12: "SK", 13: "YT"}
CA_DESIG = {"A - Park": "Provincial Park", "B - Park": "Provincial Park", "C - Park": "Provincial Park",
            "Quebec's national park": "Québec National Park", "Quebec's national park reserve": "Québec National Park",
            "Territorial Park - Historic Park": "Territorial Park", "Recreation Park": "Provincial Park",
            "Natural Environment Park": "Provincial Park", "Historic Park": "Provincial Park",
            "Wilderness Park": "Provincial Park", "Ecological Reserve / Provincial Park": "Provincial Park",
            "Marine Park": "National Marine Park", "Muskwa-Kechika Special Wildland Areas": "Special Wildland Area",
            "Protected Area - Far North": "Protected Area"}
CA_FEDERAL_PARKS = {"National Park", "National Marine Park", "National Urban Park", "National Marine Conservation Area"}


def tidy_ca(name, typ):
    n = re.sub(r"\s+", " ", (name or "").strip())
    n = re.sub(r"\s*\((?:[^)]*Class|Québec|Quebec)\)\s*$", "", n)  # Ontario park classes, "(Québec)"
    n = re.sub(r" Of Canada\b.*$", "", n)  # "Banff National Park Of Canada"
    n = re.sub(r" And ", " and ", n).replace(" Of ", " of ")
    # BC Parks' official names say "Provincial Park" (Mount Robson Park -> Mount Robson Provincial Park).
    if typ in ("A - Park", "B - Park", "C - Park") and n.endswith(" Park") and "Provincial" not in n:
        n = n[:-5] + " Provincial Park"
    return tidy_name(n)


def make_units_canada():
    raw = json.loads((RAW / "cpcad.json").read_text())["features"]
    groups = collections.OrderedDict()
    for f in raw:
        p = f["properties"]
        st = CA_LOC.get(p.get("LOC"))
        typ = p.get("TYPE_E") or ""
        name = tidy_ca(p.get("NAME_E"), typ)
        if not st or not name or len(name) < 4:
            continue
        try:
            g = shape(f["geometry"])
            g = g if g.is_valid else g.buffer(0)
        except Exception:  # noqa: BLE001
            continue
        if g.is_empty:
            continue
        fed = typ in CA_FEDERAL_PARKS
        u = groups.setdefault((norm(name), "CA" if fed else st), {
            "name": name, "states": collections.Counter(), "parts": [], "ha": 0, "fed": fed,
            "sp": typ in PARK_TYPES_CA, "designation": CA_DESIG.get(typ, typ), "manager": p.get("MGMT_E") or ""})
        u["parts"].append(g)
        u["states"][st] += g.area
        u["ha"] += p.get("O_AREA_HA") or 0
    units = []
    for (n, _), u in groups.items():
        g = unary_union(u["parts"])
        c = g.representative_point()
        st = u["states"].most_common(1)[0][0]
        desig = u["designation"]
        if u["fed"] and "Reserve" in u["name"]:
            desig = "National Park Reserve" if desig == "National Park" else desig
        kind = "np" if desig in ("National Park", "National Park Reserve") else "pc" if u["fed"] else "prov"
        units.append({"id": f"ca-{slug(u['name'])}-{st.lower()}", "name": u["name"], "state": st,
                      "states": [s for s, _ in u["states"].most_common()], "sp": u["sp"], "kind": kind,
                      "designation": desig, "manager": u["manager"],
                      # From the outline: zone records can each repeat the whole park's area.
                      "acres": round(g.area * 111.32 ** 2 * math.cos(math.radians(c.y)) * 247.1),
                      "lat": round(c.y, 5), "lon": round(c.x, 5), "bbox": [round(x, 4) for x in g.bounds],
                      "geom": mapping(g)})
    # National historic sites run by Parks Canada: a point each (no outline in the data).
    prov = {v: k for k, v in PROVINCE_NAMES.items()}
    prov.update({"Québec": "QC", "Yukon Territory": "YT"})
    seen = {u["id"] for u in units}
    for s in json.loads((RAW / "nhs.json").read_text()):
        st = prov.get((s.get("PROV") or "").strip())
        lat, lon = s.get("LATITUDE__"), s.get("LONGITUDE")
        name = tidy_name(re.sub(r" National Historic Site( of Canada)?$", "", (s.get("NAME") or "").strip()))
        if not st or not lat or not lon or not name:
            continue
        uid = f"ca-{slug(name)}-nhs-{st.lower()}"
        if uid in seen:
            continue
        seen.add(uid)
        admin = s.get("ADMINISTRA") or ""
        d = 0.004
        units.append({"id": uid, "name": name, "state": st, "states": [st], "kind": "nhs", "point": True,
                      # Sites Parks Canada runs with visitors are kept; ones with no visitor program need an article.
                      "sp": "no interpretation" not in admin.lower() and "third party" not in admin.lower(),
                      "designation": "National Historic Site", "acres": 0, "manager": "Parks Canada",
                      "lat": round(lat, 5), "lon": round(lon, 5), "bbox": [round(x, 4) for x in (lon - d, lat - d, lon + d, lat + d)],
                      "geom": mapping(Point(lon, lat).buffer(d))})
    return units


PARK_TYPES_CA = {"National Park", "National Marine Park", "National Urban Park", "National Marine Conservation Area",
                 "Provincial Park", "A - Park", "B - Park", "C - Park", "Quebec's national park",
                 "Quebec's national park reserve", "Wildland Provincial Park", "Territorial Park",
                 "Territorial Park - Historic Park", "Provincial Recreation Area", "Recreation Park",
                 "Natural Environment Park", "Historic Park", "Wilderness Park", "Marine Park", "Recreation Area",
                 "Park Reserve", "Conservation Park", "Wildlife Park", "Ecological Reserve / Provincial Park"}


EU_NAMES = {"Greater Kruger National Park": "Kruger National Park", "Taman Nasional Komodo": "Komodo National Park",
            "Mljet Nacionalni Park": "Mljet National Park", "Aggteleki Nemzeti Park": "Aggtelek National Park",
            "Paklenica": "Paklenica National Park", "Biogradska Gora": "Biogradska Gora National Park",
            "České Švýcarsko National Park": "Bohemian Switzerland National Park",
            "Olympos National Park": "Mount Olympus National Park", "National Park Munții Măcinului": "Măcin Mountains National Park"}
EU_SKIP = {"Mount Olympus"}  # a second entry for Olympos National Park


def tidy_eu(name):
    n = re.sub(r"\s+", " ", name).strip()
    if n in EU_SKIP or "Lesse et Lomme" in n:
        return None
    n = EU_NAMES.get(n, n)
    n = re.sub(r"\bnational park\b", "National Park", n, flags=re.I)
    # "National Park Brijuni" -> "Brijuni National Park"
    n = re.sub(r"^National (Nature |Marine )?Park (?!of )(.+)$", lambda m: f"{m.group(2)} National {m.group(1) or ''}Park", n)
    n = tidy_name(n)
    return n[0].upper() + n[1:]


def make_units_europe():
    raw = json.loads((RAW / "parks.json").read_text())["parks"]
    units = []
    for p in raw:
        try:
            g = shape(p["geom"])
            g = g if g.is_valid else g.buffer(0)
        except Exception:  # noqa: BLE001
            continue
        if g.is_empty or p["iso3"] not in EU_COUNTRIES:
            continue
        iso2 = EU_COUNTRIES[p["iso3"]][0]
        name = tidy_eu(p["name"])
        if not name:
            continue
        c = g.representative_point()
        area = g.area * 111.32 ** 2 * math.cos(math.radians(c.y)) * 247.1
        if p.get("point"):
            c, area = Point(p["lon"], p["lat"]), (p.get("area_km2") or 0) * 247.1
        units.append({"id": f"{'np' if WORLDNP else 'eu'}-{slug(name)}-{iso2.lower()}", "name": name, "state": p["iso3"], "states": [p["iso3"]],
                      "country": iso2, "sp": True, "kind": "np", "point": bool(p.get("point")),
                      "designation": "Marine National Park" if "marine" in name.lower() else "National Park",
                      "manager": "", "wiki_title": p.get("enwiki"), "qid": p["qid"], "acres": round(area),
                      "lat": round(c.y, 5), "lon": round(c.x, 5), "bbox": [round(x, 4) for x in g.bounds],
                      "geom": mapping(g), "_g": g})
    # The same park listed twice (an old and a new Wikidata entry): keep the one with an article, or the bigger.
    units.sort(key=lambda u: (not u["wiki_title"], u["point"], -u["acres"]))
    kept, tree_geoms = [], []
    for u in units:
        g = u["_g"]
        if any(k["id"] == u["id"] or (not u["point"] and not k["point"] and
               g.intersection(k["_g"]).area > 0.6 * min(g.area, k["_g"].area)) for k in kept):
            continue
        kept.append(u)
    for u in kept:
        del u["_g"]
    return kept


def _existing_parks():
    """Parks already in the app (US, Canada, Europe), to spot World Heritage sites that are one of them."""
    out = []
    for f in ["parks.json", "lands.json", "state_parks.json", "canada_parks.json", "europe_parks.json", "world_parks.json"]:
        path = ROOT / "data" / f
        if path.exists():
            out += [p for p in json.loads(path.read_text())["parks"] if p.get("bbox") and p.get("lat") is not None]
    return out


HERITAGE_STOP = {"national", "park", "parks", "the", "of", "and", "reserve", "area", "areas", "site", "sites", "world",
                 "heritage", "natural", "protected", "complex", "historic", "historical", "monument", "monuments",
                 "state", "de", "la", "del", "des", "du", "le", "les", "y", "et", "mount", "lake", "island", "islands"}


# World Heritage sites that span several parks already in the app: badge each one.
HERITAGE_MULTI = {
    "Canadian Rocky Mountain Parks": ["ca-banff-national-park-ab", "ca-jasper-national-park-ab", "ca-yoho-national-park-bc",
                                      "ca-kootenay-national-park-bc", "ca-mount-robson-provincial-park-bc",
                                      "ca-mount-assiniboine-provincial-park-bc", "ca-hamber-provincial-park-bc"],
    "Kluane / Wrangell-St. Elias / Glacier Bay / Tatshenshini-Alsek": ["ca-kluane-national-park-reserve-yt", "glba", "wrst"],
}
# Kept by the outdoor test but really a town, a single building or a city park.
HERITAGE_SKIP = re.compile(
    r"^(Tower of London|Historic Site of Lyon|Genoa: Le Strade Nuove|La Chaux-de-Fonds|Paseo del Prado|"
    r"Historical Complex of Split|Old Rauma|Bryggen|San Cristóbal de La Laguna|Ancient City of Nessebar|"
    r"ShUM Sites|Carolingian Westwork|Early Christian Necropolis of Pécs|Brâncuși|Jelling Mounds|"
    r"The Maison Carrée|Tower of Hercules|Roman Walls of Lugo|Fortifications of Vauban|"
    r"Palaces and Parks of Potsdam|Monuments of Oviedo|Funerary and memory sites)", re.I)


def make_units_heritage():
    from shapely.affinity import scale as shapely_scale
    from shapely.geometry import shape as _shape
    sites = json.loads((RAW / "sites.json").read_text())["sites"]
    us = [(f["properties"]["s"], _shape(f["geometry"]).buffer(0))
          for f in json.loads((ROOT / "scripts/data/us_states.geojson").read_text())["features"]]
    ca = [(f["properties"]["s"], _shape(f["geometry"]).buffer(0))
          for f in json.loads((ROOT / "scripts/data/ca_provinces.geojson").read_text())["features"]]
    existing = _existing_parks()
    ex_words = [(p, set(plain_words(p["name"])) - HERITAGE_STOP) for p in existing]
    units, same = [], {}
    for s in sites:
        if s["name"] in HERITAGE_MULTI:
            for pid in HERITAGE_MULTI[s["name"]]:
                same.setdefault(pid, {"name": s["name"], "url": s["url"], "kind": s["kind"]})
            continue
        if s["lat"] is None or not s["name"] or HERITAGE_SKIP.search(s["name"]):
            continue
        name = re.sub(r"\s+", " ", s["name"]).strip()
        # UNESCO underlines some letters of Indigenous names; the feed's markup leaves gaps.
        name = {"Ulu r u-Kata Tju t a National Park": "Uluru-Kata Tjuta National Park",
                "S G ang Gwaay": "SGang Gwaay"}.get(name, name)
        words = set(plain_words(name)) - HERITAGE_STOP
        pts = [(x, y) for x, y, _ in s["pois"]] or [(s["lon"], s["lat"])]
        # Already in the app (Yellowstone, Banff, Plitvice): flag that park instead of adding a copy.
        match = None
        for p, w in ex_words:
            x0, y0, x1, y1 = p["bbox"]
            inside = any(x0 - 0.02 <= x <= x1 + 0.02 and y0 - 0.02 <= y <= y1 + 0.02 for x, y in pts)
            if inside and words & w and (match is None or len(words & w) > match[0]):
                match = (len(words & w), p)
        if match and match[1].get("type") not in ("Trail",):
            same.setdefault(match[1]["id"], {"name": name, "url": s["url"], "kind": s["kind"]})
            continue
        countries = [c for c in s["iso2"] if c in WORLD or c in ("US", "CA")]
        main = (s["pois"][0][2] if s["pois"] and s["pois"][0][2] else (countries or ["??"])[0])
        P = Point(s["lon"], s["lat"])
        if main == "US":
            states = [k for k, g in us if g.distance(P) < 0.05][:1] or ["US"]
        elif main == "CA":
            states = [k for k, g in ca if g.distance(P) < 0.05][:1] or ["CA"]
        else:
            states = [WORLD[c]["a3"] for c in ([main] + [c for c in countries if c != main]) if c in WORLD][:6]
        if not states:
            continue
        geom, point = s.get("geom"), False
        if geom:
            g = shape(geom).buffer(0)
        else:
            point, d = True, 0.004
            g = P.buffer(d)
        if g.is_empty:
            continue
        c = g.representative_point() if not point else P
        area = 0 if point else g.area * 111.32 ** 2 * math.cos(math.radians(c.y)) * 247.1
        units.append({"id": f"whs-{s['whs']}-{slug(name)[:50]}", "name": name, "state": states[0], "states": states,
                      "country": main, "sp": True, "kind": s["kind"], "point": point, "whs": s["whs"],
                      "designation": "World Heritage Site", "manager": "", "wiki_title": s.get("enwiki"),
                      "unesco_desc": s["desc"], "unesco_url": s["url"], "unesco_img": s.get("img"),
                      "danger": s.get("danger"), "year": s.get("year"),
                      "acres": round(area), "lat": round(c.y, 5), "lon": round(c.x, 5),
                      "bbox": [round(x, 4) for x in g.bounds], "geom": mapping(g)})
    # Famous places that aren't parks or World Heritage sites (the Matterhorn, Lake Como, Gullfoss).
    lines = [ln for f in sorted((ROOT / "data" / "hand").glob("famous_places_*.txt")) for ln in f.read_text().splitlines()]
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        name, lat, lon, c2, title, km = [x.strip() for x in line.split("|")]
        lat, lon, km = float(lat), float(lon), float(km)
        P = Point(lon, lat)
        g = P.buffer(km / 111.0)
        g = shapely_scale(g, 1 / math.cos(math.radians(lat)), 1, origin=P)
        if c2 in ("US", "CA"):  # a state or province, as for every other park there
            st = [k for k, sg in (us if c2 == "US" else ca) if sg.distance(P) < 0.05][:1] or [c2]
        else:
            st = [WORLD[c2]["a3"]]
        units.append({"id": f"fame-{slug(name)[:50]}-{c2.lower()}", "name": name, "state": st[0],
                      "states": st, "country": c2, "sp": True, "kind": "landmark", "point": True,
                      "designation": "Famous place", "manager": "", "wiki_title": title,
                      "acres": 0, "lat": lat, "lon": lon, "bbox": [round(x, 4) for x in g.bounds], "geom": mapping(g)})
    (RAW / "same_as_parks.json").write_text(json.dumps(same, ensure_ascii=False, separators=(",", ":")))
    print(f"  {len(same)} World Heritage sites are parks already in the app; {len(units)} new")
    return units


def plain_words(s):
    import unicodedata
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).split()


def main_units():
    units = make_units_heritage() if HERITAGE else make_units_europe() if EUROPE else make_units_canada() if CANADA else make_units()
    UNITS.write_text(json.dumps(units, separators=(",", ":")))
    print(f"{len(units)} areas ({sum(u['sp'] for u in units)} state parks) -> {UNITS} {UNITS.stat().st_size // 1024} KB")


def nps_overlap(units):
    parks = json.loads((ROOT / "data" / "parks.json").read_text())["parks"]
    shapes, ids = [], []
    for f in json.loads((ROOT / "data" / "boundaries.geojson").read_text())["features"]:
        g = shape(f["geometry"])
        shapes.append(g if g.is_valid else g.buffer(0))
        ids.append(f["properties"]["id"])
    tree = STRtree(shapes)
    names = {norm(p["name"]) for p in parks}
    pname = {p["id"]: p["name"] for p in parks}
    generic = {"national", "park", "parks", "state", "recreation", "area", "seashore", "lakeshore", "preserve", "monument",
               "historical", "historic", "site", "and", "the", "of", "river", "trail"}
    words = lambda n: {w.rstrip("s") for w in norm(n).split()} - generic
    out = []
    for u in units:
        g = u["_g"]
        drop = None
        for i in tree.query(g):
            inter = shapes[i].intersection(g).area
            # Inside a national park unit AND named for the same thing (the Redwoods state parks
            # inside Redwood): a duplicate. Mount Tamalpais inside Golden Gate is its own place.
            if inter >= 0.6 * g.area and words(u["name"]) & words(pname.get(ids[i], "")):
                drop = f"inside NPS {ids[i]}"
                break
        near = [q for q in parks if abs((q.get("lat") or 0) - u["lat"]) < 1 and abs((q.get("lon") or 0) - u["lon"]) < 1]
        if not drop and norm(u["name"]).replace("state park", "national park") in {norm(q["name"]) for q in near}:
            drop = "same as an NPS park"
        if drop:
            print("  dup:", u["name"], "->", drop)
        else:
            out.append(u)
    return out


# Hand scores for the best-known parks ("Name" or "Name (ST)"), like tag_overrides.json for NPS parks.
_HAND = ROOT / "data" / "hand" / ("canada_np_scores.json" if CANADA else "world_np_scores.json" if WORLDNP else "europe_np_scores.json" if EUROPE
                                   else "heritage_scores.json" if HERITAGE else "state_scores.json")
HAND_SCORES = json.loads(_HAND.read_text())["parks"] if _HAND.exists() else {}


def main():
    units = json.loads(UNITS.read_text())
    wiki = json.loads((RAW / "wiki.json").read_text()) if (RAW / "wiki.json").exists() else {}
    osm = json.loads((RAW / "osm_points.json").read_text()) if (RAW / "osm_points.json").exists() else {}
    paths = json.loads((RAW / "osm_paths.json").read_text()) if (RAW / "osm_paths.json").exists() else {}
    for u in units:
        g = shape(u["geom"])
        u["_g"] = g if g.is_valid else g.buffer(0)
        wk = wiki.get(u["id"]) or {}
        u["_wiki"] = wk if wk.get("text") and (u.get("wiki_title") or wiki_fits(u["name"], wk.get("title", ""))) else {}
    # Not a state park: keep only if notable enough to have its own article.
    units = [u for u in units if u["sp"] or u["_wiki"]]
    if not CANADA and not EUROPE and not HERITAGE:
        units = nps_overlap(units)
    print(f"{len(units)} areas to build")

    # OpenStreetMap places into areas (a little slack at the edge: trailheads sit on the boundary).
    geoms = [u["_g"] for u in units]
    tree = STRtree(geoms)
    places_by = collections.defaultdict(list)
    seen = set()
    for st, pts in osm.items():
        for pt in pts:
            if (pt["lat"], pt["lon"], pt["k"]) in seen:  # neighbouring map squares overlap
                continue
            seen.add((pt["lat"], pt["lon"], pt["k"]))
            k = OSM_KINDS.get(pt["k"])
            if not k:
                continue
            P = Point(pt["lon"], pt["lat"])
            for i in tree.query(P.buffer(0.004)):
                if geoms[i].distance(P) < 0.004:
                    places_by[i].append({"name": pt.get("n") or "", "kind": k[0], "lat": round(pt["lat"], 5),
                                         "lon": round(pt["lon"], 5), "_w": k[1], "_k": pt["k"]})

    # Named footpaths inside each area: the best sign of hiking where nobody mapped a trailhead.
    path_names = collections.defaultdict(set)
    for pts in paths.values():
        for pt in pts:
            if not pt.get("n"):
                continue
            P = Point(pt["lon"], pt["lat"])
            for i in tree.query(P):
                if geoms[i].distance(P) < 0.002:
                    path_names[i].add(pt["n"].lower())

    from lands_relief import relief_for
    relief = relief_for([{"properties": {"id": u["id"]}, "geometry": mapping(u["_g"].simplify(0.005))}
                        for u in units if not u.get("point")])

    out, feats, photos = [], [], {}
    for i, u in enumerate(units):
        g, wk = u["_g"], u["_wiki"]
        desc = clean_text(wk.get("text", ""))
        src = "Wikipedia" if desc else None
        if not desc and u.get("unesco_desc"):  # no article: UNESCO's own short description
            desc, src = clean_text(u["unesco_desc"]), "UNESCO"
        pl = places_by.get(i, [])
        named = sorted([x for x in pl if x["name"]], key=lambda x: (-x["_w"], x["name"]))
        chosen = []
        for x in named:
            if any(abs(x["lat"] - y["lat"]) < 0.002 and abs(x["lon"] - y["lon"]) < 0.002 for y in chosen):
                continue
            chosen.append({k: v for k, v in x.items() if not k.startswith("_")})
            if len(chosen) >= MAX_LOCATIONS:
                break
        kinds = collections.Counter(x["_k"] for x in pl)
        basis = {}  # category -> (what set its score, score), shown under the category in the app
        acts = []
        if kinds["trailhead"]:
            acts += ["Hiking"]
        if kinds["camp"]:
            acts += ["Camping"]
        fake = {"fullName": u["name"], "description": desc, "designation": u["designation"],
                "activities": [{"name": a} for a in acts], "topics": [], "latitude": u["lat"], "longitude": u["lon"],
                "states": u["state"]}
        places = [{"title": f"{x['name']} {x['kind']}", "tags": [x["kind"]]} for x in pl if x["name"]]
        tags = score_park(fake, places)
        hay = f"{u['name']} {desc}"
        for tag, pat, pts in LAND_HINTS:
            if re.search(pat, hay, re.I):
                tags[tag] = max(tags.get(tag, 0), pts)
        # Rock features the write-ups name (Enchanted Rock's granite dome, Kodachrome's chimneys...)
        if re.search(r"granite|batholith|\bdomes?\b|monolith|hoodoos?|rock formations?|sandstone|fossil|volcan|lava|"
                     r"\barch(es)?\b|natural bridge|bluffs?|geolog", hay, re.I):
            tags["Geology"] = max(tags.get("Geology", 0), 6)
        if kinds["falls"]:
            # Mapped falls count for a lot only when the write-up or name is about them too: a huge
            # desert park can hold a few seasonal falls without being a waterfall destination.
            known = re.search(r"waterfalls?|\bfalls\b|cascades?", hay, re.I)
            v = min(9, 5 + kinds["falls"]) if known else min(5, 3 + kinds["falls"])
            tags["Waterfalls"] = max(tags.get("Waterfalls", 0), v)
            basis["Waterfalls"] = (f"Known waterfalls ({kinds['falls']})", v)
        if kinds["trailhead"] >= 2 or re.search(r"\bmiles? of trails?\b|hiking", desc, re.I):
            tags["Hiking"] = max(tags.get("Hiking", 0), 6 if kinds["trailhead"] < 5 else 7)
        n_paths = len(path_names.get(i, ()))
        if n_paths:
            v = 7 if n_paths >= 8 else 6 if n_paths >= 3 else 5
            tags["Hiking"] = max(tags.get("Hiking", 0), v)
            basis["Hiking"] = (f"Named trails ({n_paths})", v)
        if not n_paths and (kinds["trailhead"] or re.search(r"\btrails?\b|\bhikes?\b|backpack", hay, re.I)):
            # One mapped trailhead, or the write-up mentions trails: some hiking, not a hiking destination.
            tags["Hiking"] = max(tags.get("Hiking", 0), 5)
        if kinds["camp"]:
            tags["Camping"] = max(tags.get("Camping", 0), 6)
            basis["Camping"] = (f"Campsites ({kinds['camp']})", 6)
        if kinds["beach"] or re.search(r"\bbeach", u["name"], re.I):
            tags["Coast and beaches" if re.search(r"ocean|gulf|atlantic|pacific|sea\b|bay\b", hay, re.I) else "Water sports"] = 6
        if re.search(r"\blake\b|reservoir", u["name"], re.I):
            tags["Lakes"] = max(tags.get("Lakes", 0), 7)
            tags["Water sports"] = max(tags.get("Water sports", 0), 5)
        if re.search(r"\briver\b|creek", u["name"], re.I):
            tags["Rivers"] = max(tags.get("Rivers", 0), 6)
        desert_before = tags.get("Desert", 0)
        subs, tags = score_subs(fake, places, tags, main_is_fixed=False)
        # "Sandstone" or a town called Red Rock (an eastern gorge) shouldn't make a park a desert.
        west = u["state"] in {"AZ", "NV", "UT", "NM", "CA", "TX", "CO", "WY", "ID", "OR", "WA", "MT"} or \
            (CANADA and u["state"] in {"BC", "AB", "SK"}) or HERITAGE
        if (desert_before < 3 or not west) and not re.search(r"desert|\barid\b|cactus|saguaro|joshua|dunes?\b|badlands|slickrock", hay, re.I):
            tags["Desert"] = 0
        lo_hi = relief.get(u["id"])
        if lo_hi:
            rise = lo_hi[1] - lo_hi[0]
            tags["Mountains"] = 10 if rise > 2000 else 9 if rise > 1500 else 8 if rise > 1100 else 6 if rise > 800 \
                else 4 if rise > 500 else 2 if rise > 250 else 0
            if CANADA or EUROPE or HERITAGE:
                # The coarse terrain tiles miss the highest peaks, so a high top counts too.
                hi = lo_hi[1]
                tags["Mountains"] = max(tags["Mountains"], 9 if hi > 2800 and rise > 1000 else 8 if hi > 2300 and rise > 800 else 0)
            basis["Mountains"] = ("Terrain", tags["Mountains"])
        if not re.search(r"\bocean|\bsea\b|\bbeach|seashore|\bcoast", hay, re.I):
            tags["Coast and beaches"] = 0
        if not re.search(r"canyon|gorge", hay, re.I):
            tags["Canyons"] = 0
        if tags.get("Desert", 0) <= 1:
            tags["Desert"] = 0
        if CANADA and u.get("kind") == "np":
            # Every Canadian national park has a trail network and campgrounds, mapped or not.
            tags["Hiking"] = max(tags.get("Hiking", 0), 7)
            tags["Camping"] = max(tags.get("Camping", 0), 6)
        if EUROPE and not WORLDNP:
            # Europe's national parks are walking country: marked trails everywhere, mapped or not.
            tags["Hiking"] = max(tags.get("Hiking", 0), 6)
        if HERITAGE:
            # A World Heritage site is there for its history, its nature, or both.
            if u.get("kind") in ("outdoor", "mixed"):
                tags["History"] = max(tags.get("History", 0), 8)
                if re.search(r"indigenous|aboriginal|first nations|native american|pre-hispanic|pre-columbian|"
                             r"\b(maya|mayan|inca|aztec|olmec|zapotec|pueblo|ancestral|san people|maori|ainu)\b|"
                             r"rock art|petroglyph|tribal|traditional owners", hay, re.I):
                    tags["Indigenous history and culture"] = max(tags.get("Indigenous history and culture", 0), 7)
            if u.get("kind") in ("natural", "mixed"):
                tags["Hiking"] = max(tags.get("Hiking", 0), 5)
                tags["Wildlife"] = max(tags.get("Wildlife", 0), 6)
        hand = HAND_SCORES.get(f"{u['name']} ({u['state']})") or HAND_SCORES.get(u["name"])
        if hand:  # hand scores for national parks always win
            tags = dict(hand)
        if CANADA and u.get("kind") == "nhs":
            tags["History"] = max(tags.get("History", 0), 7)
        subs = {k: v for k, v in subs.items() if tags.get(k.split("/", 1)[0])}
        sm = g.simplify(SIMPLIFY, preserve_topology=True)
        if sm.geom_type == "MultiPolygon":
            parts = [x for x in sm.geoms if x.area > SIMPLIFY * SIMPLIFY * 2]
            if parts:
                sm = MultiPolygon(parts)
        if sm.is_empty:
            sm = g
        gj = mapping(sm)
        label = u["designation"] if CANADA or EUROPE or HERITAGE else plain_designation(u["name"], u["designation"])
        dsg = label if label.startswith("Québec") else label.lower()
        size = f" of about {u['acres']:,} acres" if u["acres"] else ""
        summary = short_summary(desc) if desc else (
            f"A {dsg}{size} in {'the ' if u['state'] in ('GBR', 'NLD', 'IMN', 'FRO') else ''}{STATE_NAMES.get(u['state'], u['state'])}"
            + (f", run by {u['manager']}." if u["manager"] and u["manager"].lower() != "unknown" else "."))
        kind = u.get("kind")
        typ, agency = ("Famous Place", "FAME") if u.get("kind") == "landmark" else \
            ("World Heritage Site", "WHS") if HERITAGE else \
            ("State Park", "STATE") if not CANADA and not EUROPE else ("National Park", "WNP" if WORLDNP else "EUNP") if EUROPE else {
            "np": ("National Park", "PC"), "nhs": ("Historic Site or Park", "PC"), "pc": ("Other", "PC")}.get(
            kind, ("Provincial Park", "STATE"))
        states = u.get("states") or [u["state"]]
        out.append({
            "id": u["id"], "name": u["name"], "designation": label, "type": typ,
            "agency": agency, "states": states,
            # Outside the US, Canada and Europe: the world region the country is in (South America, Eastern Asia...).
            "regions": regions_for(states) or ([WORLD[u["country"]]["r"]] if u.get("country") in WORLD else []),
            **({"country": "CA"} if CANADA else {"country": u["country"]} if EUROPE or HERITAGE else {}),
            "lat": u["lat"], "lon": u["lon"], "bbox": u["bbox"], "hasBoundary": not u.get("point"),
            "url": wk.get("url") or u.get("unesco_url"), "summary": summary, "summarySource": src,
            "tags": {slug_tag(t): v for t, v in tags.items() if v},
            "basis": {slug_tag(t): [lab, v] for t, (lab, v) in basis.items() if tags.get(t) and v},
            "subs": {sub_slug(k): v for k, v in subs.items() if v},
            "trailheads": kinds["trailhead"], "locations": chosen, "acres": u["acres"],
            # Lowest and highest ground in meters (Europe's weather picks a station near where visitors stay).
            **({"elev": [round(lo_hi[0]), round(lo_hi[1])]} if (EUROPE or HERITAGE) and lo_hi else {}),
            **({"whs": u["unesco_url"], "whsKind": u["kind"], **({"danger": True} if u.get("danger") else {})}
               if HERITAGE and u.get("unesco_url") else {}),
        })
        if not u.get("point"):
            feats.append({"type": "Feature", "properties": {"id": u["id"]},
                          "geometry": {"type": gj["type"], "coordinates": round_coords(gj["coordinates"])}})
        # Wikipedia's lead image, unless it's a map or a flag; then a photo from find_photos.py, or UNESCO's own.
        wiki_img = [{"u": wk["img"], "t": u["name"], "c": "Wikipedia"}] if (wk.get("img") or "").startswith("https://") else []
        pics = pick_photos(u["id"], wiki_img)
        if not pics and HERITAGE and (u.get("unesco_img") or "").startswith("https://"):
            pics = [{"u": u["unesco_img"], "t": u["name"], "c": "UNESCO"}]
        if pics:
            photos[u["id"]] = pics
    source = "CPCAD (Environment and Climate Change Canada), Parks Canada" if CANADA else \
        "Wikidata, World Database on Protected Areas (UNEP-WCMC)" if EUROPE else \
        "UNESCO World Heritage Centre, Wikidata, WDPA (UNEP-WCMC)" if HERITAGE else "PAD-US 4.1 (USGS)"
    extra = {}
    if HERITAGE and (RAW / "same_as_parks.json").exists():
        # Parks already in the app that are World Heritage sites (Yellowstone, Banff...): the app marks them.
        extra["existing"] = json.loads((RAW / "same_as_parks.json").read_text())
    OUT.write_text(json.dumps({"source": source + ", Wikipedia, OpenStreetMap", "parks": out, **extra},
                              separators=(",", ":"), ensure_ascii=False))
    OUT_BOUNDS.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    OUT_PHOTOS.write_text(json.dumps(photos, separators=(",", ":")))
    print(f"Wrote {len(out)} state areas ({sum(1 for x in out if x['summarySource'])} with Wikipedia), "
          f"outlines {OUT_BOUNDS.stat().st_size // 1024} KB, photos {len(photos)}")


if __name__ == "__main__":
    main_units() if "--units" in sys.argv else main()
