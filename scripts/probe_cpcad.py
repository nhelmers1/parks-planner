"""One-off: Europe's national parks in the EEA's CDDA database."""
import json, urllib.parse, urllib.request
def get(url, p=None):
    if p: url += "?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner"}), timeout=180) as r:
        return json.loads(r.read())
B = "https://bio.discomap.eea.europa.eu/arcgis/rest/services/ProtectedSites/CDDAv21_Dyna_WM/MapServer"
m = get(B, {"f": "json"})
print("layers", [(l["id"], l["name"]) for l in m.get("layers", [])])
for l in m.get("layers", [])[:4]:
    lm = get(f"{B}/{l['id']}", {"f": "json"})
    fields = [f["name"] for f in lm.get("fields", [])]
    print(l["id"], l["name"], lm.get("geometryType"), fields)
    if lm.get("geometryType") != "esriGeometryPolygon":
        continue
    nf = next((f for f in fields if f.lower() in ("designationtypecode", "designationtype", "desigtypecode", "designatio")), None)
    def group(fld, where="1=1"):
        d = get(f"{B}/{l['id']}/query", {"where": where, "groupByFieldsForStatistics": fld, "f": "json",
            "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": fields[0], "outStatisticFieldName": "n"}])})
        return sorted(((f["attributes"].get(fld), f["attributes"].get("n")) for f in d.get("features", [])), key=lambda x: -(x[1] or 0)), d.get("error")
    for fld in fields:
        if any(k in fld.lower() for k in ("country", "iso", "desig", "iucn")):
            r, e = group(fld)
            print("  ", fld, len(r), r[:45], e)
    s = get(f"{B}/{l['id']}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 2, "f": "json"})
    print("  sample", json.dumps([f["attributes"] for f in s.get("features", [])])[:1500])
    for nm in ["Plitvi", "Triglav", "Lake District", "Vatnaj", "Gran Paradiso", "Berchtesgaden"]:
        nfld = next((f for f in fields if "name" in f.lower()), None)
        s = get(f"{B}/{l['id']}/query", {"where": f"{nfld} LIKE '%{nm}%'", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
        print("  ", nm, json.dumps([f["attributes"] for f in s.get("features", [])])[:500])
    break
