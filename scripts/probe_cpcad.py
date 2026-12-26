"""One-off: national park designations per European country in WDPA."""
import json, urllib.parse, urllib.request
def get(url, p=None):
    if p: url += "?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner/1.0"}), timeout=180) as r:
        return json.loads(r.read())
B = "https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/The_World_Database_of_Protected_Areas/MapServer/1"
def grp(flds, w):
    d = get(f"{B}/query", {"where": w, "groupByFieldsForStatistics": ",".join(flds), "f": "json",
        "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "objectid", "outStatisticFieldName": "n"}])})
    if "error" in d: return d["error"]
    return sorted((tuple(f["attributes"].get(x) for x in flds) + (f["attributes"]["n"],) for f in d["features"]), key=lambda x: -x[-1])
for c in ["ITA","ESP","CHE","IRL","NLD","DNK","LTU","UKR","POL","FRA","DEU","GBR","EST","LVA","GRC","CZE","SVK","PRT","XKX","LUX","CYP","BEL"]:
    r = grp(["desig", "desig_eng"], f"iso3 = '{c}'")
    print(c, r if isinstance(r, dict) else [x for x in r if any(k in (str(x[0]) + str(x[1])).lower() for k in ("nation", "nazion", "nacion", "narod", "rodow", "rahvus", "nacion", "nacional", "nationa", "εθνικ", "národ", "parc", "park"))][:25])
s = get(f"{B}/query", {"where": "iso3='EST' AND desig_eng LIKE '%ational%'", "outFields": "name,desig_eng,site_pid,site_id", "returnGeometry": "false", "resultRecordCount": 12, "f": "json"})
print("EST sample", json.dumps([f["attributes"] for f in s.get("features", [])], ensure_ascii=False)[:1500])
