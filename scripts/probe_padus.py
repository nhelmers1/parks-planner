"""One-off look at PAD-US: fields, and how many state-run areas of each type."""
import json, urllib.parse, urllib.request
BASE = "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Fee_Managers_PADUS/FeatureServer/0"
def get(url, params):
    url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner"}), timeout=120) as r:
        return json.loads(r.read())
meta = get(BASE, {"f": "json"})
print("name:", meta.get("name"), "maxRecordCount:", meta.get("maxRecordCount"))
print("fields:", [f["name"] for f in meta.get("fields", [])])
for where in ["Mang_Type='STAT'", "Mang_Type = 'STAT'"]:
    try:
        d = get(BASE + "/query", {"where": where, "groupByFieldsForStatistics": "Des_Tp", "f": "json",
                                  "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])})
        rows = sorted(((f["attributes"].get("Des_Tp"), f["attributes"].get("n")) for f in d.get("features", [])), key=lambda x: -(x[1] or 0))
        print(where, rows[:40], d.get("error"))
        break
    except Exception as e:
        print("failed", where, e)
d = get(BASE + "/query", {"where": "Mang_Type='STAT' AND Des_Tp='SP'", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
print("sample:", json.dumps([f["attributes"] for f in d.get("features", [])])[:2500])
