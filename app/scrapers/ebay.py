"""eBay local results (within RADIUS_MILES of HOME_ZIP)."""
import time

import httpx
from bs4 import BeautifulSoup

from .. import config
from .common import browser_context, collect_anchors, listing, log, page_detail

NAME = "ebay"


def _url(q):
    return (f"https://www.ebay.com/sch/i.html?_nkw={q.replace(' ', '+')}&_sop=10&_ipg=120"
            f"&_stpos={config.HOME_ZIP}&_sadis={config.RADIUS_MILES}&LH_PrefLoc=99&_fcid=1")


def _parse(html):
    soup = BeautifulSoup(html, "lxml")
    out = []
    for card in soup.select("li.s-item, li.s-card"):
        a = card.select_one("a.s-item__link, a.s-card__link, a[href*='/itm/']")
        if not a:
            continue
        url = a["href"].split("?")[0]
        if "/itm/123456" in url:
            continue  # eBay placeholder card
        title = card.select_one(".s-item__title, .s-card__title")
        price = card.select_one(".s-item__price, .s-card__price")
        loc = card.select_one(".s-item__location, .s-item__itemLocation, .s-card__attribute-row:-soup-contains('Located')")
        img = card.select_one("img")
        t = (title.get_text(" ", strip=True) if title else "").replace("New Listing", "").strip()
        if not t or t.lower().startswith("shop on ebay"):
            continue
        out.append(listing(NAME, url, t, price.get_text(strip=True) if price else None,
                           loc.get_text(" ", strip=True) if loc else None,
                           (img.get("src") or img.get("data-src")) if img else None))
    return out


def search():
    results, errors = {}, []
    headers = {"User-Agent": config.USER_AGENT, "Accept-Language": "en-US,en;q=0.9",
               "Accept": "text/html,application/xhtml+xml"}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=30) as c:
        for q in config.EBAY_QUERIES:
            try:
                for l in _parse(c.get(_url(q)).text):
                    results.setdefault(l["url"], l)
            except Exception as e:
                errors.append(f"{q}: {e}")
            time.sleep(2)
    if not results:
        log.info("ebay static empty; trying browser")
        try:
            with browser_context() as ctx:
                page = ctx.new_page()
                for q in config.EBAY_QUERIES:
                    page.goto(_url(q), wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(3000)
                    for l in _parse(page.content()):
                        results.setdefault(l["url"], l)
        except Exception as e:
            errors.append(f"browser: {e}")
    return list(results.values()), errors


def details(items):
    out = {}
    with browser_context() as ctx:
        page = ctx.new_page()
        for it in items:
            try:
                d = page_detail(page, it["url"])
                out[it["url"]] = {"description": d["text"][:2500], "images": d["images"][:6]}
            except Exception as e:
                out[it["url"]] = {"error": str(e)}
    return out
