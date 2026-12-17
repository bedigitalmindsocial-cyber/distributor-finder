import main
import neev_content
from test_content import doc

KEY = {"X-Admin-Key": main.ADMIN_KEY}


def fresh(monkeypatch):
    monkeypatch.setattr(neev_content, "STORE", neev_content.ContentStore())


def test_publish_requires_key(client, monkeypatch):
    fresh(monkeypatch)
    r = client.post("/admin/content", json=doc())
    assert r.status_code == 401


def test_publish_returns_rejections(client, monkeypatch):
    fresh(monkeypatch)
    d = doc(messages=[{"key": "THANKS", "lang": "pa", "text": "ਧੰਨਵਾਦ ₹50"}])
    r = client.post("/admin/content", json=d, headers=KEY)
    j = r.get_json()
    assert r.status_code == 200 and j["ok"] is True
    assert j["rejected"] == [{"tab": "messages", "key": "THANKS", "lang": "pa", "reason": "price"}]
    assert neev_content.STORE.card("4355", "hi")["name"] == "4355 गेहूं"


def test_publish_rejects_non_object(client, monkeypatch):
    fresh(monkeypatch)
    r = client.post("/admin/content", data="nope", headers=KEY, content_type="application/json")
    assert r.status_code == 400


def test_status_after_publish(client, monkeypatch):
    fresh(monkeypatch)
    monkeypatch.setenv("CONTENT_MODE", "test")
    client.post("/admin/content", json=doc(), headers=KEY)
    j = client.get("/admin/content/status", headers=KEY).get_json()
    assert j["version"] == "2026-12-18T10:00:00Z"
    assert j["mode"] == "test"
    assert j["counts"]["content"] == 1 and j["counts"]["live"] == 5
