"""One-off look for Parks Canada historic sites (Wikidata, ArcGIS)."""
import json, urllib.parse, urllib.request
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}
def get(url, params):
    url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return json.loads(r.read())
for s in ["National Historic Site of Canada", "Parks Canada"]:
    d = get("https://www.wikidata.org/w/api.php", {"action": "wbsearchentities", "search": s, "language": "en", "format": "json", "limit": 4})
    print(s, [(x["id"], x.get("description")) for x in d["search"]])
def sparql(q):
    return get("https://query.wikidata.org/sparql", {"query": q, "format": "json"})["results"]["bindings"]
# What does Banff / Fort Langley / Signal Hill say?
for name in ["Fort Langley National Historic Site", "Signal Hill National Historic Site", "Fortress of Louisbourg"]:
    d = get("https://www.wikidata.org/w/api.php", {"action": "wbsearchentities", "search": name, "language": "en", "format": "json", "limit": 1})
    if d["search"]:
        qid = d["search"][0]["id"]
        rows = sparql(f"SELECT ?p ?v ?vLabel WHERE {{ wd:{qid} ?p ?v. FILTER(?p IN (wdt:P1435, wdt:P137, wdt:P31, wdt:P126, wdt:P127)) SERVICE wikibase:label {{ bd:serviceParam wikibase:language 'en'. }} }}")
        print(name, qid, [(r['p']['value'].split('/')[-1], r['v']['value'].split('/')[-1], r['vLabel']['value']) for r in rows])
base = "https://services.arcgis.com/As5CFN3ThbQpy8Ph/ArcGIS/rest/services/ParksCanadaRevised/FeatureServer"
try:
    d = get(base, {"f": "json"})
    print("layers:", [(l["id"], l["name"]) for l in d.get("layers", [])])
    for l in d.get("layers", [])[:4]:
        m = get(f"{base}/{l['id']}", {"f": "json"})
        print(l["name"], [f["name"] for f in m.get("fields", [])])
        s = get(f"{base}/{l['id']}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
        print(json.dumps([f["attributes"] for f in s.get("features", [])])[:800])
        print("count", get(f"{base}/{l['id']}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"}))
except Exception as e:
    print("arcgis failed", e)
