"""One-off: which state parks does the PAD-US state-park query miss? (Oregon, Missouri, North Carolina...)"""
import json, urllib.parse, urllib.request
BASE = "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Fee_Managers_PADUS/FeatureServer/0/query"
def get(p):
    with urllib.request.urlopen(urllib.request.Request(BASE + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "parks-planner"}), timeout=180) as r:
        return json.loads(r.read())
def group(where, fld):
    d = get({"where": where, "groupByFieldsForStatistics": fld, "f": "json",
             "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])})
    return sorted(((f["attributes"][fld], f["attributes"]["n"]) for f in d.get("features", [])), key=lambda x: -x[1])
for st in ["OR", "MO", "NC", "NH", "AZ", "VT", "SD"]:
    w = f"State_Nm='{st}' AND (Unit_Nm LIKE '%State Park%' OR Loc_Nm LIKE '%State Park%' OR Unit_Nm LIKE '%State Natural Area%' OR Unit_Nm LIKE '%Scenic%Corridor%')"
    print(st, "by Mang_Type", group(w, "Mang_Type")[:6], "by Des_Tp", group(w, "Des_Tp")[:8], "by Mang_Name", group(w, "Mang_Name")[:5])
    d = get({"where": w + " AND Des_Tp<>'SP'", "outFields": "Unit_Nm,Des_Tp,Mang_Type,Mang_Name,GIS_Acres,Pub_Access", "returnGeometry": "false", "resultRecordCount": 6, "f": "json"})
    print("   samples", [f["attributes"] for f in d.get("features", [])])
