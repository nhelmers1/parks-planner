"""One-off: the UNESCO feed's column names."""
import urllib.request, xml.etree.ElementTree as ET
b = urllib.request.urlopen(urllib.request.Request("https://whc.unesco.org/en/list/xml/", headers={"User-Agent": "parks-planner/1.0"}), timeout=200).read()
root = ET.fromstring(b)
rows = list(root.iter("row"))
for r in rows[:1] + [x for x in rows if (x.findtext("id_number") or "") == "274"]:
    for c in r:
        if c.tag != "geolocations":
            print("COL", c.tag, repr((c.text or "")[:150]))
