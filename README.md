# Bike Watch

Every hour, GitHub Actions scans Facebook Marketplace, Craigslist, OfferUp and eBay for two stolen Treks within 50 miles of Providence. Claude compares each listing's photos to the reference photos, and likely matches go to your phone through ntfy. Results are published to a GitHub Pages site.

## Setup (one time)
1. Repo **Settings → General → Danger Zone → Change visibility → Public** (needed for free unlimited Actions minutes).
2. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Settings → Secrets and variables → Actions → New repository secret**, three times:
   - `ANTHROPIC_API_KEY`: from console.anthropic.com
   - `NTFY_TOPIC`: a long random name, e.g. `casey-bike-7f3k9q` (subscribe to the same name in the ntfy phone app)
   - `FB_COOKIES`: Chrome on facebook.com → Cookie-Editor extension → Export → JSON
4. **Actions** tab → enable workflows if asked → **scan** → **Run workflow**.

The site is at `https://<you>.github.io/bike-watch/`.

## Day to day
- **Scan now:** Actions → scan → Run workflow (or the button on the site).
- **Not mine:** add the listing's link as a new line in `dismissed.txt` and commit (the button on the site opens that file).
- **Facebook signed out:** you'll get a phone alert. Export the cookies again and update the `FB_COOKIES` secret.
- **History** is stored in the `data` branch. Don't delete it.
- GitHub pauses scheduled workflows in repos with no activity for 60 days. It emails you first; click the link to keep it on.

## Change the bikes
Edit `reference/bikes.md` and the photos in `reference/`, then push.

## Run locally
```
pip install -r requirements.txt && playwright install chromium
DATA_DIR=state python -m app.run_once      # one scan + site in ./site
uvicorn app.main:app                        # or the live dashboard with an hourly scheduler
```
