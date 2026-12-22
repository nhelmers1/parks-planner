"""State parks (and notable other state-run areas) from PAD-US 4.1, the USGS map of protected land.

Downloads outlines for every state park, plus other state-run areas of 1,000+ acres
(recreation areas, natural areas, forest preserves...); the build keeps those only
if they have their own Wikipedia article. Saved to data/raw/state/padus_state.json.
Runs on GitHub Actions (the USGS servers aren't reachable from everywhere).
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "state" / "padus_state.json"
BASE = "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Fee_Managers_PADUS/FeatureServer/0/query"
OTHER = "('SREC','SOTH','SCA','SHCA','SRMA','SW','SHRA')"
WHERE = (f"Mang_Type='STAT' AND Pub_Access<>'XA' AND (Des_Tp='SP' OR (Des_Tp IN {OTHER} AND GIS_Acres>=1000))")
FIELDS = "Unit_Nm,Loc_Nm,Des_Tp,Loc_Ds,State_Nm,GIS_Acres,Pub_Access,Loc_Mang,Mang_Name,Date_Est"


def get(params, tries=4):
    url = BASE + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "parks-planner (personal trip planner)"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print("  retry", i + 1, err)
            time.sleep(10 * (i + 1))


def main():
    feats, offset = [], 0
    while True:
        d = get({"where": WHERE, "outFields": FIELDS, "returnGeometry": "true", "outSR": 4326, "f": "geojson",
                 "maxAllowableOffset": 0.0008, "geometryPrecision": 4, "resultOffset": offset, "resultRecordCount": 1000,
                 "orderByFields": "OBJECTID"})
        got = d.get("features", [])
        feats += [f for f in got if f.get("geometry")]
        print(f"  {len(feats)} areas so far")
        if len(got) < 1000 and not d.get("properties", {}).get("exceededTransferLimit") and not d.get("exceededTransferLimit"):
            break
        offset += len(got)
        if not got:
            break
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "features": feats}, separators=(",", ":")))
    print(f"Saved {len(feats)} areas, {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
