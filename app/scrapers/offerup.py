"""OfferUp via a headless browser placed at Providence with browser geolocation."""
import json
import re

from .. import config
from .common import browser_context, collect_anchors, listing, log, page_detail, scroll, split_card_text

NAME = "offerup"
ITEM_RE = r"offerup\.com/item/detail/"


def _geo():
    return {"latitude": config.HOME_LAT, "longitude": config.HOME_LON}


def _from_next_data(page):
    """OfferUp is a Next.js app; listing tiles are often in __NEXT_DATA__."""
    raw = page.evaluate("() => { const s = document.getElementById('__NEXT_DATA__'); return s ? s.textContent : null; }")
    if not raw:
        return []
    out = []

    def walk(o):
        if isinstance(o, dict):
            if "listingId" in o and ("title" in o or "conditionText" in o):
                lid = o.get("listingId")
                img = (o.get("image") or {}).get("url") if isinstance(o.get("image"), dict) else None
                out.append(listing(NAME, f"https://offerup.com/item/detail/{lid}", o.get("title"),
                                   f"${o['price']}" if o.get("price") else None, o.get("locationName"), img))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    try:
        walk(json.loads(raw))
    except Exception:
        pass
    return out


def search():
    results, errors = {}, []
    with browser_context(geolocation=_geo()) as ctx:
        page = ctx.new_page()
        for q in config.OFFERUP_QUERIES:
            try:
                page.goto(f"https://offerup.com/search?q={q.replace(' ', '+')}&radius={config.RADIUS_MILES}",
                          wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(4000)
                scroll(page, times=3)
                for l in _from_next_data(page):
                    results.setdefault(l["url"], l)
                for a in collect_anchors(page, ITEM_RE):
                    text = a["label"] or a["text"]
                    title, price, loc = split_card_text(text.replace(",", "\n") if "\n" not in text else text)
                    if title:
                        results.setdefault(a["href"], listing(NAME, a["href"], title, price, loc, a["img"]))
            except Exception as e:
                errors.append(f"{q}: {e}")
                log.warning("offerup %s failed: %s", q, e)
    return list(results.values()), errors


def details(items):
    out = {}
    with browser_context(geolocation=_geo()) as ctx:
        page = ctx.new_page()
        for it in items:
            try:
                d = page_detail(page, it["url"])
                loc = None
                m = re.search(r"([A-Z][a-zA-Z .]+, (RI|MA|CT|NY|NH))", d["text"])
                if m:
                    loc = m.group(1)
                out[it["url"]] = {"description": (d.get("description") or "") + "\n" + d["text"][:2000],
                                  "images": d["images"][:6], "location": loc}
            except Exception as e:
                out[it["url"]] = {"error": str(e)}
    return out
