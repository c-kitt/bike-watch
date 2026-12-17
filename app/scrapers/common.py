import json
import logging
import re
from contextlib import contextmanager

from .. import config

log = logging.getLogger("bikewatch")

PRICE_RE = re.compile(r"^\$\s?[\d,]+(\.\d\d)?$|^free$", re.I)


def listing(source, url, title, price=None, location=None, thumb=None, posted=None):
    return {
        "source": source, "url": url, "title": (title or "").strip()[:300],
        "price": (price or "").strip() or None, "location": (location or "").strip() or None,
        "thumb": thumb, "posted": posted,
    }


@contextmanager
def browser_context(cookies=None, geolocation=None):
    """A stealthy-ish Chromium context. Imported lazily so the app runs without Playwright for tests."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-blink-features=AutomationControlled", "--no-sandbox"])
        kwargs = dict(user_agent=config.USER_AGENT, viewport={"width": 1366, "height": 900},
                      locale="en-US", timezone_id="America/New_York")
        if geolocation:
            kwargs.update(geolocation=geolocation, permissions=["geolocation"])
        ctx = browser.new_context(**kwargs)
        ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        if cookies:
            ctx.add_cookies(cookies)
        try:
            yield ctx
        finally:
            ctx.close()
            browser.close()


ANCHOR_JS = """
(pattern) => {
  const re = new RegExp(pattern);
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    const href = a.href.split('?')[0];
    if (!re.test(href) || seen.has(href)) continue;
    seen.add(href);
    const img = a.querySelector('img');
    out.push({href, text: a.innerText || '', label: a.getAttribute('aria-label') || a.title || '',
              img: img ? (img.currentSrc || img.src) : null});
  }
  return out;
}
"""

DETAIL_JS = """
() => {
  const meta = (p) => { const m = document.querySelector(`meta[property="${p}"], meta[name="${p}"]`); return m ? m.content : null; };
  const imgs = [];
  for (const i of document.querySelectorAll('img')) {
    const src = i.currentSrc || i.src;
    if (!src || src.startsWith('data:')) continue;
    if ((i.naturalWidth || 0) >= 300 || (i.width || 0) >= 300) imgs.push(src);
  }
  const og = meta('og:image');
  if (og) imgs.unshift(og);
  return {title: meta('og:title') || document.title, description: meta('og:description') || meta('description'),
          images: [...new Set(imgs)].slice(0, 8), text: (document.body ? document.body.innerText : '').slice(0, 4000)};
}
"""


def collect_anchors(page, pattern):
    return page.evaluate(ANCHOR_JS, pattern)


def scroll(page, times=4, pause_ms=1500):
    for _ in range(times):
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(pause_ms)


def page_detail(page, url, wait_ms=2500):
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(wait_ms)
    return page.evaluate(DETAIL_JS)


def split_card_text(text):
    """Marketplace-style cards: lines like ['Just listed', '$300', '$400', 'Trek FX 2', 'Cranston, RI']."""
    lines = [l.strip() for l in (text or "").split("\n") if l.strip()]
    lines = [l for l in lines if l.lower() not in {"just listed", "sponsored", "pending", "sold"}]
    price = next((l for l in lines if PRICE_RE.match(l)), None)
    rest = [l for l in lines if not PRICE_RE.match(l)]
    title = rest[0] if rest else ""
    location = rest[-1] if len(rest) >= 2 else None
    return title, price, location


def parse_cookie_env(raw):
    """Accepts a Cookie-Editor JSON export or a 'name=value; name2=value2' header string."""
    raw = (raw or "").strip()
    if not raw:
        return []
    cookies = []
    if raw.startswith("["):
        for c in json.loads(raw):
            ck = {"name": c["name"], "value": c["value"], "domain": c.get("domain") or ".facebook.com",
                  "path": c.get("path") or "/", "secure": True}
            if c.get("httpOnly") is not None:
                ck["httpOnly"] = bool(c["httpOnly"])
            cookies.append(ck)
    else:
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies.append({"name": k.strip(), "value": v.strip(), "domain": ".facebook.com",
                                "path": "/", "secure": True})
    return cookies


def relative_to_date(text):
    """'2 days' / 'a week' / '5 hours' / 'about an hour' -> ISO date (UTC), else None."""
    from datetime import datetime, timedelta, timezone
    import re as _re
    if not text:
        return None
    t = text.lower()
    m = _re.search(r"(\d+|an?|one)\s+(minute|hour|day|week|month|year)", t)
    if not m:
        return None
    n = 1 if m.group(1) in {"a", "an", "one"} else int(m.group(1))
    days = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}[m.group(2)] * n
    return (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
