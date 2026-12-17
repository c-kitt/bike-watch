import json
import logging
import secrets
import threading
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config, db, notify, pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
app = FastAPI(title="Bike Watch")
templates = Jinja2Templates(directory=str(config.ROOT / "app" / "templates"))
app.mount("/reference", StaticFiles(directory=str(config.REFERENCE_DIR)), name="reference")
security = HTTPBasic(auto_error=False)
scheduler = BackgroundScheduler(timezone="UTC")


def auth(creds: HTTPBasicCredentials = Depends(security)):
    if not config.DASHBOARD_PASSWORD:
        return
    if not creds or not secrets.compare_digest(creds.password.encode(), config.DASHBOARD_PASSWORD.encode()):
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})


def _start_scan(sources=None):
    threading.Thread(target=pipeline.run_scan, args=(sources,), daemon=True).start()


@app.on_event("startup")
def startup():
    db.init()
    if config.SCHEDULER_ENABLED:
        scheduler.add_job(pipeline.run_scan, "interval", minutes=config.SCAN_EVERY_MINUTES, jitter=300,
                          next_run_time=datetime.now(timezone.utc) + timedelta(seconds=30),
                          max_instances=1, coalesce=True, id="scan")
        scheduler.start()


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/")
def index(request: Request, show: str = "matches", _=Depends(auth)):
    if show == "all":
        rows = db.recent(400)
    elif show == "judged":
        rows = [r for r in db.recent(600) if r["stage"] == "judged"]
    else:
        rows = db.recent(200, ["strong", "possible"])
    for r in rows:
        try:
            r["images"] = json.loads(r["images"]) if r.get("images") else []
        except Exception:
            r["images"] = []
    job = scheduler.get_job("scan") if config.SCHEDULER_ENABLED else None
    return templates.TemplateResponse(request, "index.html", {
        "rows": rows, "show": show, "static": False, "base": "/",
        "tab_links": {t: f"/?show={t}" for t in ("matches", "judged", "all")}, "runs": db.runs(12), "counts": db.counts(), "state": pipeline.state,
        "next_run": job.next_run_time.isoformat(timespec="minutes") if job and job.next_run_time else None,
        "cfg": {"radius": config.RADIUS_MILES, "sources": config.SOURCES, "ai": bool(config.ANTHROPIC_API_KEY),
                "ntfy": bool(config.NTFY_TOPIC), "fb": bool(config.FB_COOKIES), "every": config.SCAN_EVERY_MINUTES},
    })


@app.post("/run")
def run_now(source: str = Form(""), _=Depends(auth)):
    _start_scan([source] if source else None)
    return RedirectResponse("/", status_code=303)


@app.post("/verdict")
def set_verdict(url: str = Form(...), verdict: str = Form(...), _=Depends(auth)):
    if verdict not in {"dismissed", "strong", "possible", "no"}:
        raise HTTPException(400)
    db.set_fields(url, verdict=verdict)
    return RedirectResponse("/", status_code=303)


@app.post("/test-notify")
def test_notify(_=Depends(auth)):
    ok = notify.push("Bike watch test", "Notifications are working.", priority="default", tags="white_check_mark")
    return RedirectResponse(f"/?show=matches&notify={'ok' if ok else 'failed'}", status_code=303)
