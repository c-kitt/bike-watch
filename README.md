# Bike Watch

Scans Facebook Marketplace, Craigslist, OfferUp and eBay every hour for two stolen Treks within 50 miles of Providence. Claude compares each listing's photos to the reference photos, and likely matches go to your phone through ntfy. The dashboard shows matches, everything it checked, and how each scan went.

## Deploy on Railway
1. Railway → New Project → Deploy from GitHub repo → `bike-watch`.
2. Service → Settings → add a **Volume** mounted at `/data`, which keeps the history across deploys.
3. Service → **Variables**:
   | Variable | Value |
   |---|---|
   | `ANTHROPIC_API_KEY` | from console.anthropic.com |
   | `NTFY_TOPIC` | any long random name, e.g. `casey-bike-7f3k9q` (subscribe to the same name in the ntfy phone app) |
   | `FB_COOKIES` | your Facebook cookies (see below) |
   | `DASHBOARD_PASSWORD` | any password (the username can be anything) |
4. Service → Settings → Networking → **Generate Domain**, then open it.

Optional variables: `RADIUS_MILES` (50), `SCAN_EVERY_MINUTES` (60), `THEFT_DATE` (2026-12-01), `CLAUDE_MODEL`, `SOURCES` (comma list).

## Facebook cookies
1. In Chrome, while logged in to facebook.com, install the **Cookie-Editor** extension.
2. On facebook.com, click it → Export → **JSON**.
3. Paste the result into the `FB_COOKIES` variable in Railway. Don't paste it anywhere else; it works like a password.

When the cookies expire, the app sends a phone alert and the dashboard shows "signed out". To fix it, export them again.

## Change the bikes
Edit `reference/bikes.md` and the photos in `reference/`, then push.

## Run locally
```
pip install -r requirements.txt && playwright install chromium
uvicorn app.main:app --reload
```
