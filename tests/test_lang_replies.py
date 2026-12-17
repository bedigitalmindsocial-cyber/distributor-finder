import neev_content
import neev_router
from test_content import doc


def store(monkeypatch, msgs):
    s = neev_content.ContentStore()
    s.load(doc(messages=msgs))
    monkeypatch.setattr(neev_content, "STORE", s)
    monkeypatch.setattr(neev_content, "_BOOT", {"done": True, "at": 0})


def test_route_lang_pa_uses_sheet_text(client, monkeypatch):
    store(monkeypatch, [{"key": "R_THANKS", "lang": "pa", "text": "ਧੰਨਵਾਦ ਜੀ 🙏"}])
    j = client.get("/v2/route?m=thank you ji&lang=pa").get_json()
    assert j["reply_hi"] == neev_router.THANKS
    assert j["reply"] == "ਧੰਨਵਾਦ ਜੀ 🙏"


def test_route_lang_missing_falls_back(client, monkeypatch):
    store(monkeypatch, [])
    j = client.get("/v2/route?m=thank you ji&lang=en").get_json()
    assert j["reply"] == neev_router.THANKS


def test_route_hindi_sheet_edit_applies(client, monkeypatch):
    store(monkeypatch, [{"key": "R_THANKS", "lang": "hi", "text": "बहुत धन्यवाद जी"}])
    j = client.get("/v2/route?m=thank you ji").get_json()
    assert j["reply"] == "बहुत धन्यवाद जी"


def test_hindi_prefill_any_lang(client, monkeypatch):
    store(monkeypatch, [{"key": "D_HEAD", "lang": "pa", "text": "ਪਿੰਨਕੋਡ {pin} ਦੇ ਨੇੜੇ ਨੀਵ ਸੀਡਜ਼ ਦੇ ਡੀਲਰ:"}])
    j = client.get("/v2/route?m=डीलर 125001&lang=pa").get_json()
    assert j["next"] == "dealers" and j["pincode"] == "125001"
    d = client.get("/v2/dealers?pincode=125001&lang=pa").get_json()
    assert d["message"].startswith("ਪਿੰਨਕੋਡ 125001 ਦੇ ਨੇੜੇ") and d["message_hi"].startswith("आपके पिनकोड 125001")


def test_dealers_message_default_lang_is_hindi(client, monkeypatch):
    store(monkeypatch, [])
    d = client.get("/v2/dealers?pincode=125001").get_json()
    assert d["message"] == d["message_hi"]
