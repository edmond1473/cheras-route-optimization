"""
Step 2 - Build the real road distance and driving-time matrix between every pair of locations.

Uses the public OSRM server (OpenStreetMap road network). Straight-line distance would be
misleading in Cheras because of highways, one-way roads and river crossings, so every number
in this project is a real driving distance.

Run:  .venv/bin/python src/distance_matrix.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
OSRM = "https://router.project-osrm.org"
HEADERS = {"User-Agent": "route-optimization-portfolio-demo/1.0"}


def main():
    loc = pd.read_csv(PROC / "locations.csv")
    coords = ";".join(f"{r.lon},{r.lat}" for r in loc.itertuples())
    r = requests.get(f"{OSRM}/table/v1/driving/{coords}",
                     params={"annotations": "distance,duration"}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    js = r.json()
    assert js["code"] == "Ok", js

    km = np.array(js["distances"], dtype=float) / 1000
    minutes = np.array(js["durations"], dtype=float) / 60
    assert not np.isnan(km).any(), "Some pairs have no road connection"

    ids = loc["stop_id"].tolist()
    pd.DataFrame(km, index=ids, columns=ids).round(3).to_csv(PROC / "distance_km.csv")
    pd.DataFrame(minutes, index=ids, columns=ids).round(2).to_csv(PROC / "duration_min.csv")

    # Sanity check: road distance should always be >= straight-line distance
    lat, lon = np.radians(loc.lat.values), np.radians(loc.lon.values)
    dlat, dlon = lat[:, None] - lat[None, :], lon[:, None] - lon[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    straight = 2 * 6371 * np.arcsin(np.sqrt(a))
    off = ~np.eye(len(loc), dtype=bool)
    ratio = km[off] / np.maximum(straight[off], 1e-6)
    print(f"Matrix {km.shape[0]}x{km.shape[1]} saved")
    print(f"Road km / straight-line km: median {np.median(ratio):.2f}, "
          f"min {ratio[straight[off] > 0.3].min():.2f}, max {ratio.max():.1f}")
    print(f"Longest pair: {km.max():.1f} km, {minutes.max():.0f} min (free-flow)")


if __name__ == "__main__":
    main()
