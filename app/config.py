import os
from pathlib import Path


def _env(name, default=""):
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else default


def _list(name, default):
    v = _env(name)
    return [x.strip() for x in v.split(",") if x.strip()] if v else default


ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = ROOT / "reference"
DATA_DIR = Path(_env("DATA_DIR", str(ROOT / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "bikewatch.db"

# Search area (default: Brown University, Providence RI)
HOME_LAT = float(_env("HOME_LAT", "41.8268"))
HOME_LON = float(_env("HOME_LON", "-71.4025"))
HOME_ZIP = _env("HOME_ZIP", "02912")
RADIUS_MILES = int(_env("RADIUS_MILES", "50"))
THEFT_DATE = _env("THEFT_DATE", "2026-12-01")  # listings posted before this can't be the bike
MAX_PRICE = int(_env("MAX_PRICE", "1500"))

SCAN_EVERY_MINUTES = int(_env("SCAN_EVERY_MINUTES", "60"))
SCHEDULER_ENABLED = _env("SCHEDULER_ENABLED", "true").lower() != "false"
SOURCES = _list("SOURCES", ["craigslist", "facebook", "offerup", "ebay"])

# Secrets / integrations
ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
CLAUDE_MODEL = _env("CLAUDE_MODEL", "claude-sonnet-5-5")
NTFY_TOPIC = _env("NTFY_TOPIC")
NTFY_SERVER = _env("NTFY_SERVER", "https://ntfy.sh")
FB_COOKIES = _env("FB_COOKIES")
FB_LOCATION_SLUG = _env("FB_LOCATION_SLUG", "providence")
DASHBOARD_PASSWORD = _env("DASHBOARD_PASSWORD")
PUBLIC_URL = _env("PUBLIC_URL", _env("RAILWAY_PUBLIC_DOMAIN"))

# Search terms per source
FB_QUERIES = _list("FB_QUERIES", ["trek fx", "trek hybrid", "trek bike", "trek womens bike", "hybrid bike", "black bike"])
CL_QUERIES = _list("CL_QUERIES", ["trek", "fx", "hybrid"])
CL_SITES = _list("CL_SITES", ["providence", "boston", "worcester", "southcoast", "newlondon", "hartford", "capecod"])
OFFERUP_QUERIES = _list("OFFERUP_QUERIES", ["trek fx", "trek hybrid", "trek bike"])
EBAY_QUERIES = _list("EBAY_QUERIES", ["trek fx", "trek hybrid"])

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
