"""Download other public lands: national forests and grasslands, Forest Service
recreation areas and monuments, BLM monuments and conservation areas, and
wilderness areas (all agencies), plus Recreation.gov (RIDB) info for them.

Outlines come pre-simplified (about 200 m) from the agencies' public map
services. RIDB needs the RIDB_API_KEY secret. Everything is saved under
data/raw/lands/ for scripts/build_lands.py.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "lands"
EDW = "https://apps.fs.usda.gov/arcx/rest/services/EDW/"
LAYERS = {
    "usfs_forests": (EDW + "EDW_ForestSystemBoundaries_01/MapServer/0", "forestname,forestorgcode,gis_acres", 10),
    "usfs_grasslands": (EDW + "EDW_NationalGrassland_01/MapServer/0", "grasslandname,gis_acres", 10),
    "usfs_designated": (EDW + "EDW_OtherNationalDesignatedArea_01/MapServer/0", "areatype,areaname,fullname,gis_acres", 50),
    "blm_nlcs": ("https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_NLCS_NM_NCA_poly/MapServer/1",
                 "sma_code,STATE_ADMN,Label,NCA_NAME,NLCS_ID", 100),
    "wilderness": ("https://services1.arcgis.com/IAQQkLXctKHrf8Av/ArcGIS/rest/services/Designated_Wilderness/FeatureServer/0",
                   "NAME,STATE,WID,URL,ImagePath,Acreage,Descriptio,Agency,YearDesign", 100),
}


def get(url, params=None, headers=None, tries=4):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "parks-planner (personal project)", **(headers or {})})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  retry {i + 1} after {err}")
            time.sleep(5 * (i + 1))


def fetch_layer(name, url, fields, page):
    feats, offset = [], 0
    while True:
        d = get(url + "/query", {
            "where": "1=1", "outFields": fields, "returnGeometry": "true", "outSR": "4326",
            "maxAllowableOffset": "0.002", "geometryPrecision": "4", "f": "geojson",
            "resultOffset": offset, "resultRecordCount": page, "orderByFields": "OBJECTID" if "OBJECTID" in fields else "",
        })
        got = d.get("features", [])
        feats += got
        print(f"  {name}: {len(feats)}")
        if len(got) < page:
            break
        offset += page
    (OUT / f"{name}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    print(f"{name}: {len(feats)} features, {(OUT / f'{name}.geojson').stat().st_size // 1024} KB")


def fetch_ridb(kind, key, full):
    h = {"apikey": key}
    rows, offset = [], 0
    while True:
        d = get(f"https://ridb.recreation.gov/api/v1/{kind}", {"limit": 50, "offset": offset, "full": "true" if full else "false"}, h)
        got = d.get("RECDATA", [])
        rows += got
        total = d["METADATA"]["RESULTS"]["TOTAL_COUNT"]
        offset += 50
        if offset % 2000 == 0:
            print(f"  {kind}: {len(rows)} / {total}")
        if not got or offset >= total:
            break
        time.sleep(0.15)
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    for name, (url, fields, page) in LAYERS.items():
        if only and name not in only:
            continue
        fetch_layer(name, url, fields, page)
    key = os.environ.get("RIDB_API_KEY")
    if key and (not only or "ridb" in only):
        rec = fetch_ridb("recareas", key, True)
        keep = []
        for r in rec:
            keep.append({
                "id": r["RecAreaID"], "name": r["RecAreaName"], "org": r.get("ParentOrgID"),
                "lat": r.get("RecAreaLatitude"), "lon": r.get("RecAreaLongitude"),
                "desc": r.get("RecAreaDescription") or "", "directions": r.get("RecAreaDirections") or "",
                "url": next((l["URL"] for l in r.get("LINK", []) if l.get("LinkType") == "Official Web Site"), None),
                "acts": [a.get("ActivityName") for a in r.get("ACTIVITY", [])],
                "media": [{"u": m.get("URL"), "t": m.get("Title") or "", "c": m.get("Credits") or ""}
                          for m in r.get("MEDIA", []) if m.get("MediaType") == "Image"][:5],
                "state": next((a.get("AddressStateCode") for a in r.get("RECAREAADDRESS", [])), None),
            })
        (OUT / "ridb_recareas.json").write_text(json.dumps(keep, separators=(",", ":"), ensure_ascii=False))
        print(f"ridb recareas: {len(keep)}")
        fac = fetch_ridb("facilities", key, False)
        keep = [{"id": f["FacilityID"], "name": f["FacilityName"], "type": f.get("FacilityTypeDescription"),
                 "lat": f.get("FacilityLatitude"), "lon": f.get("FacilityLongitude"), "rec": f.get("ParentRecAreaID"),
                 "org": f.get("ParentOrgID"), "reservable": f.get("Reservable")} for f in fac]
        (OUT / "ridb_facilities.json").write_text(json.dumps(keep, separators=(",", ":"), ensure_ascii=False))
        print(f"ridb facilities: {len(keep)}")
    (OUT / "fetched.json").write_text(json.dumps({"fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))


if __name__ == "__main__":
    main()
