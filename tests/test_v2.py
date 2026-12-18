import os

import main

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
RATE_LINE = "रेट और स्टॉक के लिए डीलर से सीधे बात करें"


def test_normalise_hindi_digits_and_spaces():
    from neev_v2 import normalise_pincode
    assert normalise_pincode("१२५ ००१") == "125001"
    assert normalise_pincode(" 125-001 ") == "125001"
    assert normalise_pincode("12500") is None
    assert normalise_pincode("hisar") is None


def test_dealers_exact(client):
    r = client.get("/v2/dealers?pincode=125001")
    assert r.status_code == 200
    d = r.get_json()
    assert d["ok"] is True
    assert d["pincode"] == "125001"
    assert d["match_level"] == main.sheet_nearest("125001")[1]
    assert len(d["dealers"]) == 5
    assert d["dealers"][0]["pincode"] == "125001"
    assert d["dealers"][0]["mobile"] == "9306401471"
    assert set(d["dealers"][0]) == {"name", "address", "address_hi", "mobile", "mobiles", "pincode"}


def test_dealers_accepts_hindi_digits(client):
    d = client.get("/v2/dealers?pincode=" + "१२५००१").get_json()
    assert d["pincode"] == "125001"
    assert len(d["dealers"]) == 5


def test_out_of_area(client):
    d = client.get("/v2/dealers?pincode=380001").get_json()
    assert d["ok"] is True
    assert d["match_level"] == "none"
    assert d["dealers"] == []
    assert "97190 89000" in d["message_hi"]


def test_bad_pincode(client):
    r = client.get("/v2/dealers?pincode=abc")
    assert r.status_code == 400
    assert r.get_json() == {"ok": False, "error": "bad_pincode"}


def test_no_price_in_message(client):
    msg = client.get("/v2/dealers?pincode=125001").get_json()["message_hi"]
    assert "₹" not in msg
    assert RATE_LINE in msg
    assert msg.count("रेट") == 1


def test_message_lists_dealers_and_so(client):
    msg = client.get("/v2/dealers?pincode=125001").get_json()["message_hi"]
    assert "125001" in msg
    assert "1. *बालाजी कृषि स्टोर* (बांदाहेड़ी)" in msg
    assert "93064 01471" in msg
    assert "नीव सीड्स" in msg and "नींव" not in msg


def test_fallback_so(client):
    d = client.get("/v2/dealers?pincode=125001").get_json()
    assert d["so"] == {"name_hi": "नीव सीड्स", "mobile": "9719089000", "source": "fallback"}


def test_wa_unchanged(client):
    for p in ("125001", "999999"):
        expected = open(os.path.join(FIX, f"wa_{p}.txt"), "rb").read()
        assert client.get(f"/wa?pincode={p}").data == expected


def test_fallback_so_not_called_officer(client):
    msg = client.get("/v2/dealers?pincode=125001").get_json()["message_hi"]
    assert "अफ़सर" not in msg
    assert "और मदद के लिए नीव सीड्स:\n📞 97190 89000" in msg


def test_flat_fields_for_botspace(client, monkeypatch):
    """Botspace writes contact properties from flat fields: dealers_shown and date (IST)."""
    import datetime
    import neev_v2
    monkeypatch.setattr(neev_v2, "_today_ist", lambda: datetime.date(2026, 12, 9))
    d = client.get("/v2/dealers?pincode=125001").get_json()
    assert d["date"] == "2026-12-09"
    names = [x["name"] for x in d["dealers"]]
    assert d["dealers_shown"] == ", ".join(names)
    assert d["dealers_count"] == 5
    out = client.get("/v2/dealers?pincode=380001").get_json()
    assert out["dealers_shown"] == "" and out["dealers_count"] == 0 and out["date"] == "2026-12-09"


def test_pincode_inside_a_sentence():
    from neev_v2 import normalise_pincode
    assert normalise_pincode("पिनकोड 125001") == "125001"
    assert normalise_pincode("125001 हिसार") == "125001"
    assert normalise_pincode("मेरा पिन १२५००१ है") == "125001"
    assert normalise_pincode("125001 या 125005") is None   # two pincodes: ask again
    assert normalise_pincode("फ़ोन 9306401471") is None     # 10-digit mobile is not a pincode


def test_v2_dealers_fills_district_and_state(client):
    j = client.get("/v2/dealers?pincode=125001").get_json()
    assert j["district"] == "Hisar" and j["state"] == "Haryana"
    # 2019 data names the old parent district for later splits (Shamli, Malerkotla...):
    # keep the place out of the farmer's message, CRM fields only
    assert "आपके पिनकोड 125001 के पास" in j["message_hi"]


def test_v2_message_has_no_english_place(client):
    j = client.get("/v2/dealers?pincode=152116").get_json()
    assert "FAZILKA" not in j["message_hi"] and "Fazilka" not in j["message_hi"]


def test_v2_resolve(client):
    j = client.get("/v2/resolve?q=hisar").get_json()
    assert j["ok"] and j["candidates"][0]["district"] == "Hisar"


def test_v2_resolve_empty(client):
    j = client.get("/v2/resolve?q=asdfgh").get_json()
    assert j["ok"] and j["candidates"] == []


def test_v2_dealers_by_place_single(client):
    j = client.get("/v2/dealers?place=hisar").get_json()
    assert j["ok"] and j["pincode"].startswith("125")


def test_v2_dealers_by_place_ambiguous(client):
    j = client.get("/v2/dealers?place=bhadauli").get_json()
    assert j["ok"] and j["need_choice"] and 2 <= len(j["candidates"]) <= 3


def test_v2_dealers_unknown_place(client):
    r = client.get("/v2/dealers?place=asdfgh")
    assert r.status_code == 400 and r.get_json()["error"] == "place_not_found"


# The bot sends whatever the farmer typed as ?pincode= (Task 12, 8 Dec: "Hisar" got bad_pincode).
def test_town_typed_in_pincode_field(client):
    j = client.get("/v2/dealers?pincode=Hisar").get_json()
    assert j["ok"] and j["pincode"] == "125001" and j["district"] == "Hisar"


def test_hindi_town_typed_in_pincode_field(client):
    j = client.get("/v2/dealers?pincode=हिसार").get_json()
    assert j["ok"] and j["pincode"] == "125001"


def test_ambiguous_town_in_pincode_field_is_400(client):
    r = client.get("/v2/dealers?pincode=bhadauli")
    j = r.get_json()
    assert r.status_code == 400 and j["error"] == "need_choice" and 2 <= len(j["candidates"]) <= 3


def test_digits_that_are_not_a_pincode_stay_bad_pincode(client):
    r = client.get("/v2/dealers?pincode=2224")
    assert r.status_code == 400 and r.get_json() == {"ok": False, "error": "bad_pincode"}


def test_everyday_word_in_pincode_field_is_not_a_town(client):
    # 9 Dec 2026, live: "Hello" typed to the bot came back as a Jalandhar dealer list
    for w in ("Hello", "rate", "haan", "kya", "Punjab"):
        r = client.get("/v2/dealers?pincode=" + w)
        assert r.status_code == 400, w


def test_message_has_hindi_address_and_every_mobile():
    """Chirag 9 Dec 2026: the old dealer message had the full address and all mobile numbers; keep both."""
    from neev_v2 import farmer_message, hindi_address
    hi = ("एस.पी. सिंह एग्रो ट्रेडर्स (जटऊ)\nपता: नारखी रोड जट्टऊ, जिला-फिरोजाबाद, राज्य-उत्तर प्रदेश, "
          "पिनकोड-283203, मोबाइल नंबर-7505821866, 9897361858")
    assert hindi_address(hi) == "नारखी रोड जट्टऊ, जिला-फिरोजाबाद, राज्य-उत्तर प्रदेश, पिनकोड-283203"
    d = {"name": "एस.पी. सिंह एग्रो ट्रेडर्स (जटऊ)", "address_hi": hindi_address(hi),
         "mobile": "7505821866", "mobiles": "7505821866, 9897361858"}
    msg = farmer_message("283203", [d], {"source": "fallback", "mobile": "9719089000"})
    assert "📍 नारखी रोड जट्टऊ, जिला-फिरोजाबाद" in msg
    assert "📞 75058 21866, 98973 61858" in msg


def test_payload_carries_all_mobiles_and_hindi_address(client):
    d = client.get("/v2/dealers?pincode=125001").get_json()["dealers"][0]
    assert d["mobile"] == "9306401471" and d["mobiles"] == "9306401471"
    assert d["address_hi"] == "बस स्टैंड के पास, हिसार"


def test_short_m_label_is_cut_from_address():
    from neev_v2 import hindi_address
    hi = "बालाजी कृषि स्टोर (बांदाहेड़ी)\nपता: बस स्टैंड के पास, बंदाहेड़ी, हिसार (हरियाणा), पिन कोड:125001, एम:93064 01471"
    assert hindi_address(hi) == "बस स्टैंड के पास, बंदाहेड़ी, हिसार (हरियाणा), पिन कोड:125001"


def test_dealer_names_bold_and_blocks_spaced():
    from neev_v2 import farmer_message
    ds = [{"name": "एस.पी. सिंह एग्रो ट्रेडर्स (जटऊ)", "address_hi": "नारखी रोड", "mobiles": "7505821866"},
          {"name": "भारत बीज केंद्र", "address_hi": "", "mobiles": "9812341306"}]
    msg = farmer_message("283203", ds, {"source": "fallback", "mobile": "9719089000"})
    assert "1. *एस.पी. सिंह एग्रो ट्रेडर्स* (जटऊ)" in msg
    assert "2. *भारत बीज केंद्र*" in msg
    assert "75058 21866\n\n2." in msg
    assert "और मदद के लिए नीव सीड्स:\n📞 97190 89000\n\nरेट और स्टॉक" in msg


def test_town_name_reply_names_the_town_not_the_pin():
    import neev_v2
    msg = neev_v2.farmer_message("125001", [{"name": "A", "mobile": "9876543210"}], {"source": "fallback", "mobile": "9719089000"}, town="हिसार")
    assert msg.startswith("हिसार के पास नीव सीड्स के डीलर:") and "पिनकोड" not in msg.split("\n")[0]
    assert neev_v2.farmer_message("125001", [{"name": "A", "mobile": "9876543210"}], {"source": "fallback", "mobile": "9719089000"}).startswith("आपके पिनकोड 125001 के पास")


def test_every_pin_ask_also_offers_a_town_name():
    import json, neev_router as r
    d = json.load(open("data/messages_hi_default.json", encoding="utf-8"))
    asks = [v for k, v in d.items() if "पिनकोड" in v and k not in ("R_PIN_WRONG", "PIN_WRONG")]
    asks += [r.PIN_LINE, r.PIN_LINE_PLAIN, r.PIN_WHY, r.PIN_REMIND, r.PRICE_AT_PIN, r.OK_AT_PIN]
    missing = [a[:40] for a in asks if "कस्ब" not in a]
    assert not missing, missing
