"""One-off: find a reachable public source for Europe's national parks."""
import json, urllib.request
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner/1.0"}), timeout=120) as r:
        return r.read()
urls = [f"https://{h}/arcgis/rest/services/ProtectedSites/{v}/MapServer?f=json"
        for h in ["bio.discomap.eea.europa.eu", "soer.discomap.eea.europa.eu"]
        for v in ["CDDAv21_Dyna_WM", "CDDAv22_Dyna_WM", "CDDAv20_Dyna_WM", "CDDA_Dyna_WM"]]
urls += ["https://bio.discomap.eea.europa.eu/arcgis/rest/services/ProtectedSites?f=json",
         "https://services1.arcgis.com/RTK5Unh1Z71JKIiR/ArcGIS/rest/services/WDPA_WFL1/FeatureServer/0?f=json",
         "https://services5.arcgis.com/FDIcdEEqy1cBDX8N/ArcGIS/rest/services/The_World_Database_on_Protected_Areas/FeatureServer?f=json",
         "https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/The_World_Database_of_Protected_Areas/MapServer?f=json"]
for u in urls:
    try:
        print("OK", u, get(u)[:600].decode("utf8", "replace").replace("\n", " "))
    except Exception as e:
        print("FAIL", u, e)
