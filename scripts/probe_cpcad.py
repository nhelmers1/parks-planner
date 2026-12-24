"""One-off look at Canada's protected areas database (CPCAD) and Parks Canada historic sites."""
import json, urllib.parse, urllib.request
BASE = "https://services6.arcgis.com/qbvcda5wBEAxsCzs/arcgis/rest/services/Protected_Conserved_Area/FeatureServer/0"
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}
def get(url, params):
    url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return json.loads(r.read())
def group(fld, where="1=1", extra=""):
    d = get(BASE + "/query", {"where": where, "groupByFieldsForStatistics": fld + extra, "f": "json",
        "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"},
                                     {"statisticType": "min", "onStatisticField": "NAME_E", "outStatisticFieldName": "ex"}])})
    return sorted(((f["attributes"].get(fld), f["attributes"].get("n"), f["attributes"].get("ex")) for f in d.get("features", [])), key=lambda x: -(x[1] or 0))
print("LOC:", group("LOC"))
print("TYPES all:")
for r in group("TYPE_E"): print("  ", r)
print("federal types:", group("TYPE_E", "OWNER_TYPE=1"))
print("STATUS:", group("STATUS"))
print("national parks:", [f["attributes"]["NAME_E"] for f in get(BASE + "/query", {"where": "TYPE_E LIKE 'National Park%'", "outFields": "NAME_E,TYPE_E,LOC", "returnGeometry": "false", "f": "json"})["features"]])
q = """SELECT ?s ?sLabel ?coord ?article WHERE { ?s wdt:P1435 wd:Q1568567; wdt:P137 wd:Q349450; wdt:P625 ?coord.
OPTIONAL { ?article schema:about ?s; schema:isPartOf <https://en.wikipedia.org/> }
SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
try:
    d = get("https://query.wikidata.org/sparql", {"query": q, "format": "json"})
    rows = d["results"]["bindings"]
    print("wikidata NHS run by Parks Canada:", len(rows), "with article:", sum(1 for r in rows if "article" in r))
    print([r["sLabel"]["value"] for r in rows[:40]])
except Exception as e:
    print("wikidata failed", e)
