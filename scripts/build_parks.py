"""Turn the raw NPS download into the small data/parks.json the app reads.

Phase 0 version: basic fields only. Phase 1 adds cleanup (official units
only), boundaries, key locations, summaries and tags.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "nps_parks.json"
OUT = ROOT / "data" / "parks.json"


def to_float(value):
    try:
        return round(float(value), 5)
    except (TypeError, ValueError):
        return None


def main() -> int:
    raw = json.loads(RAW.read_text())
    parks = []
    for p in raw["data"]:
        parks.append({
            "id": p["parkCode"],
            "name": p["fullName"],
            "designation": p.get("designation") or None,
            "agency": "NPS",
            "states": [s for s in p.get("states", "").split(",") if s],
            "lat": to_float(p.get("latitude")),
            "lon": to_float(p.get("longitude")),
            "url": p.get("url"),
        })
    parks.sort(key=lambda x: x["name"])
    OUT.write_text(json.dumps({
        "generatedAt": raw["fetchedAt"],
        "source": "NPS Data API",
        "parks": parks,
    }, indent=1, ensure_ascii=False))
    print(f"Wrote {len(parks)} parks to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
