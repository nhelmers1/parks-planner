"""Download every NPS unit from the NPS Data API into data/raw/nps_parks.json.

The API key is read from the NPS_API_KEY environment variable. On GitHub it
comes from the repository secret of the same name, so it never appears in
the code or in the saved data.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://developer.nps.gov/api/v1/parks"
PAGE_SIZE = 500
OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "nps_parks.json"


def fetch_page(key: str, start: int) -> dict:
    url = f"{API}?limit={PAGE_SIZE}&start={start}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "parks-planner"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


def main() -> int:
    key = os.environ.get("NPS_API_KEY", "").strip()
    if not key:
        print("NPS_API_KEY is not set.", file=sys.stderr)
        return 1

    parks, start, total = [], 0, None
    while total is None or start < total:
        page = fetch_page(key, start)
        total = int(page["total"])
        batch = page["data"]
        if not batch:
            break
        parks.extend(batch)
        start += len(batch)
        print(f"Fetched {len(parks)} of {total}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": total,
        "data": parks,
    }, indent=1, ensure_ascii=False))
    print(f"Saved {len(parks)} parks to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
