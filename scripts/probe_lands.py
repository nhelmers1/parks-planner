"""One-off look at the public land data services (fields, counts), run on GitHub Actions."""
import json, os, urllib.request, urllib.parse

def get(url, params=None, headers=None):
    if params: url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "parks-planner", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

def show(name, fn):
    try: fn()
    except Exception as e: print(f"PROBE {name}: ERROR {e}")

def layer(name, url):
    def f():
        info = get(url, {"f": "json"})
        print(f"PROBE {name}: {info.get('name')} geom={info.get('geometryType')} maxRec={info.get('maxRecordCount')}")
        print(f"PROBE {name} fields:", [x["name"] for x in info.get("fields", [])])
        c = get(url + "/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})
        print(f"PROBE {name} count:", c.get("count"))
        s = get(url + "/query", {"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
        for ft in s.get("features", [])[:3]: print(f"PROBE {name} sample:", json.dumps(ft["attributes"])[:600])
    show(name, f)

def folder():
    d = get("https://apps.fs.usda.gov/arcx/rest/services/EDW", {"f": "json"})
    names = [s["name"] for s in d.get("services", [])]
    print("PROBE EDW services:", [n for n in names if any(k in n for k in ("Wild", "Special", "Recrea", "Forest", "Grass", "Designat", "Scenic", "Monument"))])
show("EDW", folder)
layer("usfs_forests", "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_ForestSystemBoundaries_01/MapServer/0")
def edwlayers(svc):
    def f():
        d = get(f"https://apps.fs.usda.gov/arcx/rest/services/EDW/{svc}/MapServer", {"f": "json"})
        print(f"PROBE {svc} layers:", [(l["id"], l["name"]) for l in d.get("layers", [])])
    show(svc, f)
for svc in ("EDW_ForestSystemBoundaries_01", "EDW_Wilderness_01", "EDW_SpecialDesignations_01", "EDW_NationalGrassland_01"):
    edwlayers(svc)
def blm():
    d = get("https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_NLCS_NM_NCA_poly/MapServer", {"f": "json"})
    print("PROBE blm layers:", [(l["id"], l["name"]) for l in d.get("layers", [])])
show("blm", blm)
layer("blm_nm_nca", "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_NLCS_NM_NCA_poly/MapServer/1")
layer("wilderness", "https://services1.arcgis.com/IAQQkLXctKHrf8Av/ArcGIS/rest/services/Designated_Wilderness/FeatureServer/0")
key = os.environ.get("RIDB_API_KEY")
def ridb():
    h = {"apikey": key}
    o = get("https://ridb.recreation.gov/api/v1/organizations", {"limit": 50}, h)
    print("PROBE ridb orgs:", [(x["OrgID"], x["OrgAbbrevName"], x["OrgName"]) for x in o.get("RECDATA", [])])
    r = get("https://ridb.recreation.gov/api/v1/recareas", {"limit": 1}, h)
    print("PROBE ridb recareas total:", r["METADATA"]["RESULTS"]["TOTAL_COUNT"])
    r = get("https://ridb.recreation.gov/api/v1/recareas", {"limit": 2, "query": "Sawtooth National Recreation Area", "full": "true"}, h)
    for x in r.get("RECDATA", []): print("PROBE ridb sample:", json.dumps(x)[:1500])
    f = get("https://ridb.recreation.gov/api/v1/facilities", {"limit": 1}, h)
    print("PROBE ridb facilities total:", f["METADATA"]["RESULTS"]["TOTAL_COUNT"])
show("ridb", ridb)
