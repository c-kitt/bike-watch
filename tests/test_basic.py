import os, tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["SCHEDULER_ENABLED"] = "false"
from app import db, filters, pipeline, judge, geo
from app.scrapers import common, craigslist, ebay, ALL

def test_card_text():
    t, p, l = common.split_card_text("Just listed\n$60\n$100\nTrek 800 Women's Bike - MTB\nNorth Kingstown, RI")
    assert (t, p, l) == ("Trek 800 Women's Bike - MTB", "$60", "North Kingstown, RI")

def test_prefilter():
    keep = lambda title, price=None, d=None: filters.prefilter({"title": title, "price": price, "distance_miles": d})[0]
    assert keep("Trek FX 2 Disc hybrid", "$350", 5)
    assert keep("Black hybrid bike", "$120")
    assert keep("Trek bike")
    assert not keep("Trek Marlin 4 Mountain Bike", "$300")
    assert not keep("Giant Upland Bike", "$150")
    assert not keep("Trek Precaliber 20\" Bicycle")
    assert not keep("Trek FX 2", "$400", 80)
    assert not keep("Trek Commuter Pro RT Flare RT Bike Light Set")
    assert not keep("Trek Road Bike")
    assert keep("Trek FX 1 stagger women's", "$300")

def test_cookies():
    c = common.parse_cookie_env("c_user=1; xs=abc%3A1")
    assert [x["name"] for x in c] == ["c_user", "xs"]
    c = common.parse_cookie_env('[{"name":"xs","value":"v","domain":".facebook.com","path":"/","httpOnly":true}]')
    assert c[0]["httpOnly"] is True

def test_cl_parse():
    html = '''<ol><li class="cl-static-search-result" title="Trek FX"><a href="https://providence.craigslist.org/bik/d/cranston-trek-fx/123.html">
      <div class="title">Trek FX 2</div><div class="details"><div class="price">$350</div><div class="location">Cranston</div></div></a></li></ol>'''
    r = craigslist._parse_static(html)
    assert r[0]["title"] == "Trek FX 2" and r[0]["price"] == "$350" and r[0]["location"] == "Cranston"

def test_ebay_parse():
    html = '''<ul><li class="s-item"><a class="s-item__link" href="https://www.ebay.com/itm/999?x=1">x</a>
      <div class="s-item__title">New Listing Trek FX 1</div><span class="s-item__price">$300.00</span>
      <span class="s-item__location">from Warwick, RI</span><img src="i.jpg"></li></ul>'''
    r = ebay._parse(html)
    assert r[0]["url"].endswith("/itm/999") and r[0]["title"] == "Trek FX 1"

def test_pipeline(monkeypatch):
    db.init()
    class Fake:
        @staticmethod
        def search():
            return [common.listing("fake", "u1", "Trek FX 2 black", "$250", "Cranston, RI"),
                    common.listing("fake", "u2", "Giant hybrid", "$200", "Warwick, RI"),
                    common.listing("fake", "u3", "Trek FX 3", "$300", "Pawtucket, RI")], []
        @staticmethod
        def details(items):
            return {"u1": {"description": "matte black", "images": [], "posted": "2026-12-15"},
                    "u3": {"description": "old", "posted": "2026-10-01"}}
    monkeypatch.setitem(ALL, "fake", Fake)
    monkeypatch.setattr(geo, "distance_miles", lambda loc: 5.0)
    monkeypatch.setattr(judge, "judge", lambda it, imgs: {"verdict": "possible", "bike": "1", "reason": "test"})
    sent = []
    monkeypatch.setattr(pipeline.notify, "match_alert", lambda it: sent.append(it["url"]) or True)
    st = pipeline.run_scan(["fake"])
    assert st["fake"]["new"] == 3 and st["fake"]["matches"] == 1 and sent == ["u1"]
    assert db.get_listing("u2")["reason"] == "other brand"
    assert "before theft" in db.get_listing("u3")["reason"]
    st = pipeline.run_scan(["fake"])
    assert st["fake"]["new"] == 0
    # dashboard renders
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        for show in ("matches", "judged", "all"):
            r = c.get(f"/?show={show}")
            assert r.status_code == 200 and "Bike Watch" in r.text
        assert "Trek FX 2 black" in c.get("/").text
        assert c.get("/reference/bike-1.jpg").status_code == 200

def test_refs_build():
    blocks = judge._refs()
    assert sum(b["type"] == "image" for b in blocks) == 3

def test_static_site(tmp_path, monkeypatch):
    from app import run_once
    db.init()
    monkeypatch.setattr(run_once, "SITE_DIR", tmp_path / "site")
    run_once.apply_dismissed()
    assert db.get_listing("https://www.craigslist.org/view/d/cranston-new-trek-hybrid-bicycles-fx/tQjpBzBZ3V1TFnUsHPVRm7")["verdict"] == "dismissed"
    run_once.build_site()
    html = (tmp_path / "site" / "index.html").read_text()
    assert "Bike Watch" in html and 'href="checked.html"' in html and "reference/bike-1.jpg" in html
    assert (tmp_path / "site" / "reference" / "bike-1.jpg").exists()
    assert (tmp_path / "site" / "all.html").exists()

def test_prefilter_round2():
    keep = lambda title, loc=None: filters.prefilter({"title": title, "location": loc})[0]
    for bad in ["Star Trek Deep Space Nine Model Ship", "Trek Pilot 2.1", "Trek OCLV 5200", "Trek 200 (7 to 11 yr old)",
                "Trek Lexa Road Bicycle", "Trek Mountainbike Frame M", "Trek Tag A Long Bike 20 Inch", "Trek 1.2",
                "Trek 2100 Composite Road Bicycle", "Trek MT 60", "Trek Navigator 200 Comfort Hybrid", "Trek 620 Bike"]:
        assert not keep(bad), bad
    assert not keep("Trek Hybrid Bicycle", "Mebane, NC")
    assert not keep("Trek Bicycle", "NC")
    assert keep("Trek Hybrid Bicycle", "Cranston, RI")
    assert keep("Trek FX 2 Disc", "Cambridge area")
    assert keep("2012 Trek hybrid", "Attleboro, MA")
