"""Cheap text checks that decide which listings are worth opening and showing to Claude."""
import re

from . import config

OTHER_BRANDS = ["giant", "specialized", "cannondale", "schwinn", "huffy", "mongoose", "raleigh", "diamondback",
                "fuji", "gt ", "kona", "jamis", "marin", "scott", "bianchi", "felt", "norco", "linus", "electra",
                "state bicycle", "priority", "polygon", "co-op", "rei ", "aventon", "rad power", "kent", "hyper",
                "roadmaster", "nishiki", "gary fisher", "sole", "pure cycles", "public bikes", "vilano", "tommaso",
                "segway", "ninebot", "razor", "peloton", "wahoo", "brompton", "tern", "surly", "salsa", "ibis",
                "santa cruz", "yeti", "pivot", "orbea", "canyon", "cube", "batch", "poseidon", "sixthreezero"]
WRONG_TYPE = ["kids", "kid's", "youth", "toddler", "balance bike", "precaliber", "12\"", "16\"", "20\"", "24\"",
              "marlin", "roscoe", "fuel ex", "slash", "top fuel", "supercaliber", "x-caliber", "xcaliber",
              "domane", "emonda", "émonda", "madone", "checkpoint", "speed concept", "farley", "stache",
              "allant+", "verve+", "rail", "powerfly", "e-bike", "ebike", "electric", "tandem", "trailer",
              "trainer", "helmet", "rack only", "pedals only", "wheel only", "wheels only", "tire only",
              "tires only", "saddle only", "parts", "frame only", "vintage", "1980", "1990", "1985",
              "lugged", "mountain track", "antelope", "800 ", "820", "830", "850", "930", "950", "4300", "3700",
              "3900", "multitrack", "7000", "7100", "7200", "7300", "7500", "light set", "bike light",
              "scooter", "motorcycle", "dirt bike", "bmx", "unicycle", "trike", "tricycle", "cruiser"]
WRONG_TYPE += ["star trek", "pilot", "oclv", "lexa", "alpha", "composite", "navigator", "dual sport",
               "tag a long", "tag-a-long", "tagalong", "tow", "pedal", "vrx", "caliber", "mt 60", "mt60",
               "mt 200", "yr old", "year old", "years old", "kickstand only", "lock only"]
BIKE_WORDS = ["bike", "bicycle", "hybrid", "fx", "cycle", "commuter"]
OK_STATES = {"RI", "MA", "CT"}
STATE_RE = re.compile(r"(?:^|,\s*|\s)(A[LKZR]|C[AOT]|D[EC]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\s*$")


def _price(p):
    if not p:
        return None
    if p.strip().lower() == "free":
        return 0
    m = re.search(r"[\d,]+", p)
    return int(m.group(0).replace(",", "")) if m else None


def prefilter(item):
    """Return (keep: bool, reason: str)."""
    t = f" {(item.get('title') or '').lower()} "
    if not any(w in t for w in BIKE_WORDS) and "trek" not in t:
        return False, "not a bike"
    has_trek = "trek" in t
    if not has_trek and any(f" {b}" in t or t.startswith(b) for b in OTHER_BRANDS):
        return False, "other brand"
    if any(w in t for w in WRONG_TYPE):
        return False, "wrong type/model"
    if re.search(r"\b(mountain|mountainbike|mtb|road bike|gravel|fat bike|full suspension)\b", t) and "hybrid" not in t:
        return False, "mountain/road bike"
    if re.search(r"\btrek\s+\d{3,4}\b", t) or re.search(r"\b[12]\.\d\b", t):
        return False, "older/road Trek model"
    if re.search(r"\bframe\b", t) and "fx" not in t:
        return False, "frame/parts"
    m = STATE_RE.search((item.get("location") or "").strip())
    if m and m.group(1) not in OK_STATES:
        return False, f"out of area ({m.group(1)})"
    price = _price(item.get("price"))
    if price is not None and price > config.MAX_PRICE:
        return False, f"price {price} > {config.MAX_PRICE}"
    d = item.get("distance_miles")
    if d is not None and d > config.RADIUS_MILES:
        return False, f"{d} mi away"
    if has_trek:
        return True, "trek"
    return True, "generic bike title"
