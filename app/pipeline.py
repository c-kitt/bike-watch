import threading
import time
import traceback
from datetime import datetime, timezone

from . import config, db, filters, geo, judge, notify
from .scrapers import ALL
from .scrapers.common import log
from .scrapers.facebook import SignedOut

MAX_NEW_PER_SOURCE = 80  # first run can surface a lot; the rest get picked up next hour
_run_lock = threading.Lock()
state = {"running": False, "current": None, "started": None}


def _signed_out_alert(source, msg):
    key = f"alert_signed_out_{source}"
    last = float(db.kv_get(key, "0"))
    if time.time() - last > 24 * 3600:
        notify.push(f"Bike watch: {source} needs attention", msg + "\nUpdate the cookies in Railway → Variables.",
                    priority="default", tags="warning")
        db.kv_set(key, str(time.time()))


def _scan_source(name):
    mod = ALL[name]
    st = {"found": 0, "new": 0, "judged": 0, "matches": 0, "errors": []}
    items, errors = mod.search()
    st["found"], st["errors"] = len(items), errors[:5]
    fresh = []
    for it in items:
        if db.get_listing(it["url"]):
            db.touch(it["url"])
            continue
        st["new"] += 1
        it["distance_miles"] = geo.distance_miles(it["location"]) if it.get("location") else None
        keep, why = filters.prefilter(it)
        if not keep:
            db.upsert({**it, "stage": "filtered", "verdict": "no", "reason": why})
            continue
        fresh.append(it)
    fresh = fresh[:MAX_NEW_PER_SOURCE]
    if not fresh:
        return st
    state["current"] = f"{name}: opening {len(fresh)} listings"
    details = mod.details(fresh)
    for it in fresh:
        d = details.get(it["url"], {})
        if d.get("error"):
            st["errors"].append(f"detail: {d['error'][:120]}")
        for k in ("description", "images", "posted"):
            if d.get(k):
                it[k] = d[k]
        if d.get("location") and not it.get("location"):
            it["location"] = d["location"]
            it["distance_miles"] = geo.distance_miles(it["location"])
        keep, why = filters.prefilter(it)
        if not keep:
            db.upsert({**it, "stage": "filtered", "verdict": "no", "reason": why})
            continue
        if it.get("posted") and it["posted"][:10] < config.THEFT_DATE:
            db.upsert({**it, "stage": "filtered", "verdict": "no", "reason": f"posted {it['posted'][:10]}, before theft"})
            continue
        state["current"] = f"{name}: checking {it['title'][:40]}"
        try:
            res = judge.judge(it, it.get("images"))
            st["judged"] += 1
        except Exception as e:
            log.warning("judge failed for %s: %s", it["url"], e)
            st["errors"].append(f"judge: {str(e)[:120]}")
            db.upsert({**it, "stage": "error", "reason": f"judge failed: {e}"})
            continue
        it.update(res, stage="judged")
        db.upsert(it)
        if res["verdict"] in ("strong", "possible"):
            st["matches"] += 1
            if notify.match_alert(it):
                db.set_fields(it["url"], notified=1)
    return st


def run_scan(sources=None):
    if not _run_lock.acquire(blocking=False):
        log.info("scan already running; skipping")
        return None
    state.update(running=True, started=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    run_id = db.start_run()
    stats, fatal = {}, None
    try:
        for name in sources or config.SOURCES:
            if name not in ALL:
                continue
            state["current"] = f"{name}: searching"
            t0 = time.time()
            try:
                stats[name] = _scan_source(name)
            except SignedOut as e:
                stats[name] = {"errors": [str(e)], "signed_out": True}
                _signed_out_alert(name, str(e))
            except Exception as e:
                log.error("source %s crashed: %s", name, traceback.format_exc())
                stats[name] = {"errors": [f"crashed: {str(e)[:200]}"]}
            stats[name]["seconds"] = round(time.time() - t0)
            log.info("%s: %s", name, stats[name])
    except Exception as e:
        fatal = traceback.format_exc()
        log.error(fatal)
    finally:
        db.finish_run(run_id, stats, fatal)
        state.update(running=False, current=None)
        _run_lock.release()
    return stats
