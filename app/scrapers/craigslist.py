"""Craigslist bicycles. Static search HTML first; falls back to a real browser if that comes back empty."""
import re
import time

import httpx
from bs4 import BeautifulSoup

from .. import config
from .common import browser_context, collect_anchors, listing, log

NAME = "craigslist"
POST_RE = r"craigslist\.org/(view/d/|.+/\d{8,}\.html)"


def _client():
    return httpx.Client(headers={"User-Agent": config.USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
                        follow_redirects=True, timeout=30)


def _search_url(site, q):
    return (f"https://{site}.craigslist.org/search/bia?query={q.replace(' ', '+')}&sort=date"
            f"&postal={config.HOME_ZIP}&search_distance={config.RADIUS_MILES}")


def _parse_static(html):
    soup = BeautifulSoup(html, "lxml")
    out = []
    for li in soup.select("li.cl-static-search-result, li.cl-search-result, li.result-row"):
        a = li.find("a", href=True)
        if not a:
            continue
        title = li.select_one(".title, .titlestring, .result-title, .label")
        price = li.select_one(".price, .priceinfo, .result-price")
        loc = li.select_one(".location, .meta .location, .result-hood")
        out.append(listing(NAME, a["href"].split("?")[0], (title or a).get_text(" ", strip=True),
                           price.get_text(strip=True) if price else None,
                           loc.get_text(" ", strip=True).strip("()") if loc else None))
    return out


def search():
    results, errors = {}, []
    with _client() as c:
        for site in config.CL_SITES:
            for q in config.CL_QUERIES:
                try:
                    r = c.get(_search_url(site, q))
                    for l in _parse_static(r.text):
                        results.setdefault(l["url"], l)
                except Exception as e:
                    errors.append(f"{site}/{q}: {e}")
                time.sleep(1.5)
    if not results:
        log.info("craigslist static search empty; trying browser")
        with browser_context() as ctx:
            page = ctx.new_page()
            for site in config.CL_SITES:
                for q in config.CL_QUERIES:
                    try:
                        page.goto(_search_url(site, q), wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(3000)
                        for a in collect_anchors(page, POST_RE):
                            text = re.sub(r"[•\s]+", " ", a["text"]).strip()
                            m = re.search(r"\$[\d,]+", text)
                            results.setdefault(a["href"], listing(NAME, a["href"], text, m.group(0) if m else None,
                                                                  thumb=a["img"]))
                    except Exception as e:
                        errors.append(f"browser {site}/{q}: {e}")
    return list(results.values()), errors


def detail(item):
    with _client() as c:
        r = c.get(item["url"])
    soup = BeautifulSoup(r.text, "lxml")
    body = soup.select_one("#postingbody")
    desc = body.get_text(" ", strip=True).replace("QR Code Link to This Post", "").strip() if body else ""
    attrs = " | ".join(s.get_text(" ", strip=True) for s in soup.select(".attrgroup span, .attrgroup .attr"))
    imgs = [a["href"] for a in soup.select("a.thumb[href]")]
    imgs += [i.get("src") for i in soup.select(".gallery img, .swipe img") if i.get("src")]
    og = soup.find("meta", property="og:image")
    if og and og.get("content"):
        imgs.insert(0, og["content"])
    t = soup.select_one("time.date.timeago, time[datetime]")
    loc = soup.select_one(".postingtitletext small")
    return {
        "description": (attrs + "\n" + desc).strip(),
        "images": list(dict.fromkeys(i.replace("50x50c", "600x450") for i in imgs))[:6],
        "posted": t["datetime"] if t and t.get("datetime") else None,
        "location": loc.get_text(strip=True).strip("() ") if loc else None,
    }


def details(items):
    out = {}
    for it in items:
        try:
            out[it["url"]] = detail(it)
        except Exception as e:
            out[it["url"]] = {"error": str(e)}
        time.sleep(1)
    return out
