"""Ask Claude whether a listing shows one of the stolen bikes, comparing photos to the reference photos."""
import base64
import io
import json
import re

import httpx
from PIL import Image

from . import config
from .scrapers.common import log

REF_IMAGES = ["bike-1.jpg", "bike-2.jpg", "rack-both-bikes.jpg"]
_client = None
_ref_blocks = None


def _anthropic():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client


def _img_block(data: bytes, max_side=1024):
    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=82)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(buf.getvalue()).decode()}}


def _refs():
    global _ref_blocks
    if _ref_blocks is None:
        blocks = [{"type": "text", "text": (config.REFERENCE_DIR / "bikes.md").read_text()}]
        for name in REF_IMAGES:
            p = config.REFERENCE_DIR / name
            if p.exists():
                blocks.append({"type": "text", "text": f"Reference photo: {name}"})
                blocks.append(_img_block(p.read_bytes(), 1024))
        blocks[-1]["cache_control"] = {"type": "ephemeral"}
        _ref_blocks = blocks
    return _ref_blocks


def _download(urls, limit=4):
    out = []
    with httpx.Client(headers={"User-Agent": config.USER_AGENT}, follow_redirects=True, timeout=20) as c:
        for u in urls:
            if len(out) >= limit:
                break
            try:
                r = c.get(u)
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                    out.append(_img_block(r.content, 900))
            except Exception:
                continue
    return out


SYSTEM = """You help Casey find two bicycles stolen in Providence, RI in December 2026, by checking marketplace listings.
Compare each listing's text and photos with the reference descriptions and photos. Thieves often remove accessories,
photograph bikes in poor light, or write vague titles, so weigh the frame (color, logo color/placement, FX lettering,
frame shape), brakes, tires and any remaining accessories.

Verdicts:
- strong: very likely the same bike (frame and several specific details match, or clearly the same bike)
- possible: right make/style/color and nothing rules it out, but photos are too poor or details are missing; or the
  right type of bike with red flags (far below market price, vague story, no receipt, two Treks sold together)
- no: anything that is clearly a different bike (wrong color, logo color, frame style, brakes, model, brand, age),
  or posted before the theft date

Answer with JSON only: {"verdict": "strong|possible|no", "bike": "1|2|none", "reason": "<= 2 short sentences"}"""


def judge(item, images):
    if not config.ANTHROPIC_API_KEY:
        return {"verdict": "possible" if "trek" in (item.get("title") or "").lower() else "no",
                "bike": "none", "reason": "No ANTHROPIC_API_KEY set: keyword match only, check photos yourself."}
    listing_text = (f"LISTING ({item['source']})\nTitle: {item.get('title')}\nPrice: {item.get('price')}\n"
                    f"Location: {item.get('location')} ({item.get('distance_miles')} mi from Providence)\n"
                    f"Posted: {item.get('posted') or 'unknown'} (theft date: around {config.THEFT_DATE})\n"
                    f"URL: {item['url']}\n\nDescription / page text:\n{(item.get('description') or '')[:3000]}")
    photos = _download(item.get("images") or ([item["thumb"]] if item.get("thumb") else []))
    content = _refs() + [{"type": "text", "text": listing_text}]
    if photos:
        content.append({"type": "text", "text": f"Listing photos ({len(photos)}):"})
        content += photos
    else:
        content.append({"type": "text", "text": "(No listing photos could be downloaded.)"})
    msg = _anthropic().messages.create(model=config.CLAUDE_MODEL, max_tokens=300, system=SYSTEM,
                                       messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    try:
        res = json.loads(m.group(0)) if m else {}
    except Exception:
        res = {}
    v = str(res.get("verdict", "")).lower()
    if v not in {"strong", "possible", "no"}:
        log.warning("unparseable judge output: %s", text[:200])
        v = "possible"
    return {"verdict": v, "bike": str(res.get("bike", "none")), "reason": str(res.get("reason", text[:200]))}
