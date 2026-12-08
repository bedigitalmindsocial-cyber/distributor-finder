import datetime
import neev_menu


def test_menu_for_given_month(client):
    r = client.get("/v2/menu?month=12")
    assert r.status_code == 200
    j = r.get_json()
    assert j["ok"] and j["month"] == 12
    assert j["rows"][0]["code"] == "2224"
    assert j["row_1"] == j["rows"][0]["title"]
    assert j["count"] == len(j["rows"])
    # unused row slots are present but empty, so Botspace can map row_1..row_8
    assert all(f"row_{i}" in j for i in range(1, 9))


def test_identical_months_share_menu_id(client):
    a = client.get("/v2/menu?month=10").get_json()
    b = client.get("/v2/menu?month=11").get_json()
    assert a["rows"] == b["rows"] and a["menu_id"] == b["menu_id"] == "m10"
    assert client.get("/v2/menu?month=12").get_json()["menu_id"] == "m12"


def test_default_month_is_india_time(client, monkeypatch):
    monkeypatch.setattr(neev_menu, "_now_ist", lambda: datetime.datetime(2027, 3, 1, 1, 0))
    assert client.get("/v2/menu").get_json()["month"] == 3


def test_ist_rolls_month_before_utc():
    utc = datetime.datetime(2026, 11, 30, 19, 0, tzinfo=datetime.timezone.utc)  # 00:30 IST on 1 Dec
    assert neev_menu.ist(utc).month == 12


def test_bad_month(client):
    assert client.get("/v2/menu?month=13").status_code == 400
    assert client.get("/v2/menu?month=abc").status_code == 400


def test_text_menu_numbered(client):
    j = client.get("/v2/menu?month=12").get_json()
    assert j["text_hi"].splitlines()[1].startswith("1. 2224")
