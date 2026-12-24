"""Canada's parks: outlines from CPCAD (Canadian Protected and Conserved Areas Database,
Environment and Climate Change Canada, Open Government Licence - Canada) and the
locations of national historic sites run by Parks Canada.

Downloads every national park and provincial or territorial park, plus other
government-run protected areas of 400+ hectares (1,000 acres); the build keeps
those only if they have their own Wikipedia article.
Saved to data/raw/canada/cpcad.json and nhs.json. Runs on GitHub Actions.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "canada"
CPCAD = "https://services6.arcgis.com/qbvcda5wBEAxsCzs/arcgis/rest/services/Protected_Conserved_Area/FeatureServer/0/query"
NHS = "https://services.arcgis.com/As5CFN3ThbQpy8Ph/ArcGIS/rest/services/ParksCanadaRevised/FeatureServer/0/query"
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}

# Designations that are parks people visit: always kept.
PARK_TYPES = ["National Park", "National Marine Park", "National Urban Park", "National Marine Conservation Area",
              "Provincial Park", "A - Park", "B - Park", "C - Park", "Quebec's national park",
              "Quebec's national park reserve", "Wildland Provincial Park", "Territorial Park",
              "Territorial Park - Historic Park", "Provincial Recreation Area", "Recreation Park",
              "Natural Environment Park", "Historic Park", "Wilderness Park", "Marine Park", "Recreation Area",
              "Park Reserve", "Conservation Park", "Wildlife Park", "Ecological Reserve / Provincial Park"]
# Other protected land: kept only if big and (in the build) notable enough for its own article.
OTHER_TYPES = ["Conservancy", "Wilderness Area", "Protected Area", "Conservation Reserve", "Protected Natural Area",
               "Natural Area", "Provincially Owned Natural Area", "Wilderness Reserve", "Special Management Area",
               "Provincial Forest", "Canadian Landmark", "Biodiversity reserve", "Indigenous and Territorial Protected Area",
               "Muskwa-Kechika Special Wildland Areas", "Protected Area - Far North", "Nature Reserve"]
q = lambda xs: ",".join("'" + x.replace("'", "''") + "'" for x in xs)
WHERE = (f"TYPE_E IN ({q(PARK_TYPES)}) OR (TYPE_E IN ({q(OTHER_TYPES)}) AND OWNER_TYPE IN (1,2) "
         f"AND BIOME='T' AND O_AREA_HA>=400)")
FIELDS = "NAME_E,TYPE_E,LOC,O_AREA_HA,OWNER_TYPE,OWNER_E,MGMT_E,ESTYEAR,STATUS,BIOME"


def get(url, params, tries=5):
    full = url + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers=UA), timeout=300) as r:
                d = json.loads(r.read())
            if "error" in d:
                raise RuntimeError(str(d["error"])[:200])
            return d
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print("  retry", i + 1, err, flush=True)
            time.sleep(15 * (i + 1))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    feats, offset, page = [], 0, 200
    while True:
        d = get(CPCAD, {"where": WHERE, "outFields": FIELDS, "returnGeometry": "true", "outSR": 4326, "f": "geojson",
                        "maxAllowableOffset": 0.0008, "geometryPrecision": 4, "resultOffset": offset,
                        "resultRecordCount": page, "orderByFields": "OBJECTID"})
        got = d.get("features", [])
        feats += [f for f in got if f.get("geometry")]
        print(f"  {len(feats)} areas so far", flush=True)
        if not got or (len(got) < page and not d.get("exceededTransferLimit")
                       and not d.get("properties", {}).get("exceededTransferLimit")):
            break
        offset += len(got)
    (RAW / "cpcad.json").write_text(json.dumps({"type": "FeatureCollection", "features": feats,
                                                "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                                               separators=(",", ":"), ensure_ascii=False))
    print(f"Saved {len(feats)} areas, {(RAW / 'cpcad.json').stat().st_size // 1024} KB")
    d = get(NHS, {"where": "1=1", "outFields": "NAME,TOWN,PROV,ADMINISTRA,DESIGNATIO,LATITUDE__,LONGITUDE",
                  "returnGeometry": "false", "resultRecordCount": 2000, "f": "json"})
    sites = [f["attributes"] for f in d.get("features", [])]
    (RAW / "nhs.json").write_text(json.dumps(sites, separators=(",", ":"), ensure_ascii=False))
    print(f"Saved {len(sites)} historic sites")


if __name__ == "__main__":
    main()
