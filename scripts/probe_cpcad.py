"""One-off: Europe's national parks from Wikidata, and whether OSM has their outlines."""
import json, urllib.parse, urllib.request, collections
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}
def sparql(q):
    req = urllib.request.Request("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"}), headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["results"]["bindings"]
Q = """
SELECT ?p ?pLabel ?iso ?coord ?area ?article ?dissolved WHERE {
  ?p wdt:P31/wdt:P279* wd:Q46169 .
  ?p wdt:P17 ?c . ?c wdt:P30 wd:Q46 ; wdt:P298 ?iso .
  OPTIONAL { ?p wdt:P625 ?coord }
  OPTIONAL { ?p wdt:P2046 ?area }
  OPTIONAL { ?p wdt:P576 ?dissolved }
  OPTIONAL { ?article schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en" }
}"""
rows = sparql(Q)
seen = {}
for r in rows:
    seen.setdefault(r["p"]["value"], r)
print("items", len(seen))
by = collections.Counter(r["iso"]["value"] for r in seen.values() if "dissolved" not in r)
print(sorted(by.items(), key=lambda x: -x[1]))
print("with enwiki", sum(1 for r in seen.values() if "article" in r and "dissolved" not in r), "with coord", sum(1 for r in seen.values() if "coord" in r))
for c in ["IRL", "NLD", "DNK", "POL", "ITA", "ESP", "CHE", "GBR", "FRA", "NOR"]:
    print(c, [r["pLabel"]["value"] for r in seen.values() if r["iso"]["value"] == c and "dissolved" not in r][:60])
qids = [u.rsplit("/", 1)[1] for u, r in seen.items() if "dissolved" not in r]
import time
found = set()
for i in range(0, len(qids), 150):
    part = qids[i:i + 150]
    q = "[out:json][timeout:300];(" + "".join(f'relation["wikidata"="{x}"];way["wikidata"="{x}"];' for x in part) + ");out tags;"
    req = urllib.request.Request("https://overpass-api.de/api/interpreter", data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=400) as r:
            for e in json.loads(r.read())["elements"]:
                t = e.get("tags", {})
                if t.get("boundary") in ("national_park", "protected_area") or t.get("leisure") == "nature_reserve":
                    found.add(t["wikidata"])
    except Exception as ex:
        print("overpass fail", ex)
    time.sleep(5)
print("OSM outlines", len(found), "of", len(qids))
miss = [seen["http://www.wikidata.org/entity/" + q]["pLabel"]["value"] + " " + seen["http://www.wikidata.org/entity/" + q]["iso"]["value"] for q in qids if q not in found]
print("missing sample", miss[:80])
