"""
Step 1 - Geocode the delivery points (place name -> latitude/longitude).

Uses OpenStreetMap Nominatim (free, 1 request per second). Results are cached in
data/processed/locations.csv, so this only needs to run once.

Run:  .venv/bin/python src/geocode.py
"""

import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "stops.csv"
OUT = ROOT / "data" / "processed" / "locations.csv"

# Search only inside a box around Cheras (lon_min, lat_max, lon_max, lat_min)
VIEWBOX = "101.70,3.15,101.82,2.97"
HEADERS = {"User-Agent": "route-optimization-portfolio-demo/1.0"}


def geocode(query: str):
    params = {"q": f"{query}, Malaysia", "format": "json", "limit": 1,
              "countrycodes": "my", "viewbox": VIEWBOX, "bounded": 1}
    r = requests.get("https://nominatim.openstreetmap.org/search", params=params,
                     headers=HEADERS, timeout=20)
    r.raise_for_status()
    hits = r.json()
    if not hits:
        return None
    h = hits[0]
    return float(h["lat"]), float(h["lon"]), h["display_name"]


def main():
    stops = pd.read_csv(RAW)
    cache = pd.read_csv(OUT) if OUT.exists() else pd.DataFrame(columns=["stop_id"])
    rows = []
    for s in stops.itertuples():
        hit = cache[cache["stop_id"] == s.stop_id]
        if len(hit):
            rows.append(hit.iloc[0].to_dict())
            continue
        res = geocode(s.query)
        time.sleep(1.1)  # Nominatim usage policy: max 1 request per second
        if res is None:
            print(f"  not found: {s.stop_id} {s.query}")
            continue
        lat, lon, label = res
        rows.append(dict(stop_id=s.stop_id, name=s.name, type=s.type,
                         lat=lat, lon=lon, osm_label=label))
        print(f"  {s.stop_id} {s.name:40s} {lat:.5f}, {lon:.5f}")

    df = pd.DataFrame(rows)
    # Two names can resolve to the same OSM object: keep the first one only
    df = df.drop_duplicates(subset=["lat", "lon"], keep="first")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"\nSaved {len(df)} locations ({(df.type != 'depot').sum()} stops + depot) -> {OUT}")


if __name__ == "__main__":
    main()
