import pytest

import main
import neev_weblead as wl


@pytest.fixture
def lead(client, monkeypatch):
    db = {"rows": [], "sent_recent": False}
    monkeypatch.setattr(wl, "_table_ready", {"ok": True})
    monkeypatch.setattr(wl, "_ip_hits", {})
    def fake_run(sql, args=()):
        if sql.startswith("INSERT"):
            db["rows"].append(args)
    def fake_qry(sql, args=()):
        if sql.startswith("UPDATE"):
            db.setdefault("crops", []).append(args)
            return [{"id": 1}] if db["rows"] else []
        return [{"id": 1}] if db["sent_recent"] else []
    monkeypatch.setattr(wl, "_db", {"run": fake_run, "qry": fake_qry})
    sent = []
    monkeypatch.setattr(wl, "botspace_send", lambda *a: (sent.append(a), (True, "200 ok"))[1])
    monkeypatch.delenv("TURNSTILE_SECRET", raising=False)
    db["sent"] = sent
    return db


def post(client, **kw):
    body = {"pincode": "152116", "phone": "98765 43210", "consent": True}
    body.update(kw)
    return client.post("/v2/web-lead", json=body)


def test_normalise_phone():
    assert wl.normalise_phone("+91 98765-43210") == "9876543210"
    assert wl.normalise_phone("09876543210") == "9876543210"
    assert wl.normalise_phone("९८७६५४३२१०") == "9876543210"
    assert wl.normalise_phone("5876543210") is None
    assert wl.normalise_phone("98765") is None


def test_off_mode_stores_but_never_sends(client, lead, monkeypatch):
    monkeypatch.delenv("WEBLEAD_MODE", raising=False)
    d = post(client).get_json()
    assert d["ok"] and d["sent"] is False and d["status"] == "not_sent_off"
    assert "wa.me/919719089000" in d["wa_link"]
    assert lead["sent"] == [] and len(lead["rows"]) == 1
    assert lead["rows"][0][0] == "9876543210" and lead["rows"][0][1] == "152116"


def test_test_mode_sends_only_to_allowlist(client, lead, monkeypatch):
    monkeypatch.setenv("WEBLEAD_MODE", "test")
    monkeypatch.setenv("WEBLEAD_TEST_PHONES", "+91 99999 00000")
    assert post(client).get_json()["status"] == "not_sent_test"
    d = post(client, phone="9999900000").get_json()
    assert d["status"] == "sent" and d["sent"] is True and len(lead["sent"]) == 1


def test_once_per_24h(client, lead, monkeypatch):
    monkeypatch.setenv("WEBLEAD_MODE", "live")
    lead["sent_recent"] = True
    d = post(client).get_json()
    assert d["status"] == "skipped_24h" and lead["sent"] == []


def test_no_dealer_no_send(client, lead, monkeypatch):
    monkeypatch.setenv("WEBLEAD_MODE", "live")
    d = post(client, pincode="380001").get_json()
    assert d["status"] == "no_dealer" and lead["sent"] == []


def test_validation_and_honeypot(client, lead):
    assert post(client, phone="12345").status_code == 400
    assert post(client, consent=False).status_code == 400
    assert post(client, pincode="12").status_code == 400
    d = post(client, website="spam").get_json()
    assert d["sent"] is False and lead["rows"] == []


def test_ip_rate_limit(client, lead):
    codes = [post(client).status_code for _ in range(wl.PER_IP_PER_HOUR + 1)]
    assert codes[-1] == 429 and codes[0] == 200


def test_template_payload_house_style(client):
    rows, _ = main.sheet_nearest("152116")
    slots = wl.dealer_slots(rows, main.extract_mobile, "152116")
    p = wl.template_payload("9876543210", "152116", slots)
    assert p["phone"] == "+919876543210"
    assert p["templateId"] == "neev_web_dealers_2" and len(p["variables"]) == 7
    assert all(v.strip() for v in p["variables"])
    assert p["variables"][1].startswith("*")
    one = wl.template_payload("9876543210", "152116", slots[:1])
    assert one["templateId"] == "neev_web_dealers_1" and len(one["variables"]) == 4


def test_crop_after_lead(client, lead):
    post(client)
    r = client.post("/v2/web-lead/crop", json={"phone": "9876543210", "crop": "wheat"})
    assert r.status_code == 200 and r.get_json()["crop"] == "wheat"
    assert lead["crops"][-1] == ("wheat", "9876543210")


def test_crop_rejects_unknown_crop_and_no_lead(client, lead):
    assert client.post("/v2/web-lead/crop", json={"phone": "9876543210", "crop": "ganja"}).status_code == 400
    assert client.post("/v2/web-lead/crop", json={"phone": "9876543210", "crop": "wheat"}).status_code == 404


def test_test_mode_skips_24h_block_16dec():
    import inspect, neev_weblead as w
    src = inspect.getsource(w.make_blueprint)
    assert 'elif recent and _mode() != "test"' in src
