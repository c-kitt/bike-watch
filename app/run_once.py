"""One scan, then build the static results site. Used by the GitHub Actions workflow.

    DATA_DIR=state SITE_DIR=site python -m app.run_once
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import config, db, pipeline

REPO = os.environ.get("GITHUB_REPOSITORY", "c-kitt/bike-watch")
SITE_DIR = Path(os.environ.get("SITE_DIR", config.ROOT / "site"))


def apply_dismissed():
    """Listing links in dismissed.txt (one per line) are marked 'not mine' and never alerted again."""
    p = config.ROOT / "dismissed.txt"
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        url = line.strip().split("?")[0]
        if url.startswith("http"):
            if db.get_listing(url):
                db.set_fields(url, verdict="dismissed")
            else:
                db.upsert({"url": url, "source": "manual", "title": "(marked not mine)", "stage": "filtered",
                           "verdict": "dismissed", "reason": "in dismissed.txt"})


def _rows(show):
    if show == "all":
        rows = db.recent(400)
    elif show == "judged":
        rows = [r for r in db.recent(800) if r["stage"] == "judged"]
    else:
        rows = db.recent(200, ["strong", "possible"])
    for r in rows:
        try:
            r["images"] = json.loads(r["images"]) if r.get("images") else []
        except Exception:
            r["images"] = []
    return rows


def build_site():
    env = Environment(loader=FileSystemLoader(str(config.ROOT / "app" / "templates")),
                      autoescape=select_autoescape(["html"]))
    tpl = env.get_template("index.html")
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    (SITE_DIR / "reference").mkdir(parents=True)
    for f in config.REFERENCE_DIR.glob("*.jpg"):
        shutil.copy(f, SITE_DIR / "reference" / f.name)
    pages = {"matches": "index.html", "judged": "checked.html", "all": "all.html"}
    common = {
        "static": True, "base": "", "state": {"running": False}, "next_run": None,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "actions_url": f"https://github.com/{REPO}/actions/workflows/scan.yml",
        "dismiss_url": f"https://github.com/{REPO}/edit/main/dismissed.txt",
        "tab_links": pages, "runs": db.runs(24), "counts": db.counts(),
        "cfg": {"radius": config.RADIUS_MILES, "sources": config.SOURCES, "ai": bool(config.ANTHROPIC_API_KEY),
                "ntfy": bool(config.NTFY_TOPIC), "fb": bool(config.FB_COOKIES), "every": config.SCAN_EVERY_MINUTES},
    }
    for show, fname in pages.items():
        (SITE_DIR / fname).write_text(tpl.render(rows=_rows(show), show=show, **common))
    (SITE_DIR / ".nojekyll").write_text("")


def purge_keyword_only():
    """Listings flagged before the API key existed get re-checked (filters + Claude) on this scan."""
    if config.ANTHROPIC_API_KEY:
        with db._lock, db.conn() as c:
            c.execute("DELETE FROM listings WHERE reason LIKE 'No ANTHROPIC_API_KEY%'")


def main():
    db.init()
    purge_keyword_only()
    apply_dismissed()
    if "--site-only" not in sys.argv:
        pipeline.run_scan()
    build_site()


if __name__ == "__main__":
    main()
