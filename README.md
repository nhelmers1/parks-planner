# Parks Planner

A personal trip planner for US parks. It shows parks on a map, tracks which
ones you've visited or want to visit, scores each park against your
interests, and finds parks along a drive.

It is a website that can be installed like an app: open it in your browser,
then use "Add to Home Screen" on a phone or "Install" in the address bar on a
computer.

## Where things live

| Folder | What's in it |
| --- | --- |
| `index.html`, `css/`, `js/` | The app itself |
| `data/parks.json` | Cleaned park data the app reads |
| `data/raw/` | Untouched downloads from the NPS Data API |
| `scripts/` | Scripts that download and clean the data |
| `.github/workflows/` | Automatic jobs, such as the monthly NPS data refresh |

## Your personal data

Visited, visit dates, want to visit, notes and preferences are saved in your browser on
each device, never in this repository. Use the **Backup** tab to download a
backup file now and then, especially after a trip.

## The NPS API key

The key is stored as a GitHub repository secret named `NPS_API_KEY`
(Settings, then Secrets and variables, then Actions). It is never written in
the code.

## How park data is built

1. `scripts/fetch_nps.py` downloads parks, visitor centers and places from the NPS Data API.
2. `scripts/fetch_boundaries.py` downloads park outlines from the NPS Land Resources Division.
3. `scripts/build_parks.py` keeps the official units, adds travel regions (`scripts/regions.py`),
   key locations, short summaries and tag scores (`scripts/tags.py`), and writes `data/parks.json`,
   `data/boundaries.geojson` and `data/review/tags_review.csv`.

The "Fetch NPS data" job runs all three on the 1st of each month, or on demand from the Actions tab.

`scripts/stamp_data.py` writes `data/versions.json`, a fingerprint of each data file, so the app only
downloads files that changed. The "Stamp data versions" job runs it whenever data changes on `main`.

Tag scores in `data/tag_overrides.json` are set by hand and always win over the automatic scores.
