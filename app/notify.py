import httpx

from . import config
from .scrapers.common import log


def push(title, message, click=None, priority="high", tags="bike", attach=None):
    if not config.NTFY_TOPIC:
        log.info("NTFY_TOPIC not set; would notify: %s", title)
        return False
    headers = {"Title": title.encode("utf-8").decode("latin-1", "ignore"), "Priority": priority, "Tags": tags}
    if click:
        headers["Click"] = click
    if attach:
        headers["Attach"] = attach
    try:
        r = httpx.post(f"{config.NTFY_SERVER.rstrip('/')}/{config.NTFY_TOPIC}", content=message.encode(),
                       headers=headers, timeout=15)
        return r.status_code < 300
    except Exception as e:
        log.warning("ntfy failed: %s", e)
        return False


def match_alert(item):
    bike = {"1": "your FX", "2": "the women's Trek"}.get(item.get("bike"), "a stolen bike")
    title = f"{item['verdict'].upper()} match ({bike}): {item.get('title')}"[:120]
    body = (f"{item.get('price') or '?'} · {item.get('location') or '?'} · {item['source']}\n"
            f"{item.get('reason') or ''}\n\nDon't meet the seller alone. Send the link to Providence Police / "
            f"Brown DPS with your serial number.")
    return push(title, body, click=item["url"], priority="urgent" if item["verdict"] == "strong" else "high",
                tags="rotating_light,bike", attach=item.get("thumb"))
