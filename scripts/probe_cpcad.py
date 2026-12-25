"""One-off: Environment Canada climate normals ids, and the stations list."""
import json, urllib.parse, urllib.request
def get(url, p=None):
    if p: url += "?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner"}), timeout=180) as r:
        return json.loads(r.read())
B = "https://api.weather.gc.ca/collections/climate-normals/items"
for n in range(1, 80):
    d = get(B, {"f": "json", "limit": 1, "NORMAL_ID": n, "MONTH": 1})
    if d["features"]:
        print(n, d.get("numberMatched"), d["features"][0]["properties"]["E_NORMAL_ELEMENT_NAME"])
d = get(B, {"f": "json", "limit": 20, "STATION_NAME": "BANFF", "NORMAL_ID": 5})
print("banff", [(f["properties"]["MONTH"], f["properties"]["VALUE"]) for f in d["features"]])
s = get("https://api.weather.gc.ca/collections/climate-stations/items", {"f": "json", "limit": 2})
print("stations", s.get("numberMatched"), json.dumps(s["features"][0]["properties"])[:1200])
