"""One-off: what UNESCO's World Heritage list feed looks like."""
import urllib.request, re
for url in ["https://whc.unesco.org/en/list/xml/", "https://whc.unesco.org/en/list/xls/?2023", "https://whc.unesco.org/en/syndication"]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "parks-planner/1.0"}), timeout=120) as r:
            b = r.read()
        print("OK", url, len(b), r.headers.get("content-type"))
        t = b.decode("utf8", "replace")
        print(t[:3000].replace("\n", " "))
        print("rows", t.count("<row>"))
    except Exception as e:
        print("FAIL", url, e)
