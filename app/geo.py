"""Turn a listing's location text ("Cranston, RI") into miles from home. Cached; uses free OpenStreetMap geocoding."""
import math
import re
import time

import httpx

from . import config, db

_last_call = 0.0
STATES = {"RI", "MA", "CT", "NH", "NY", "VT", "ME"}


def _haversine(lat1, lon1, lat2, lon2):
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _clean(loc: str) -> str:
    loc = (loc or "").strip()
    loc = re.sub(r"\s+", " ", loc)
    loc = re.sub(r"(?i)^(located in|from|pickup in|in)\s+", "", loc)
    return loc[:80]


def geocode(loc: str):
    global _last_call
    q = _clean(loc)
    if not q or len(q) < 3 or q.lower() in {"ships to you", "united states"}:
        return None
    with db.conn() as c:
        r = c.execute("SELECT lat, lon FROM geocache WHERE q=?", (q.lower(),)).fetchone()
    if r:
        return None if r["lat"] is None else (r["lat"], r["lon"])
    wait = 1.1 - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()
    lat = lon = None
    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "json", "limit": 1, "countrycodes": "us"},
            headers={"User-Agent": "bike-watch/1.0 (stolen bike finder)"},
            timeout=15,
        )
        js = resp.json()
        if js:
            lat, lon = float(js[0]["lat"]), float(js[0]["lon"])
    except Exception:
        return None  # don't cache network failures
    with db._lock, db.conn() as c:
        c.execute("INSERT OR REPLACE INTO geocache (q, lat, lon) VALUES (?, ?, ?)", (q.lower(), lat, lon))
    return (lat, lon) if lat is not None else None


def distance_miles(loc: str):
    pt = geocode(loc)
    if not pt:
        return None
    return round(_haversine(config.HOME_LAT, config.HOME_LON, pt[0], pt[1]), 1)
