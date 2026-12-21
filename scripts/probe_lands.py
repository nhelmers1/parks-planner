"""One-off look at the public land data services (fields, counts), run on GitHub Actions."""
import json, os, urllib.request, urllib.parse

def get(url, params=None, headers=None):
    if params: url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "parks-planner", **(headers or {})})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)

def show(name, fn):
    try: fn()
    except Exception as e: print(f"PROBE {name}: ERROR {e}")

def layer(name, url, n=3):
    def f():
        info = get(url, {"f": "json"})
        print(f"PROBE {name}: {info.get('name')} maxRec={info.get('maxRecordCount')}")
        print(f"PROBE {name} fields:", [x["name"] for x in info.get("fields", [])])
        c = get(url + "/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})
        print(f"PROBE {name} count:", c.get("count"))
        s = get(url + "/query", {"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": n, "f": "json"})
        for ft in s.get("features", [])[:n]: print(f"PROBE {name} sample:", json.dumps(ft["attributes"])[:500])
    show(name, f)

def distinct(name, url, field):
    def f():
        s = get(url + "/query", {"where": "1=1", "outFields": field, "returnDistinctValues": "true", "returnGeometry": "false", "f": "json"})
        vals = sorted({str(x["attributes"][field]) for x in s.get("features", [])})
        print(f"PROBE {name} distinct {field} ({len(vals)}):", vals[:200])
    show(name, f)

E = "https://apps.fs.usda.gov/arcx/rest/services/EDW/"
for svc in ("EDW_OtherNationalDesignatedArea_01", "EDW_SpecialInterestManagementArea_01", "EDW_ProclaimedForestsAndGrasslands_01"):
    def f(svc=svc):
        d = get(E + svc + "/MapServer", {"f": "json"})
        print(f"PROBE {svc} layers:", [(l["id"], l["name"]) for l in d.get("layers", [])])
    show(svc, f)
layer("odna", E + "EDW_OtherNationalDesignatedArea_01/MapServer/0", 5)
layer("grass", E + "EDW_NationalGrassland_01/MapServer/0", 2)
layer("procl", E + "EDW_ProclaimedForestsAndGrasslands_01/MapServer/0", 2)
W = "https://services1.arcgis.com/IAQQkLXctKHrf8Av/ArcGIS/rest/services/Designated_Wilderness/FeatureServer/0"
distinct("wild", W, "Agency")
B = "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_NLCS_NM_NCA_poly/MapServer/1"
distinct("blm", B, "sma_code")
distinct("blmnames", B, "NCA_NAME")
key = os.environ.get("RIDB_API_KEY")
def ridb():
    h = {"apikey": key}
    for q in ("Sawtooth National Forest", "Red Rock Canyon"):
        r = get("https://ridb.recreation.gov/api/v1/recareas", {"limit": 3, "query": q, "full": "true"}, h)
        for x in r.get("RECDATA", []):
            print("PROBE ridb:", x["RecAreaName"], "|", x.get("ParentOrgID"), "|", x.get("RecAreaLatitude"), x.get("RecAreaLongitude"),
                  "| acts:", [a.get("ActivityName") for a in x.get("ACTIVITY", [])][:30], "| fac:", len(x.get("FACILITY", [])),
                  "| media:", len(x.get("MEDIA", [])), "| desc:", (x.get("RecAreaDescription") or "")[:300].replace("\n", " "))
    r = get("https://ridb.recreation.gov/api/v1/facilities", {"limit": 2, "query": "Redfish Lake", "full": "true"}, h)
    for x in r.get("RECDATA", []):
        print("PROBE fac:", x["FacilityName"], "|", x.get("FacilityTypeDescription"), "|", x.get("FacilityLatitude"), x.get("FacilityLongitude"), "| parent rec:", x.get("ParentRecAreaID"), "| recarea:", [a.get("RecAreaID") for a in x.get("RECAREA", [])])
    # rec area count by org
    for org in ("131", "126"):
        r = get(f"https://ridb.recreation.gov/api/v1/organizations/{org}/recareas", {"limit": 1}, h)
        print("PROBE org", org, "recareas:", r["METADATA"]["RESULTS"]["TOTAL_COUNT"])
show("ridb", ridb)
