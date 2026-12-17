from neev_content import ContentStore

HI_CARD = "*नीव सीड्स 4355 गेहूं*\n\nरेट और स्टॉक आपके पास का डीलर बताएगा।"


def doc(version="2026-12-18T10:00:00Z", **over):
    d = {
        "version": version,
        "products": [{"code": "4355", "live": True, "crop": "गेहूं"},
                     {"code": "4357", "live": True, "crop": "गेहूं"},
                     {"code": "2772", "live": True, "crop": "सरसों"},
                     {"code": "4547", "live": True, "crop": "बरसीम"},
                     {"code": "3808", "live": True, "crop": "चारा"},
                     {"code": "1001", "live": False, "crop": "बरसीम"}],
        "content": [{"code": "4355", "lang": "hi", "name": "4355 गेहूं", "text": HI_CARD,
                     "poster": "https://neevseeds.com/a.webp", "video": "", "voice": "https://neevseeds.com/v.ogg"}],
        "menus": [{"month": "Dec", "slots": ["4355", "4357", "2772", "4547"]},
                  {"month": "Fallback", "slots": ["4355"]}],
        "messages": [{"key": "THANKS", "lang": "hi", "text": "धन्यवाद जी 🙏"}],
        "buttons": [{"key": "CARD.dealer", "lang": "hi", "label": "डीलर बताओ"}],
    }
    d.update(over)
    return d


def test_fallback_pa_to_hi():
    s = ContentStore()
    s.load(doc())
    assert s.text("THANKS", "pa") == "धन्यवाद जी 🙏"
    assert s.card("4355", "en")["text"] == HI_CARD


def test_price_rejected():
    s = ContentStore()
    s.load(doc())
    bad = doc("2026-12-18T11:00:00Z")
    bad["content"][0] = dict(bad["content"][0], text=HI_CARD + " रेट 1200 रुपये")
    out = s.load(bad)
    assert any(r["key"] == "4355" and r["reason"] == "price" for r in out["rejected"])
    assert s.card("4355", "hi")["text"] == HI_CARD


def test_brand_rejected():
    s = ContentStore()
    out = s.load(doc(messages=[{"key": "THANKS", "lang": "hi", "text": "नींव सीड्स"}]))
    assert out["rejected"][0]["reason"] == "brand"
    assert s.text("THANKS", "hi") is None


def test_bad_row_keeps_last_good():
    s = ContentStore()
    s.load(doc())
    v2 = doc("2026-12-18T12:00:00Z")
    v2["content"][0] = dict(v2["content"][0], text="")
    s.load(v2)
    assert s.card("4355", "hi")["text"] == HI_CARD


def test_older_version_ignored():
    s = ContentStore()
    s.load(doc("2026-12-18T12:00:00Z", messages=[{"key": "THANKS", "lang": "hi", "text": "नया"}]))
    out = s.load(doc("2026-12-18T10:00:00Z", messages=[{"key": "THANKS", "lang": "hi", "text": "पुराना"}]))
    assert out.get("ignored") is True
    assert s.text("THANKS", "hi") == "नया"


def test_voice_must_be_ogg():
    s = ContentStore()
    d = doc()
    d["content"][0] = dict(d["content"][0], voice="https://x.com/a.mp3")
    out = s.load(d)
    assert any(r["reason"] == "voice_not_ogg" for r in out["rejected"])
    assert s.card("4355", "hi")["voice"] == ""


def test_menu_max4_live_only():
    s = ContentStore()
    s.load(doc(menus=[{"month": "Dec", "slots": ["1001", "4355", "4357", "2772", "4547", "3808"]}]))
    assert [r["code"] for r in s.menu(12, "hi")] == ["4355", "4357", "2772", "4547"]


def test_length_limits():
    s = ContentStore()
    out = s.load(doc(buttons=[{"key": "CARD.dealer", "lang": "hi", "label": "क" * 21}]))
    assert out["rejected"][0]["reason"] == "too_long"
    assert s.button("CARD.dealer", "hi") is None


def test_mode_and_allowed(monkeypatch):
    s = ContentStore()
    monkeypatch.delenv("CONTENT_MODE", raising=False)
    assert s.mode() == "off" and not s.allowed("8427306616")
    monkeypatch.setenv("CONTENT_MODE", "test")
    monkeypatch.setenv("CONTENT_TEST_PHONES", "918427306616")
    assert s.allowed("8427306616") and not s.allowed("9999999999")
    monkeypatch.setenv("CONTENT_MODE", "live")
    assert s.allowed("9999999999")


def test_snapshot_restore_roundtrip():
    import json
    s = ContentStore()
    s.load(doc())
    t = ContentStore()
    t.restore(json.loads(json.dumps(s.snapshot(), ensure_ascii=False)))
    assert t.card("4355", "pa") == s.card("4355", "pa")
    assert t.menu(12, "hi") == s.menu(12, "hi") and t.version == s.version
