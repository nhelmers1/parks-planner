"""Which picture a park gets, shared by build_state.py, build_lands.py and find_photos.py.

Wikipedia's lead image for a park is often a map, a flag, a logo or a portrait of whoever the
park is named after. pick() turns those down and uses the photo find_photos.py found instead
(data/found_photos.json), so a rebuild keeps the good pictures.
"""
import json
import re
import urllib.parse
from pathlib import Path

FOUND = Path(__file__).resolve().parent.parent / "data" / "found_photos.json"
REJECTS = FOUND.parent / "hand" / "photo_rejects.txt"
_L = r"(?<![a-zà-ž])"   # not in the middle of a word
_R = r"(?![a-zà-ž])"
BAD_NAME = re.compile(
    r"\.(svg|gif|pdf|djvu)(\.|$)|"
    + _L + r"(maps?|mapa|karte|karta|carte|térkép|locator|location|flag|bandera|logo|shield|coat of arms|emblem|"
    r"seal of|topo|watershed|basin map|portrait|diagram|satellite|landsat|iss0\d\d-e-\d+|world wind|from space|sentinel-?2|dam-id-us|lake-id-us)" + _R
    + r"|(river|sea|park|valley|bay|lake)maps?\d?(?![a-z])|^flmap|^mapa[a-z]|_topo\.|roman empire trajan", re.I)
# "Map" can also be what a photo of a trailhead board shows, and a "location" can be in a photo's caption.
OK_NAME = re.compile(r"map sign|locatie|on location", re.I)


def file_name(url):
    """The file's own name from a picture address: no size prefix, no underscores."""
    parts = url.split("?")[0].split("/")
    # A small copy sits in a folder named after the file (its own name can be just "960px-thumbnail.jpg").
    last = parts[-2] if "/thumb/" in url and len(parts) > 1 else parts[-1]
    name = urllib.parse.unquote(last).replace("_", " ")
    return re.sub(r"^(lossless-|lossy-)?(page\d+-)?\d+px-", "", name)


def looks_real(url, bad=()):
    """False for maps, flags, logos and portraits, going by the file name (or find_photos.py's list)."""
    if url.startswith("http") and "wikimedia.org" not in url:
        return True  # the park service, Recreation.gov and UNESCO send photos
    name = file_name(url)
    return name not in bad and (bool(OK_NAME.search(name)) or not BAD_NAME.search(name))


def load_found():
    d = json.loads(FOUND.read_text()) if FOUND.exists() else {}
    no = [x.strip().replace("_", " ") for x in REJECTS.read_text().splitlines() if x.strip() and x[0] != "#"]
    photos = {k: v for k, v in d.get("photos", {}).items() if file_name(v["u"]) not in no}
    return {"photos": photos, "bad": sorted({*d.get("bad", []), *no}), "tried": d.get("tried", {})}


_cache = None


def pick(pid, pics):
    """The pictures to show for a park: its own if they are real photos, else the one we found."""
    global _cache
    if _cache is None:
        _cache = load_found()
        _cache["badset"] = set(_cache["bad"])
    good = [p for p in pics if looks_real(p["u"], _cache["badset"])]
    if good:
        return good
    return [_cache["photos"][pid]] if pid in _cache["photos"] else []
