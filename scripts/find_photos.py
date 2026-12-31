"""Real photos for parks that have none, or only a map, flag, logo or portrait (runs on GitHub Actions).

  python scripts/find_photos.py [seconds] [dataset ...]   # look up, save data/found_photos.json, apply
  python scripts/find_photos.py --apply                   # only put the found photos in the app's files

Looks in order at the park's main picture on Wikidata, its Wikimedia Commons category (Wikidata's, or
one with the park's name), the pictures in its Wikipedia article, and a Commons search for its name. A photo from a category or a search must
name the park, and be in the right state or country. It picks up where it left off; parks with nothing
found are tried again after 90 days.
"""
import collections
import datetime
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from photo_check import FOUND, file_name, load_found, looks_real, pick  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
SETS = {"europe": "europe_parks", "world": "world_parks", "canada": "canada_parks", "nps": "parks",
        "heritage": "heritage_parks", "lands": "lands", "state": "state_parks"}
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner; python-urllib)"}
WP, WD, CO = ("https://en.wikipedia.org/w/api.php", "https://query.wikidata.org/sparql",
              "https://commons.wikimedia.org/w/api.php")
RETRY_DAYS = 90
BAD_CATS = re.compile(r"\b(maps?|locator|flags?|logos?|coats? of arms|seals|diagrams?|portraits?|satellite|landsat|"
                      r"sentinel-2|topographic|floor plans?|documents|postage stamps)\b", re.I)
WEAK = re.compile(r"\b(signs?|signage|plaque|parking|toilets?|restroom|highway|road|bus|car|train|bridge|museum|building|"
                  r"interior|office|visitor cent(?:er|re)|information cent(?:er|re)|statue|people|group|team|ceremony|visit|president|minister|meeting|poster|"
                  r"fossil|skeleton|bird|butterfly|moth|beetle|spider|insect|snake|frog|lizard|mushroom|fungus|"
                  r"flower|orchid|leaf|leaves|seedling|squirrel|skull|egg|nest|closeup|close-up|macro|detail|"
                  r"drawing|painting|engraving|lithograph|stamp|postcard|model|aerial|iss|nasa|collage|screenshot)\b", re.I)
GOOD = re.compile(r"\b(view|panorama|landscape|lakes?|mountains?|mount|peaks?|valley|canyon|gorge|falls|waterfall|beach|"
                  r"coast|cliffs?|forest|river|creek|trail|dunes?|glacier|island|bay|sunset|sunrise|overlook|summit|ridge|"
                  r"wilderness|meadow|marsh|shore|ruins|temple|castle|fort)\b", re.I)
DESIGNATION = re.compile(r"\b(park|forest|grassland|wilderness|monument|preserve|reserve|refuge|recreation|historic|"
                         r"natural area|state beach|conservation area|sanctuary)\b", re.I)
WILD_CATS = re.compile(r"inaturalist|flora of|fauna of|\b(plants|animals|birds|insects|fungi|mammals|reptiles) of\b|"
                       r"taken with|species|herbarium|people of|people in", re.I)


def plain(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def get(url, **params):
    """One polite request at a time, waiting when the server asks for it."""
    params = {"format": "json", **({} if url == WD else {"formatversion": 2, "maxlag": 5}), **params}
    why = ""
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers=UA)
    for turn in range(6):
        wait = 5 * 2 ** turn
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
            if "error" not in d:
                time.sleep(1)
                return d
            if d["error"].get("code") not in ("maxlag", "ratelimited") and "too busy" not in (d["error"].get("info") or ""):
                raise RuntimeError(d["error"].get("info"))
            why = d["error"].get("info")
            if "too busy" in (why or "") and turn >= 2:
                raise Busy(why)
        except urllib.error.HTTPError as err:
            if err.code not in (429, 500, 502, 503, 504):
                raise
            why = f"HTTP {err.code}"
            wait = max(wait, int(err.headers.get("Retry-After") or 0) + 1)
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as err:
            why = str(err)
        print(f"  waiting {min(wait, 600)}s for {urllib.parse.urlparse(url).netloc}: {why}", flush=True)
        time.sleep(min(wait, 600))
    raise RuntimeError(f"no answer from {url}: {why}")


def chunks(seq, n=50):
    seq = list(seq)
    return [seq[i:i + n] for i in range(0, len(seq), n)]


INFO = {"prop": "imageinfo|categories|coordinates", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 960,
        "iiextmetadatafilter": "Artist|LicenseShortName|ImageDescription|DateTimeOriginal", "cllimit": "max",
        "clshow": "!hidden", "colimit": "max"}


def files(**query):
    """Commons files with what's needed to judge and credit them."""
    pages, more = {}, {}
    for _ in range(4):
        d = get(CO, action="query", **INFO, **query, **more)
        for pg in d.get("query", {}).get("pages", []):
            old = pages.setdefault(pg["title"], pg)
            if old is not pg:
                for k in ("categories", "imageinfo", "coordinates"):
                    if pg.get(k) and not (k != "categories" and old.get(k)):
                        old[k] = (old.get(k) or []) + pg[k]
        more = {k: v for k, v in d.get("continue", {}).items() if k != "continue"}
        # Only finish describing these files; don't walk on to the next page of a big category.
        if not more or any(k.startswith("g") for k in more):
            break
    return [p for p in pages.values() if p.get("imageinfo")]


def cats(f):
    return " | ".join(c["title"].split(":", 1)[-1] for c in f.get("categories") or [])


def meta(f, key):
    v = (f["imageinfo"][0].get("extmetadata") or {}).get(key, {}).get("value", "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(v)))).strip()


def real(f, bad):
    ii = f["imageinfo"][0]
    name = file_name(ii["url"])
    if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp") or not looks_real(ii["url"], bad):
        return False
    if BAD_CATS.search(cats(f)):
        return False
    return ii.get("mime") != "image/png" or ii["width"] >= 1200 or bool(GOOD.search(name))


def about(f, park, strict):
    """Is the photo of this park? The name has to be there, and (strict) the state or country, or the spot."""
    title = plain(file_name(f["imageinfo"][0]["url"]))
    text = " ".join([title, plain(meta(f, "ImageDescription")), plain(cats(f))])
    if not any(re.search(rf"\b{re.escape(k)}\b", text) for k in park["keys"]):
        return False
    for c in f.get("coordinates") or []:
        w, s, e, n = park["bbox"]
        if w - .1 <= c["lon"] <= e + .1 and s - .1 <= c["lat"] <= n + .1:
            return True
        return False  # it says where it was taken, and that's somewhere else
    if not strict:
        return True
    return any(re.search(rf"\b{re.escape(plain(x))}\b", text) for x in park["where"])


def score(f, park):
    ii, name, c = f["imageinfo"][0], file_name(f["imageinfo"][0]["url"]), cats(f)
    ratio = ii["width"] / max(1, ii["height"])
    s = 3 if 1.2 <= ratio <= 2 else 1 if 1 <= ratio < 1.2 or 2 < ratio <= 2.8 else -3
    s += 2 if ii["width"] >= 1600 else 0 if ii["width"] >= 900 else -4
    s += 3 if any(k in plain(name) for k in park["keys"]) else 0
    s += 2 if GOOD.search(name) else 0
    s -= 5 if WEAK.search(name) else 0
    s -= 5 if WILD_CATS.search(c) else 0
    s -= 8 if re.search(r"\bsigns?\b|information boards", c + " " + meta(f, "ImageDescription"), re.I) else 0
    s += 4 if re.search(r"featured pictures|quality images|valued images", c, re.I) else 0
    year = re.search(r"\b(1[89]\d\d|20\d\d)\b", meta(f, "DateTimeOriginal"))
    s -= 6 if year and int(year.group(1)) < 1980 else 0
    return s


def entry(f, park):
    ii = f["imageinfo"][0]
    who = meta(f, "Artist") or "unknown"
    who = who if len(who) <= 60 else who[:57].rstrip() + "..."
    return {"u": (ii.get("thumburl") or ii["url"]).split("?")[0], "t": park["name"],
            "c": ", ".join(x for x in (who, meta(f, "LicenseShortName"), "Wikimedia Commons") if x)}


def best(found, park, bad, strict, floor=2):
    ok = [f for f in found if real(f, bad) and about(f, park, strict)]
    ok.sort(key=lambda f: (-score(f, park), f["title"]))
    return entry(ok[0], park) if ok and score(ok[0], park) >= floor else None


def keys_for(name, title):
    """Ways the park's name can show up in a photo's title. A one-word name keeps its designation."""
    out = set()
    for n in (name, title):
        n = plain(re.sub(r"\(.*?\)", " ", n or ""))
        if not n:
            continue
        out.add(n)
    return [k for k in out if len(k) >= 6]


def check_shown(parks, shown, state):
    """Ask Commons about every Wikipedia picture in the app: catches maps the file name doesn't give away."""
    names = {}
    for pid in parks:
        for p in shown.get(pid, [])[:1]:
            if "wikimedia.org" in p["u"]:
                names.setdefault(file_name(p["u"]), pid)
    todo = [n for n in names if looks_real("x/" + urllib.parse.quote(n), state["bad"]) and n not in state["checked"]]
    print(f"checking {len(todo)} pictures already in the app", flush=True)
    for part in chunks(todo):
        for f in files(titles="|".join("File:" + n for n in part)):
            c = cats(f)
            # A photo can sit in a category like "Flags of..." by the way; the main sign is having no photo-like ones.
            if BAD_CATS.search(c) and f["imageinfo"][0].get("mime") != "image/jpeg" or \
                    re.search(r"\b(maps of|locator maps|flags of|logos of|portrait photographs|portraits of)\b", c, re.I):
                state["bad"].append(f["title"].split(":", 1)[1])
        state["checked"].update(part)


def article_info(parks):
    """Wikidata number, main picture, Commons category and article pictures for parks with an article."""
    by_title = {}
    for p in parks:
        m = re.match(r"https://en\.wikipedia\.org/wiki/([^#?]+)", p["url"] or "")
        if m:
            p["title"] = urllib.parse.unquote(m.group(1)).replace("_", " ")
            by_title.setdefault(p["title"], []).append(p)
    for part in chunks(by_title):
        d = get(WP, action="query", titles="|".join(part), redirects=1, prop="pageprops", ppprop="wikibase_item")["query"]
        back = {}
        for r in d.get("normalized", []) + d.get("redirects", []):
            back.setdefault(r["to"], []).append(r["from"])
        for pg in d.get("pages", []):
            q = (pg.get("pageprops") or {}).get("wikibase_item")
            names, stack = set(), [pg["title"]]
            while stack:
                t = stack.pop()
                if t not in names:
                    names.add(t)
                    stack += back.get(t, [])
            for t in names:
                for p in by_title.get(t, []):
                    p["qid"] = p.get("qid") or q
    by_q = {}
    for p in parks:
        if p.get("qid"):
            by_q.setdefault(p["qid"], []).append(p)
    # One query for many places at once, as the park lists already do, instead of a request per handful.
    for part in chunks([q for q in by_q if re.fullmatch(r"Q\d+", q)], 150):
        q = ("SELECT ?i ?p18 ?p373 WHERE { VALUES ?i { " + " ".join("wd:" + x for x in part) + " } "
             "OPTIONAL { ?i wdt:P18 ?p18 } OPTIONAL { ?i wdt:P373 ?p373 } }")
        try:
            rows = get(WD, query=q)["results"]["bindings"]
        except RuntimeError as err:  # the other places to look still work without it
            print("  Wikidata skipped:", err, flush=True)
            continue
        for row in rows:
            for p in by_q[row["i"]["value"].rsplit("/", 1)[-1]]:
                for prop, val in (("p18", lambda v: urllib.parse.unquote(v.rsplit("/", 1)[-1])), ("p373", str)):
                    if prop in row and val(row[prop]["value"]) not in p.setdefault(prop, []):
                        p[prop].append(val(row[prop]["value"]))


def main_pictures(parks, bad):
    """Wikidata's main picture was chosen by hand for this very place, so it only has to be a real photo.
    Asked 50 at a time, which settles most parks with few requests. A sign or a visitor center is kept
    in mind (p["spare"]) for when nothing better turns up."""
    want = {}
    for p in parks:
        for x in (p.get("p18") or [])[:3]:
            want.setdefault("File:" + x.replace("_", " "), []).append(p)
    hits = {}
    for part in chunks(want):
        for f in files(titles="|".join(part)):
            for p in want.get(f["title"], []):
                if real(f, bad) and (p["id"] not in hits or score(f, p) > hits[p["id"]][0]):
                    hits[p["id"]] = (score(f, p), entry(f, p))
    for p in parks:
        if p["id"] in hits and hits[p["id"]][0] < 2:
            p["spare"] = hits.pop(p["id"])[1]
    return {k: v[1] for k, v in hits.items()}


def named_categories(parks):
    """Commons categories named after the parks, 50 names per request (a search per park is slow and often refused)."""
    want = {}
    for p in parks:
        if p.get("p373"):
            continue
        n = re.sub(r"[\[\]{}|#<>]", " ", p["name"]).strip()
        for t in [n] + [f"{n}{x}" for w in p["where"][:1] for x in (f", {w}", f" ({w})")]:
            want.setdefault("Category:" + t[0].upper() + t[1:], []).append(p)
    for part in chunks(want):
        d = get(CO, action="query", titles="|".join(part), prop="categoryinfo")["query"]
        back = {x["to"]: x["from"] for x in d.get("normalized", [])}
        for pg in d.get("pages", []):
            if (pg.get("categoryinfo") or {}).get("files"):
                for p in want.get(pg["title"]) or want.get(back.get(pg["title"]), []):
                    p.setdefault("named", []).append(pg["title"])


def article_pictures(parks, bad):
    """The pictures in each park's Wikipedia article, 20 articles at a time."""
    by_title = {}
    for p in parks:
        if p.get("title"):
            by_title.setdefault(p["title"], []).append(p)
    for part in chunks(by_title, 20):
        more = {}
        while True:
            d = get(WP, action="query", titles="|".join(part), redirects=1, prop="images", imlimit="max", **more)
            back = {r["to"]: r["from"] for r in d["query"].get("normalized", []) + d["query"].get("redirects", [])}
            for pg in d["query"].get("pages", []):
                t = pg["title"]
                while t not in by_title and t in back:
                    t = back[t]
                for p in by_title.get(t, []):
                    p.setdefault("images", []).extend(
                        i["title"] for i in pg.get("images", []) if looks_real(i["title"].replace(" ", "_"), bad))
            more = {k: v for k, v in d.get("continue", {}).items() if k != "continue"}
            if not more:
                break


class Busy(RuntimeError):
    pass


def look(p, bad, search=True):
    if p.get("p373"):
        fs = files(generator="categorymembers", gcmtitle="Category:" + p["p373"][0], gcmtype="file", gcmlimit=50)
        ok = sorted((f for f in fs if real(f, bad)), key=lambda f: (-score(f, p), f["title"]))
        if ok and score(ok[0], p) >= 2:
            return entry(ok[0], p)
    for title in p.get("named", []):
        # The same name can exist in two states: then the photo has to say which one, or where it was taken.
        fs = files(generator="categorymembers", gcmtitle=title, gcmtype="file", gcmlimit=50)
        hit = best(fs, p, bad, strict=not p["unique"] and title == "Category:" + p["name"])
        if hit:
            return hit
    if p.get("images"):
        hit = best(files(titles="|".join(p["images"][:50])), p, bad, strict=False)
        if hit:
            return hit
    if not search:
        raise Busy("search")
    q = re.sub(r'["()]', " ", p["name"])
    fs = files(generator="search", gsrsearch=f'"{q}" filetype:bitmap', gsrnamespace=6, gsrlimit=40)
    return best(fs, p, bad, strict=True) or p.get("spare")


def apply():
    for f in ["photos"] + [f"{k}_photos" for k in SETS if k != "nps"]:
        path, src = DATA / f"{f}.json", DATA / f"{SETS['nps' if f == 'photos' else f[:-7]]}.json"
        if not path.exists() or not src.exists():
            continue
        old = json.loads(path.read_text())
        new = {}
        units = DATA / "raw" / "heritage" / "units.json"
        unesco = {u["id"]: u.get("unesco_img") or "" for u in json.loads(units.read_text())} if f == "heritage_photos" else {}
        for p in json.loads(src.read_text())["parks"]:
            pics = pick(p["id"], old.get(p["id"], []))
            if not pics and unesco.get(p["id"], "").startswith("https://"):
                pics = [{"u": unesco[p["id"]], "t": p["name"], "c": "UNESCO"}]
            if pics:
                new[p["id"]] = pics
        ascii_only = f in ("state_photos", "canada_photos", "europe_photos", "heritage_photos", "world_photos")
        path.write_text(json.dumps(new, separators=(",", ":"), ensure_ascii=ascii_only))
        print(f"{f}: {len(old)} parks with a picture before, {len(new)} now")


def main():
    args = [a for a in sys.argv[1:] if a != "--apply"]
    if "--apply" in sys.argv:
        return apply()
    budget = float(args.pop(0)) if args and args[0].replace(".", "").isdigit() else 3 * 3600
    start = time.time()
    world = json.loads((DATA.parent / "scripts" / "data" / "world_countries.json").read_text())
    from build_state import STATE_NAMES as US, PROVINCE_NAMES
    names = {**{v["a3"]: v["n"] for v in world.values()}, **PROVINCE_NAMES, **US}
    state = load_found()
    raw = json.loads(FOUND.read_text()) if FOUND.exists() else {}
    state["checked"] = set(raw.get("checked", []))
    today = datetime.date.today()

    def save():
        FOUND.write_text(json.dumps({"photos": state["photos"], "bad": sorted(set(state["bad"])), "tried": state["tried"],
                                     "checked": sorted(state["checked"])}, ensure_ascii=False, indent=0))

    count = collections.Counter(plain(p["name"]) for f in SETS.values() if (DATA / f"{f}.json").exists()
                                for p in json.loads((DATA / f"{f}.json").read_text())["parks"])
    for key in args or SETS:
        src = DATA / f"{SETS[key]}.json"
        ph = DATA / ("photos.json" if key == "nps" else f"{key}_photos.json")
        if not src.exists() or not ph.exists():
            continue
        parks = {p["id"]: p for p in json.loads(src.read_text())["parks"]}
        shown = json.loads(ph.read_text())
        print(f"== {key}: {len(parks)} parks", flush=True)
        check_shown(parks, shown, state)
        qids = {}
        units = DATA / "raw" / key / "units.json"
        if units.exists():
            qids = {u["id"]: u.get("qid") for u in json.loads(units.read_text())}
        bad = set(state["bad"])
        todo = []
        for pid, p in parks.items():
            if any(looks_real(x["u"], bad) for x in shown.get(pid, [])) or pid in state["photos"]:
                continue
            if pid in state["tried"] and (today - datetime.date.fromisoformat(state["tried"][pid])).days < RETRY_DAYS:
                continue
            todo.append({"id": pid, "name": p["name"], "url": p.get("url"), "bbox": p.get("bbox") or
                         [p["lon"] - .1, p["lat"] - .1, p["lon"] + .1, p["lat"] + .1], "qid": qids.get(pid),
                         "unique": count[plain(p["name"])] == 1 and bool(DESIGNATION.search(p["name"])),
                         "where": [names[s] for s in p.get("states") or [] if s in names]})
        print(f"{len(todo)} without a real photo", flush=True)
        todo.sort(key=lambda p: "national park" not in p["name"].lower())
        article_info(todo)
        for p in todo:
            p["keys"] = keys_for(p["name"], p.get("title"))
        easy = main_pictures(todo, bad)
        state["photos"].update(easy)
        for pid in easy:
            state["tried"].pop(pid, None)
        save()
        print(f"{len(easy)} from Wikidata's main picture", flush=True)
        todo = [p for p in todo if p["id"] not in easy]
        article_pictures(todo, bad)
        named_categories(todo)
        print(f"{sum(1 for p in todo if p.get('named') or p.get('p373'))} have a Commons category", flush=True)
        busy = 0
        todo.sort(key=lambda p: not (p.get("named") or p.get("p373") or p.get("images")))
        hits = 0
        for i, p in enumerate(todo):
            if time.time() - start > budget:
                print("time budget reached", flush=True)
                break
            try:
                hit = look(p, bad, search=busy < 3)
                busy = 0 if busy < 3 else busy
            except Busy:  # the search is overloaded: after three in a row, leave it for the next run
                busy += 1
                if busy == 3:
                    print("  search is overloaded, going on without it", flush=True)
                hit = p.get("spare")
                if not hit:
                    continue
            except Exception as err:  # noqa: BLE001  (try this one again next time)
                print("  failed:", p["name"], err, flush=True)
                continue
            if hit:
                state["photos"][p["id"]] = hit
                state["tried"].pop(p["id"], None)
                hits += 1
            else:
                state["tried"][p["id"]] = today.isoformat()
            if i % 25 == 24:
                save()
                print(f"  {i + 1}/{len(todo)}, found {hits}", flush=True)
        save()
        print(f"{key}: then found {hits} of {len(todo)}", flush=True)
    apply()


if __name__ == "__main__":
    main()
