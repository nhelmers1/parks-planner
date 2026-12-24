"""One-off look at Canada's protected areas database (CPCAD): fields and counts by type and owner."""
import json, urllib.parse, urllib.request
CANDIDATES = [
    "https://services6.arcgis.com/qbvcda5wBEAxsCzs/arcgis/rest/services/Protected_Conserved_Area/FeatureServer/0",
    "https://maps-cartes.ec.gc.ca/arcgis/rest/services/CWS_SCF/CPCAD/MapServer/0",
]
def get(url, params):
    url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner"}), timeout=120) as r:
        return json.loads(r.read())
for base in CANDIDATES:
    print("=====", base)
    try:
        meta = get(base, {"f": "json"})
    except Exception as e:
        print("failed", e); continue
    print("name:", meta.get("name"), "maxRecordCount:", meta.get("maxRecordCount"), "geom:", meta.get("geometryType"))
    fields = [f["name"] for f in meta.get("fields", [])]
    print("fields:", fields)
    n = get(base + "/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})
    print("count:", n)
    for fld in ["TYPE_E", "OWNER_TYPE", "MGMT_E", "LOC_E", "IUCN_CAT", "BIOME", "PA_OECM_DF", "OWNER_E"]:
        if fld not in fields:
            continue
        try:
            d = get(base + "/query", {"where": "1=1", "groupByFieldsForStatistics": fld, "f": "json",
                                      "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": fields[0], "outStatisticFieldName": "n"}])})
            rows = sorted(((f["attributes"].get(fld), f["attributes"].get("n")) for f in d.get("features", [])), key=lambda x: -(x[1] or 0))
            print(fld, len(rows), rows[:60], d.get("error"))
        except Exception as e:
            print("group failed", fld, e)
    d = get(base + "/query", {"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
    print("sample:", json.dumps([f["attributes"] for f in d.get("features", [])])[:3000])
    for nm in ["Banff", "Algonquin", "Mount Robson"]:
        name_f = next((f for f in ["NAME_E", "NAME_EN", "Name"] if f in fields), None)
        if name_f:
            d = get(base + "/query", {"where": f"{name_f} LIKE '%{nm}%'", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
            print(nm, json.dumps([f["attributes"] for f in d.get("features", [])])[:1200])
    break
