import neev_content
import neev_v3
from test_content import doc


def store(monkeypatch, d=None):
    s = neev_content.ContentStore()
    s.load(d or doc())
    monkeypatch.setattr(neev_content, "STORE", s)
    monkeypatch.setattr(neev_content, "_BOOT", {"done": True, "at": 0})
    return s


def calls(monkeypatch):
    sent = []
    monkeypatch.setattr(neev_v3, "_post", lambda path, body, timeout=5: (sent.append((path, body)) or (200, "ok")))
    return sent


def test_detect_gurmukhi():
    assert neev_v3.detect_lang("ਕਣਕ ਦਾ ਬੀਜ") == "pa"


def test_detect_devanagari():
    assert neev_v3.detect_lang("गेहूं का बीज कहाँ मिलेगा") == "hi"


def test_detect_hinglish_is_hi():
    assert neev_v3.detect_lang("gehu ka beej kaha milega") == "hi"


def test_detect_english():
    assert neev_v3.detect_lang("where can I buy the wheat seed") == "en"


def test_confirm_only_when_lang_empty(client, monkeypatch):
    store(monkeypatch)
    j = client.get("/v3/lang?m=ਕਣਕ").get_json()
    assert j == {"ok": True, "lang": "pa", "confirm": True}
    j = client.get("/v3/lang?m=ਕਣਕ&lang=hi").get_json()
    assert j["lang"] == "hi" and j["confirm"] is False
    j = client.get("/v3/lang?m=गेहूं").get_json()
    assert j["lang"] == "hi" and j["confirm"] is False


def test_card_send_order(client, monkeypatch):
    store(monkeypatch, doc(content=[{"code": "4355", "lang": "hi", "name": "4355 गेहूं", "text": "कार्ड",
                                     "poster": "https://n.com/p.webp", "video": "https://n.com/v.mp4",
                                     "voice": "https://n.com/a.ogg"}]))
    monkeypatch.setenv("CONTENT_MODE", "live")
    sent = calls(monkeypatch)
    j = client.get("/v3/card?code=4355&lang=pa&phone=918427306616").get_json()
    assert [b["mediaType"] for _, b in sent] == ["audio", "image", "video"]
    assert all(p.endswith("/message/send-session-media-message") for p, _ in sent)
    assert sent[0][1]["phone"] == "+918427306616"
    assert j["text"] == "कार्ड" and j["sent"] == ["voice", "poster", "video"]


def test_missing_media_skipped(client, monkeypatch):
    store(monkeypatch)  # 4355 has poster + voice, no video
    monkeypatch.setenv("CONTENT_MODE", "live")
    sent = calls(monkeypatch)
    j = client.get("/v3/card?code=4355&lang=hi&phone=8427306616").get_json()
    assert [b["mediaType"] for _, b in sent] == ["audio", "image"] and j["sent"] == ["voice", "poster"]


def test_card_mode_off_sends_nothing(client, monkeypatch):
    store(monkeypatch)
    monkeypatch.delenv("CONTENT_MODE", raising=False)
    sent = calls(monkeypatch)
    j = client.get("/v3/card?code=4355&lang=hi&phone=8427306616").get_json()
    assert sent == [] and j["sent"] == [] and j["text"]


def test_card_unknown_code_fallback(client, monkeypatch):
    store(monkeypatch)
    j = client.get("/v3/card?code=9999&lang=hi&phone=1").get_json()
    assert j["ok"] is True and j["text"] == "नीचे बटन दबाइए, हम आपके पास का डीलर बता देंगे।"


def test_menu_rows_padded(client, monkeypatch):
    store(monkeypatch, doc(menus=[{"month": "Dec", "slots": ["4355", "4357"]}]))
    j = client.get("/v3/menu?lang=hi&month=12").get_json()
    assert j["count"] == 2 and j["row1"] == "4355 गेहूं" and j["code2"] == "4357"
    assert j["row3"] == "" and j["code4"] == "" and j["body"]


def test_msgs_fallback_to_constant(client, monkeypatch):
    monkeypatch.setattr(neev_content, "STORE", neev_content.ContentStore())
    monkeypatch.setattr(neev_content, "_BOOT", {"done": True, "at": 0})
    j = client.get("/v3/msgs?lang=pa&keys=THANKS,R_PIN_LINE,NOPE").get_json()
    assert j["THANKS"].startswith("धन्यवाद") and "पिनकोड" in j["R_PIN_LINE"] and j["NOPE"] == ""


def test_btn_dots_to_underscores(client, monkeypatch):
    store(monkeypatch)
    j = client.get("/v3/btn?lang=en").get_json()
    assert j["CARD_dealer"] == "डीलर बताओ" and j["MENU_lang"] == "भाषा बदलें"
