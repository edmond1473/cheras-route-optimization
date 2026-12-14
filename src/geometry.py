"""
Road shapes for drawing routes on the map (OSRM route service), cached on disk so the
dashboard does not call the server again for a route it has already drawn.
"""

import json
from pathlib import Path

import requests

CACHE = Path(__file__).resolve().parents[1] / "data" / "processed" / "geometry_cache.json"
OSRM = "https://router.project-osrm.org"
HEADERS = {"User-Agent": "route-optimization-portfolio-demo/1.0"}


def _load():
    try:
        return json.loads(CACHE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def road_path(points):
    """points: list of (lat, lon) in visiting order. Returns a list of (lat, lon) that follows
    the roads, or the straight-line points if the routing server cannot be reached."""
    key = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    cache = _load()
    if key in cache:
        return cache[key]
    try:
        r = requests.get(f"{OSRM}/route/v1/driving/{key}",
                         params={"overview": "full", "geometries": "geojson"},
                         headers=HEADERS, timeout=20)
        r.raise_for_status()
        path = [(lat, lon) for lon, lat in r.json()["routes"][0]["geometry"]["coordinates"]]
    except (requests.RequestException, KeyError, IndexError):
        return [tuple(p) for p in points]
    cache[key] = path
    CACHE.write_text(json.dumps(cache))
    return path
