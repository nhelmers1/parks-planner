"""Contact sheets of the found photos, to look them over (temporary, not for main)."""
import io, json, random, sys, time, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
root = Path(__file__).resolve().parent.parent
d = json.loads((root / "data/found_photos.json").read_text())["photos"]
out = root / "review"; out.mkdir(exist_ok=True)
seen = json.loads((out / "seen.json").read_text()) if (out / "seen.json").exists() else {}
for f in out.glob("*.jpg"): f.unlink()
ks = [k for k in d if seen.get(k) != d[k]["u"]]
random.seed(1)
from photo_check import load_found
ok = load_found()["photos"]
ks = [k for k in ks if k in ok and not k.startswith("eu-")]
random.shuffle(ks)
t0 = time.time()
tiles = []
for k in ks:
    if time.time() - t0 > 2400: break
    for turn in range(2):
        try:
            r = urllib.request.Request(d[k]["u"].replace("/960px-", "/250px-"), headers={"User-Agent": "parks-planner/1.0 (personal trip planner; python-urllib)"})
            tiles.append((k, ImageOps.fit(Image.open(io.BytesIO(urllib.request.urlopen(r, timeout=30).read())).convert("RGB"), (220, 160))))
            seen[k] = d[k]["u"]
            break
        except Exception as e:
            time.sleep(int(getattr(e, "headers", {}).get("Retry-After") or 15))
    time.sleep(1)
for n in range(0, len(tiles), 42):
    S = Image.new("RGB", (7 * 225, 6 * 190), "white"); D = ImageDraw.Draw(S)
    for i, (k, im) in enumerate(tiles[n:n + 42]):
        x, y = i % 7 * 225, i // 7 * 190
        S.paste(im, (x, y))
        D.text((x + 2, y + 162), f"{n + i} {d[k]['t'][:34]}\n{d[k]['u'].split('/')[-1].replace('960px-', '')[:34]}".encode("latin1", "replace").decode("latin1"), fill="black")
    S.save(out / f"sheet{n // 42:02d}.jpg", quality=80)
(out / "seen.json").write_text(json.dumps(seen)); (out / "order.json").write_text(json.dumps([k for k, _ in tiles]))
print(len(ks), "wanted,", len(tiles), "shown")
