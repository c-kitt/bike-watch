import json
import sqlite3
import threading
from datetime import datetime, timezone

from . import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    url TEXT PRIMARY KEY,
    source TEXT, title TEXT, price TEXT, location TEXT, thumb TEXT,
    posted TEXT, description TEXT, images TEXT,
    distance_miles REAL,
    stage TEXT,            -- filtered | judged | error
    verdict TEXT,          -- strong | possible | no | dismissed
    bike TEXT,             -- 1 | 2 | none
    reason TEXT,
    notified INTEGER DEFAULT 0,
    first_seen TEXT, last_seen TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started TEXT, finished TEXT, stats TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS geocache (q TEXT PRIMARY KEY, lat REAL, lon REAL);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conn():
    c = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, conn() as c:
        c.executescript(SCHEMA)


def get_listing(url):
    with conn() as c:
        r = c.execute("SELECT * FROM listings WHERE url=?", (url,)).fetchone()
        return dict(r) if r else None


def touch(url):
    with _lock, conn() as c:
        c.execute("UPDATE listings SET last_seen=? WHERE url=?", (now(), url))


def upsert(listing: dict):
    fields = ["url", "source", "title", "price", "location", "thumb", "posted", "description",
              "images", "distance_miles", "stage", "verdict", "bike", "reason"]
    row = {k: listing.get(k) for k in fields}
    if isinstance(row["images"], list):
        row["images"] = json.dumps(row["images"])
    with _lock, conn() as c:
        exists = c.execute("SELECT 1 FROM listings WHERE url=?", (row["url"],)).fetchone()
        if exists:
            sets = ", ".join(f"{k}=COALESCE(?, {k})" for k in fields[1:])
            c.execute(f"UPDATE listings SET {sets}, last_seen=? WHERE url=?",
                      [row[k] for k in fields[1:]] + [now(), row["url"]])
        else:
            c.execute(f"INSERT INTO listings ({', '.join(fields)}, first_seen, last_seen) "
                      f"VALUES ({', '.join('?' * len(fields))}, ?, ?)",
                      [row[k] for k in fields] + [now(), now()])


def set_fields(url, **kw):
    with _lock, conn() as c:
        sets = ", ".join(f"{k}=?" for k in kw)
        c.execute(f"UPDATE listings SET {sets} WHERE url=?", list(kw.values()) + [url])


def recent(limit=300, verdicts=None):
    q = "SELECT * FROM listings"
    args = []
    if verdicts:
        q += f" WHERE verdict IN ({','.join('?' * len(verdicts))})"
        args = list(verdicts)
    q += " ORDER BY first_seen DESC LIMIT ?"
    with conn() as c:
        return [dict(r) for r in c.execute(q, args + [limit]).fetchall()]


def counts():
    with conn() as c:
        rows = c.execute("SELECT COALESCE(verdict, stage, 'new') v, COUNT(*) n FROM listings GROUP BY 1").fetchall()
        return {r["v"]: r["n"] for r in rows}


def start_run():
    with _lock, conn() as c:
        return c.execute("INSERT INTO runs (started) VALUES (?)", (now(),)).lastrowid


def finish_run(run_id, stats, error=None):
    with _lock, conn() as c:
        c.execute("UPDATE runs SET finished=?, stats=?, error=? WHERE id=?",
                  (now(), json.dumps(stats), error, run_id))


def runs(limit=20):
    with conn() as c:
        out = []
        for r in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall():
            d = dict(r)
            d["stats"] = json.loads(d["stats"]) if d["stats"] else {}
            out.append(d)
        return out


def kv_get(k, default=None):
    with conn() as c:
        r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default


def kv_set(k, v):
    with _lock, conn() as c:
        c.execute("INSERT INTO kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
