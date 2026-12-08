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
    got = {m: client.get(f"/v2/menu?month={m}").get_json() for m in range(1, 13)}
    for m, j in got.items():
        first = min(k for k, v in got.items() if v["rows"] == j["rows"])
        assert j["menu_id"] == "M%d" % first
    assert got[12]["menu_id"] == "M12"


def test_default_month_is_india_time(client, monkeypatch):
    monkeypatch.setattr(neev_menu, "_now_ist", lambda: datetime.datetime(2027, 3, 1, 1, 0))
    assert client.get("/v2/menu").get_json()["month"] == 3


def test_ist_rolls_month_before_utc():
    utc = datetime.datetime(2026, 11, 30, 19, 0, tzinfo=datetime.timezone.utc)  # 00:30 IST on 1 Dec
    assert neev_menu.ist(utc).month == 12


def test_bad_month(client):
    assert client.get("/v2/menu?month=13").status_code == 400
    assert client.get("/v2/menu?month=abc").status_code == 400


def test_rows_carry_codes_and_no_typed_number_menu(client):
    j = client.get("/v2/menu?month=12").get_json()
    assert "text_hi" not in j
    assert j["code_1"] == j["rows"][0]["code"] == "2224"


def test_data_matches_kb_build():
    import json, os
    kb = os.path.expanduser("~/Downloads/neev-botspace/kb/out/menu_by_month.json")
    if os.path.exists(kb):
        mine = json.load(open(os.path.join(os.path.dirname(neev_menu.__file__), "data", "menu_by_month.json")))
        assert mine == json.load(open(kb)), "copy kb/out/menu_by_month.json into data/"
