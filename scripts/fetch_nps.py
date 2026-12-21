"""Download park data from the NPS Data API into data/raw/.

Saves three files:
  nps_parks.json          every park, full record
  nps_visitorcenters.json visitor centers, trimmed to the fields we use
  nps_places.json         places (trailheads, viewpoints, sites), trimmed

The API key is read from the NPS_API_KEY environment variable. On GitHub it
comes from the repository secret of the same name, so it never appears in
the code or in the saved data.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://developer.nps.gov/api/v1"
PAGE_SIZE = 500
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def fetch_page(key: str, endpoint: str, start: int) -> dict:
    url = f"{API}/{endpoint}?limit={PAGE_SIZE}&start={start}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "parks-planner"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as res:
                return json.load(res)
        except Exception as err:  # network hiccup: wait and retry
            if attempt == 3:
                raise
            print(f"  retrying {endpoint} at {start} after error: {err}")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch_all(key: str, endpoint: str) -> list:
    items, start, total = [], 0, None
    while total is None or start < total:
        page = fetch_page(key, endpoint, start)
        total = int(page["total"])
        batch = page["data"]
        if not batch:
            break
        items.extend(batch)
        start += len(batch)
        print(f"{endpoint}: {len(items)} of {total}")
    return items


def park_codes(item: dict) -> list:
    codes = [p.get("parkCode") for p in item.get("relatedParks", [])]
    if item.get("parkCode"):
        codes.extend(item["parkCode"].split(","))
    return sorted({c.strip() for c in codes if c and c.strip()})


def trim_visitor_center(v: dict) -> dict:
    return {
        "id": v.get("id"),
        "name": v.get("name"),
        "parkCodes": park_codes(v),
        "latitude": v.get("latitude"),
        "longitude": v.get("longitude"),
        "url": v.get("url"),
    }


def trim_place(p: dict) -> dict:
    return {
        "id": p.get("id"),
        "title": p.get("title"),
        "parkCodes": park_codes(p),
        "latitude": p.get("latitude"),
        "longitude": p.get("longitude"),
        "tags": p.get("tags", []),
        "listingDescription": p.get("listingDescription"),
        "url": p.get("url"),
        "isManagedByNps": p.get("isManagedByNps"),
        "isOpenToPublic": p.get("isOpenToPublic"),
    }


MILES_RE = __import__("re").compile(
    r"(\d+(?:\.\d+)?)[\s-]*(?:miles?|mi\.?)[\s-]*(?:\(?[\d.]+\s*km\)?\s*)?(round[\s-]?trip|roundtrip|loop|one[\s-]?way|out[\s-]and[\s-]back|hike|trail)",
    __import__("re").I)


def strip_html(text: str) -> str:
    import html
    import re
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def trim_hike(t: dict) -> dict:
    """A 'thing to do' that is a hike: name, time, distance when the text states it."""
    text = strip_html(f"{t.get('shortDescription') or ''} {t.get('longDescription') or ''}")
    m = MILES_RE.search(text)
    return {
        "id": t.get("id"),
        "title": t.get("title"),
        "parkCodes": park_codes({"relatedParks": t.get("relatedParks", [])}),
        "duration": t.get("duration"),
        "durationDescription": t.get("durationDescription"),
        "miles": float(m.group(1)) if m and 0.1 <= float(m.group(1)) <= 60 else None,
        "milesKind": m.group(2).lower().replace(" ", "-") if m else None,
        "short": strip_html(t.get("shortDescription"))[:300],
        "url": t.get("url"),
        "latitude": t.get("latitude"),
        "longitude": t.get("longitude"),
    }


def is_hike(t: dict) -> bool:
    names = {a.get("name", "").lower() for a in t.get("activities", [])}
    return bool(names & {"hiking", "backcountry hiking", "front-country hiking"})


def save(name: str, items: list) -> None:
    out = RAW / name
    out.write_text(json.dumps({
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": len(items),
        "data": items,
    }, indent=1, ensure_ascii=False))
    print(f"Saved {len(items)} records to {out}")


def main() -> int:
    key = os.environ.get("NPS_API_KEY", "").strip()
    if not key:
        print("NPS_API_KEY is not set.", file=sys.stderr)
        return 1
    RAW.mkdir(parents=True, exist_ok=True)

    save("nps_parks.json", fetch_all(key, "parks"))
    save("nps_visitorcenters.json", [trim_visitor_center(v) for v in fetch_all(key, "visitorcenters")])
    save("nps_places.json", [trim_place(p) for p in fetch_all(key, "places")])
    todo = fetch_all(key, "thingstodo")
    if todo:
        print("thingstodo sample keys:", sorted(todo[0].keys()))
    save("nps_hikes.json", [trim_hike(t) for t in todo if is_hike(t)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
