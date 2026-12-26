"""One-off: Europe's national parks in the official WDPA (UNEP-WCMC) server."""
import json, urllib.parse, urllib.request
def get(url, p=None):
    if p: url += "?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner/1.0"}), timeout=180) as r:
        return json.loads(r.read())
B = "https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/The_World_Database_of_Protected_Areas/MapServer"
m = get(B, {"f": "json"})
print("layers", [(l["id"], l["name"]) for l in m.get("layers", [])])
print("maxRecordCount", m.get("maxRecordCount"), "caps", m.get("capabilities"))
EU = ["ALB","AND","AUT","BEL","BIH","BGR","HRV","CYP","CZE","DNK","EST","FIN","FRA","DEU","GRC","HUN","ISL","IRL","ITA","XKX","LVA","LIE","LTU","LUX","MLT","MDA","MNE","NLD","MKD","NOR","POL","PRT","ROU","SMR","SRB","SVK","SVN","ESP","SWE","CHE","UKR","GBR","BLR","MCO","FRO"]
for l in m.get("layers", []):
    lm = get(f"{B}/{l['id']}", {"f": "json"})
    fields = [f["name"] for f in lm.get("fields", [])]
    print(l["id"], l["name"], lm.get("geometryType"), fields)
    if lm.get("geometryType") != "esriGeometryPolygon": continue
    iso = next((f for f in fields if f.lower() in ("iso3", "parent_iso3", "parent_iso")), None)
    des = next((f for f in fields if f.lower() == "desig_eng"), None)
    where = f"{iso} IN ({','.join(repr(c) for c in EU)})"
    def grp(fld, w):
        d = get(f"{B}/{l['id']}/query", {"where": w, "groupByFieldsForStatistics": fld, "f": "json",
            "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": fields[0], "outStatisticFieldName": "n"}])})
        if "error" in d: return d["error"]
        return sorted(((f["attributes"].get(fld), f["attributes"].get("n")) for f in d["features"]), key=lambda x: -(x[1] or 0))
    r = grp(des, where + f" AND LOWER({des}) LIKE '%national park%'")
    print("NP desigs", r if isinstance(r, dict) else (len(r), r[:60]))
    r = grp(iso, where + f" AND LOWER({des}) LIKE '%national park%'")
    print("by country", r if isinstance(r, dict) else (len(r), sum(x[1] for x in r), r))
    for nm in ["Plitvi", "Triglav", "Lake District", "Vatnaj", "Gran Paradiso", "Ordesa", "Swiss", "Dolomiti", "Peak District", "Jotunheimen"]:
        s = get(f"{B}/{l['id']}/query", {"where": f"NAME LIKE '%{nm}%' AND {where}", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 4, "f": "json"})
        print(" ", nm, json.dumps([{k: v for k, v in f["attributes"].items() if k.upper() in ("NAME","ORIG_NAME","DESIG","DESIG_ENG","IUCN_CAT","ISO3","PARENT_ISO3","REP_AREA","GIS_AREA","STATUS","MARINE","WDPAID")} for f in s.get("features", [])], ensure_ascii=False)[:700], s.get("error"))
    break
