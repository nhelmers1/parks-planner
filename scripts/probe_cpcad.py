"""One-off: look at Environment Canada's climate normals API (api.weather.gc.ca)."""
import json, urllib.parse, urllib.request
def get(url, p=None):
    if p: url += "?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner"}), timeout=180) as r:
        return json.loads(r.read())
B = "https://api.weather.gc.ca/collections/climate-normals"
d = get(B + "/items", {"f": "json", "limit": 3})
print("matched", d.get("numberMatched"), json.dumps([f["properties"] for f in d["features"]])[:1500], d["features"][0]["geometry"])
q = get(B + "/queryables", {"f": "json"})
print("queryables", list(q.get("properties", {}))[:60])
# Banff station normals
d = get(B + "/items", {"f": "json", "limit": 200, "bbox": "-115.7,51.1,-115.4,51.3"})
seen = {}
for f in d["features"]:
    p = f["properties"]
    seen.setdefault((p.get("NORMAL_ID"), p.get("E_NORMAL_ELEMENT_NAME")), p.get("VALUE"))
print("banff", d.get("numberMatched"), sorted(seen.items(), key=lambda x: str(x[0]))[:80])
