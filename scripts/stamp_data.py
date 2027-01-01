"""Write data/versions.json: a short fingerprint of every data file the app reads.

The app (sw.js) compares these with its saved copies, so after an update it only
downloads the files that really changed. Run by the "Stamp data versions" workflow.
"""
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "versions.json"

files = sorted(f for f in DATA.iterdir() if f.suffix in (".json", ".geojson") and f != OUT)
stamps = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:16] for f in files}
OUT.write_text(json.dumps(stamps, indent=0) + "\n")
print(f"{len(stamps)} files stamped")
