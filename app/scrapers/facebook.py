"""Facebook Marketplace via a logged-in headless browser (cookies from FB_COOKIES)."""
import re

from .. import config
from .common import (browser_context, collect_anchors, listing, log, page_detail, parse_cookie_env,
                     relative_to_date, scroll, split_card_text)

NAME = "facebook"
ITEM_RE = r"facebook\.com/marketplace/item/\d+"


class SignedOut(Exception):
    pass


def _url(q):
    radius_km = round(config.RADIUS_MILES * 1.609)
    return (f"https://www.facebook.com/marketplace/{config.FB_LOCATION_SLUG}/search?"
            f"query={q.replace(' ', '%20')}&sortBy=creation_time_descend&radius={radius_km}&exact=false")


def _signed_out(page):
    if "/login" in page.url or "checkpoint" in page.url:
        return True
    return bool(page.query_selector('form[action*="login"] input[name="pass"]')) and not page.query_selector('a[href*="/marketplace/item/"]')


def search():
    cookies = parse_cookie_env(config.FB_COOKIES)
    if not cookies:
        return [], ["FB_COOKIES not set"]
    results, errors = {}, []
    with browser_context(cookies=cookies) as ctx:
        page = ctx.new_page()
        for q in config.FB_QUERIES:
            try:
                page.goto(_url(q), wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(4000)
                if _signed_out(page):
                    raise SignedOut("Facebook cookies expired or were rejected (login page shown)")
                scroll(page, times=5)
                for a in collect_anchors(page, ITEM_RE):
                    title, price, loc = split_card_text(a["text"])
                    if not title:
                        continue
                    results.setdefault(a["href"], listing(NAME, a["href"], title, price, loc, a["img"]))
            except SignedOut:
                raise
            except Exception as e:
                errors.append(f"{q}: {e}")
                log.warning("facebook %s failed: %s", q, e)
    return list(results.values()), errors


def details(items):
    """Open each item page in one browser session."""
    out = {}
    cookies = parse_cookie_env(config.FB_COOKIES)
    with browser_context(cookies=cookies) as ctx:
        page = ctx.new_page()
        for it in items:
            try:
                d = page_detail(page, it["url"], wait_ms=3500)
                imgs = [i for i in d["images"] if "scontent" in i or "fbcdn" in i]
                res = {"description": (d.get("description") or "") + "\n" + d["text"][:2500], "images": imgs[:6]}
                m = re.search(r"Listed (.+?) ago in ([^\n]+)", d["text"])
                if m:
                    res["posted"] = relative_to_date(m.group(1))
                    res["location"] = m.group(2).strip()
                out[it["url"]] = res
            except Exception as e:
                out[it["url"]] = {"error": str(e)}
    return out
