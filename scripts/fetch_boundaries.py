"""Download NPS unit boundaries from the NPS Land Resources Division service.

The outlines are simplified on the server (about 100 m tolerance) so the
file stays small enough for a phone. Saved to data/raw/nps_boundaries.geojson.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

LAYER = ("https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/"
         "NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2/query")
FIELDS = "UNIT_CODE,UNIT_NAME,UNIT_TYPE,STATE,REGION,PARKNAME"
PAGE = 100
OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "nps_boundaries.geojson"


def query(offset: int) -> dict:
    params = {
        "where": "1=1",
        "outFields": FIELDS,
        "outSR": "4326",
        "f": "geojson",
        "maxAllowableOffset": "0.001",
        "geometryPrecision": "4",
        "orderByFields": "OBJECTID",
        "resultOffset": str(offset),
        "resultRecordCount": str(PAGE),
    }
    url = f"{LAYER}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "parks-planner"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as res:
                return json.load(res)
        except Exception as err:
            if attempt == 3:
                raise
            print(f"  retrying at {offset} after error: {err}")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def main() -> int:
    features, offset = [], 0
    while True:
        page = query(offset)
        if "error" in page:
            print(page["error"], file=sys.stderr)
            return 1
        batch = page.get("features", [])
        features.extend(batch)
        print(f"boundaries: {len(features)}")
        if len(batch) < PAGE:
            break
        offset += PAGE
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    print(f"Saved {len(features)} boundaries to {OUT} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
