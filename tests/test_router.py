"""Message router: every farmer message gets an intent, a Hindi reply and a next step.
Cases are real messages from the Dec 2025 to Dec 2026 Botspace log (names, phones and pincodes removed)."""
import pytest

import neev_router as R


def r(msg, **ctx):
    return R.route(msg, **ctx)


# ---------- never silent ----------
@pytest.mark.parametrize("msg", ["", "   ", "kuch bhi", "😊", "a", "????", "asdf qwer", "?"])
def test_every_message_gets_a_reply(msg):
    out = r(msg)
    assert out["reply_hi"].strip(), msg
    assert out["next"] in R.NEXT_STEPS


def test_only_other_bots_auto_replies_get_no_reply():
    # replying to another business's auto-reply makes two bots talk forever
    for m in ["Thank you for contacting Shree Traders! Please let us know how we can help you.",
              "We're unavailable right now but will get back to you soon"]:
        assert r(m)["next"] == "none" and r(m)["reply_hi"] == ""


# ---------- pincode ----------
@pytest.mark.parametrize("msg,pin", [("125001", "125001"), ("mera pin 125001 hai", "125001"),
                                     ("पिनकोड १२५००१", "125001"), ("125 001", "125001")])
def test_pincode_goes_to_dealers(msg, pin):
    out = r(msg)
    assert out["intent"] == "pincode" and out["next"] == "dealers" and out["pincode"] == pin


@pytest.mark.parametrize("msg", ["12500", "1250011", "pin 12500 hai"])
def test_wrong_digit_count_is_reasked(msg):
    out = r(msg, stage="pincode_pending")
    assert out["intent"] == "pincode_wrong" and out["next"] == "ask_pincode"
    assert "6 अंकों" in out["reply_hi"]


def test_phone_number_is_not_a_pincode():
    out = r("9719089000")
    assert out["intent"] != "pincode"


# ---------- product codes ----------
@pytest.mark.parametrize("msg,code", [("4355", "4355"), ("Want more information about 2224", "2224"),
                                      ("2224 ki jankari", "2224"), ("hello 3808", "3808"),
                                      ("जानना चाहते हैं 4355 की खासियत?", "4355"),
                                      ("@Neev 2511", "2511")])
def test_code_opens_card(msg, code):
    out = r(msg)
    assert out["product_code"] == code and out["next"] == "product_card", msg


@pytest.mark.parametrize("msg", ["322240", "2224 chahiye pin 272001", "2021 se kheti kar raha hu",
                                 "1001 rupay bhej diye"])
def test_codes_inside_numbers_years_and_money_are_ignored(msg):
    out = r(msg)
    assert out["product_code"] in ("", "2224"), msg
    if "272001" in msg:
        assert out["product_code"] == "2224" and out["pincode"] == "272001" and out["next"] == "dealers"


def test_pusa_1401_is_paddy_not_moong():
    out = r("Pusa 1401 dhan ka beej chahiye")
    assert out["product_code"] != "1401" and out["crop"] == "धान"


# ---------- ad pre-filled messages (old flows that answered them are off) ----------
def test_ad_dealer_prefill_asks_pincode_with_product():
    out = r("मेरे नज़दीकी 4355 गेहूँ के डीलर का पता बताइये।")
    assert out["product_code"] == "4355" and out["next"] == "ask_pincode" and out["intent"] == "where_to_buy"


def test_ad_rate_prefill_answers_price_and_asks_pincode():
    out = r("नीव 4355 का क्या रेट है?")
    assert out["intent"] == "price" and out["product_code"] == "4355" and out["next"] == "ask_pincode"


# ---------- price / where / quality ----------
@pytest.mark.parametrize("msg", ["rate kya hai", "kimat batao", "भाव क्या है", "price", "2 kg ka rate",
                                 "kitne ka hai packet", "रेट क्या है", "rate kya h"])
def test_price(msg):
    out = r(msg)
    assert out["intent"] == "price" and out["next"] == "ask_pincode", msg
    assert "डीलर" in out["reply_hi"]
    assert not any(ch in out["reply_hi"] for ch in "₹"), "never a price"


@pytest.mark.parametrize("msg", ["seed treatment karna jaruri hai", "वेरेटी कौन सी है", "pratap"])
def test_price_traps(msg):
    assert r(msg)["intent"] != "price", msg


@pytest.mark.parametrize("msg", ["kaha milega", "dealer ka number do", "najdeek dukan batao",
                                 "मेरे नज़दीकी डीलर का पता बताइये।", "beej kahan milega",
                                 "hisar me distributor kaun hai"])
def test_where_to_buy(msg):
    out = r(msg)
    assert out["intent"] == "where_to_buy" and out["next"] == "ask_pincode", msg


@pytest.mark.parametrize("msg", ["asli beej hai kya", "guarantee hai kya", "nakli to nahi"])
def test_quality(msg):
    assert r(msg)["intent"] == "seed_quality", msg


# ---------- side doors ----------
@pytest.mark.parametrize("msg", ["job chahiye", "bsc agriculture fresher hu", "resume bhej raha hu",
                                 "naukri", "vacancy hai kya", "Neev Careers | General | Main job ke liye"])
def test_job(msg):
    out = r(msg)
    assert out["intent"] == "job" and out["next"] == "careers", msg


def test_jobner_is_not_a_job():
    assert r("jobner")["intent"] != "job"


@pytest.mark.parametrize("msg", ["mujhe dealership chahiye", "distributor banna hai", "meri beej bhandar ki dukan hai",
                                 "I want distributorship", "डीलरशिप चाहिए", "thok me chahiye dukan ke liye"])
def test_dealership(msg):
    out = r(msg)
    assert out["intent"] == "dealership" and out["next"] == "trade", msg


@pytest.mark.parametrize("msg", ["beej nahi uga", "germination nahi hua", "nakli beej diya dealer ne",
                                 "4355 bilkul kharab nikla", "बीज अंकुरित नहीं हुआ", "complaint karni hai"])
def test_complaint_goes_to_team_even_with_a_code(msg):
    out = r(msg)
    assert out["intent"] == "complaint" and out["next"] == "care", msg


@pytest.mark.parametrize("msg", ["courier se bhej do", "cash on delivery hai kya", "parcel kab aayega",
                                 "payment kar diya hai", "ghar pe bhej do"])
def test_order_delivery_goes_to_team(msg):
    out = r(msg)
    assert out["intent"] == "order_delivery" and out["next"] == "care", msg


@pytest.mark.parametrize("msg", ["call karo", "baat karni hai", "manager ka number do", "contact number"])
def test_call_request(msg):
    out = r(msg)
    assert out["intent"] == "call_request", msg
    assert "97190 89000" in out["reply_hi"]


# ---------- season and crops ----------
@pytest.mark.parametrize("msg", ["abhi kaun sa beej lagayein", "is time kya boye", "december me kya bijai kare",
                                 "is mausam me kya lagaye"])
def test_season_pitch_lists_this_months_products(msg):
    out = r(msg, month=12)
    assert out["intent"] == "season" and out["next"] == "ask_pincode", msg
    assert "2224" in out["reply_hi"] and "4357" in out["reply_hi"]


@pytest.mark.parametrize("msg,crop,codes", [
    ("gehu", "गेहूं", ["4355", "4357"]), ("gehun", "गेहूं", ["4355", "4357"]), ("genhu", "गेहूं", ["4355", "4357"]),
    ("kanak", "गेहूं", ["4355", "4357"]), ("गेहूं", "गेहूं", ["4355", "4357"]), ("GEHU", "गेहूं", ["4355", "4357"]),
    ("sarso", "सरसों", ["2772", "3232"]), ("dhan", "धान", ["1747", "2424"]), ("bajra", "बाजरा", ["2511", "2571"]),
    ("makka", "मक्का", ["2224", "2222"]), ("चारा", "चारा", ["3808"]),
])
def test_crop_word_lists_neev_varieties(msg, crop, codes):
    out = r(msg)
    assert out["intent"] == "crop" and out["crop"] == crop, msg
    for c in codes:
        assert c in out["reply_hi"], (msg, c)


@pytest.mark.parametrize("msg,code", [("जौ", "2963"), ("barley", "2963"), ("guar", "3322"), ("ग्वार", "3322")])
def test_single_variety_crop_opens_card(msg, code):
    out = r(msg)
    assert out["product_code"] == code and out["next"] == "product_card", msg


@pytest.mark.parametrize("msg", ["germination ki guarantee hai kya", "security guard ki job", "मैं जौनपुर से हूँ",
                                 "Gwarighat jabalpur", "dhaniya ka beej", "makkar sahab"])
def test_crop_traps(msg):
    out = r(msg)
    assert out["product_code"] not in ("3322", "2963"), msg
    assert out["crop"] not in ("ग्वार", "जौ", "धान", "मक्का"), msg


def test_crop_neev_does_not_sell():
    out = r("aloo ka beej")
    assert out["intent"] == "crop_other" and out["next"] == "crop_menu"


# ---------- greetings, ok, names at the pincode step ----------
@pytest.mark.parametrize("msg", ["hi", "Hello", "ram ram", "नमस्ते", "hlo", "jai shree ram", "sat sri akal"])
def test_greeting_welcomes_with_menu(msg):
    out = r(msg)
    assert out["intent"] == "greeting" and out["next"] == "crop_menu", msg


@pytest.mark.parametrize("msg", ["ok", "thanks", "ठीक है", "haan ji", "👍"])
def test_ok_while_pincode_pending_reasks(msg):
    out = r(msg, stage="pincode_pending")
    assert out["next"] == "ask_pincode" and "पिनकोड" in out["reply_hi"], msg


def test_ok_after_dealers_is_a_short_thanks():
    out = r("thanks", stage="details_given")
    assert out["intent"] == "ok" and out["next"] == "none" and out["reply_hi"]


def test_text_at_pincode_step_is_tried_as_a_place():
    out = r("sunil kumar", stage="pincode_pending")
    assert out["next"] == "place_lookup"


def test_price_at_pincode_step_explains_then_reasks():
    out = r("rate kya hai", stage="pincode_pending")
    assert out["intent"] == "price" and out["next"] == "ask_pincode"


# ---------- media ----------
def test_photo_or_video_gets_a_reply():
    out = r("https://botspace-uploads.s3.eu-west-1.amazonaws.com/6319d7a1/x.jpg")
    assert out["intent"] == "media" and out["reply_hi"] and out["next"] in ("ask_pincode", "care")


# ---------- copy rules ----------
def test_all_replies_follow_copy_rules():
    for m in R.SAMPLE_MESSAGES:
        out = r(m)
        t = out["reply_hi"]
        assert "—" not in t and "–" not in t, m
        assert "₹" not in t and "रुपये" not in t, m
        assert len(out["buttons"]) <= 3 and all(len(b) <= 20 for b in out["buttons"]), m


def test_endpoint(client):
    j = client.get("/v2/route", query_string={"m": "gehu"}).get_json()
    assert j["ok"] and j["intent"] == "crop" and j["next"] == "variety_list"
    j = client.get("/v2/route", query_string={"m": "rate kya hai", "stage": "pincode_pending"}).get_json()
    assert j["next"] == "ask_pincode"


# ---------- corpus review fixes (9 Dec) ----------
@pytest.mark.parametrize("msg", ["ਮੈਨੂੰ ਪੰਜਾਬ ਵਿੱਚ ਨੀਵ ਇੰਪਰੂਵਡ ਮੂੰਗੀ ਬੀਜ 1400 ਨਾਲ ਸਬੰਧਤ ਜਾਣਕਾਰੀ ਦਿਓ।",
                                 "मुझे उत्तर प्रदेश में नीव मूंग बीज 1400 के बारे में सारी जानकारी चाहिए।", "1400"])
def test_moong_1400_is_now_its_own_card(msg):
    """User 9 Dec 2026: 1400 is a live bot product (Dec-Mar menu), so its code opens its own card."""
    out = r(msg)
    assert out["product_code"] == "1400" and out["next"] == "product_card", msg


@pytest.mark.parametrize("msg", ["moong", "मूंग का बीज", "मूँग बीज चाहिए"])
def test_moong_word_lists_all_three_moongs(msg):
    out = r(msg)
    assert out["crop"] == "मूंग" and all(c in out["reply_hi"] for c in ("1400", "1401", "1402")), msg


def test_old_moong_1400_price_ad_is_price():
    out = r("ਮੈਨੂੰ ਪੰਜਾਬ ਵਿੱਚ ਨੀਵ ਇੰਪਰੂਵਡ ਮੂੰਗੀ ਬੀਜ 1400 ਦਾ ਇੱਕ ਪੈਕੇਟ ਕਿੰਨੇ ਦਾ ਮਿਲਦਾ ਹੈ?")
    assert out["intent"] == "price" and out["next"] == "ask_pincode"


@pytest.mark.parametrize("msg,intent", [("Template Reply - हां", "ok"), ("Template Reply - नज़दीकी डीलर", "where_to_buy"),
                                        ("List Reply - 4355 गेंहू बीज", "product"), ("Quick Reply - वापस जाएं (Go Back)", "unclear")])
def test_old_button_texts_are_read_without_the_prefix(msg, intent):
    assert r(msg)["intent"] == intent, msg


@pytest.mark.parametrize("msg", ["Bhind Madhya Pradesh", "fatehabad haryana", "sirsa", "हिसार"])
def test_a_place_sent_first_is_looked_up(msg):
    out = r(msg)
    assert out["next"] == "place_lookup" and out["intent"] == "place", msg


def test_common_words_are_not_places():
    for m in ["hi", "gehu", "kuch bhi", "ok ji"]:
        assert r(m)["next"] != "place_lookup", m


def test_no_dejye_is_a_number_request():
    assert r("Zsm sir ka no dejye jo bihar dekh rahe hai")["intent"] == "call_request"


def test_kaam_karne_is_job():
    assert r("Ismein kam karne ke liye ladki ki avashyakta hai kya")["intent"] == "job"


def test_can_i_sow_is_a_question():
    assert r("Samer ke din me laga sakte hai?")["intent"] in ("question", "season")


@pytest.mark.parametrize("msg", ["Holi", "Kya", "Sir", "Matlab", "Chahiy", "Hli", "Prass", "paras", "rate", "gehu ji"])
def test_chat_words_are_not_towns(msg):
    assert r(msg)["intent"] != "place", msg


# ---------- corpus review round 2 ----------
def test_pincode_survives_a_space_split_phone_number():
    out = r("Ramesh Village Bajranggarh District Pratapgarh Rajasthan 312605 9649 265008", stage="pincode_pending")
    assert out["pincode"] == "312605" and out["next"] == "dealers"


def test_ten_digit_phone_next_to_pincode():
    assert r("125001 9876543210")["pincode"] == "125001"


@pytest.mark.parametrize("msg", ["Chhabda Rajasthan main dealership kiske pass hai",
                                 "mujhe 3808 jowar ka बीज चाहिए है नज़दीकी दुकानदार का नंबर दीजिए",
                                 "retailer kahan per hai"])
def test_asking_who_sells_is_where_to_buy_not_trade(msg):
    assert r(msg)["intent"] == "where_to_buy", msg


def test_retailer_with_pincode_gets_dealers():
    out = r("Bhopal 462038 4355 variety ka rate kya hai aur retailer kahan per hai")
    assert out["next"] == "dealers" and out["pincode"] == "462038"


def test_other_bot_sorry_message_gets_no_reply():
    assert r("I'm sorry, I didn't understand that !")["next"] == "none"


@pytest.mark.parametrize("msg", ["1kg chahiye", "2 packet chahiye", "5 किलो चाहिए", "10 bag"])
def test_quantity_at_pincode_step_reasks_pincode(msg):
    out = r(msg, stage="pincode_pending")
    assert out["next"] == "ask_pincode" and out["intent"] == "quantity", msg


# ---------- selling line per seed (9 Dec: user found 3232/2772 lines weak) ----------
@pytest.mark.parametrize("msg,line", [
    ("sarso", "2772 सरसों: दाने झड़ने के प्रति सहनशील"),
    ("sarso", "3232 पीली सरसों: तेल की मात्रा 41 से 42%"),
    ("chara", "3808 चारा ज्वार: स्वादिष्ट और रसीला, हरी और साफ़ रहने वाली पत्तियाँ"),
    ("barseem", "4547 बरसीम: 22% से ज़्यादा प्रोटीन व पचने में आसान"),
])
def test_variety_list_uses_selling_line(msg, line):
    assert line in r(msg)["reply_hi"], (msg, line)


def test_no_list_line_is_just_seed_rate():
    for m in ["sarso", "chara", "jowar", "barseem", "bajra", "makka", "gehu", "dhan", "moong"]:
        assert "बीज दर" not in r(m)["reply_hi"], m


def test_whatsapp_formatting_house_style():
    """9 Dec 2026 formatting pass: at most one *bold* per reply, phone and links on their own 📞/🌐 line, no em dash."""
    import re
    import neev_router as r
    texts = [r.WELCOME, r.PIN_WHY + "\n" + r.PIN_LINE, r.PRICE + "\n" + r.PIN_LINE, r.QUALITY + "\n" + r.PIN_SHORT,
             r.CAREERS, r.TRADE, r.PIN_REMIND, r.PRICE_AT_PIN, r.OK_AT_PIN, r.PIN_WRONG, r.COMPLAINT, r.ORDER,
             r.CALL, r.MEDIA, r.QUESTION, r.CROP_OTHER, r.THANKS, r.CROP_ASK,
             r.variety_reply("मूंग", ["1400", "1401", "1402"]), r.season_reply(12)]
    for t in texts:
        assert t.count("*") <= 2 and t.count("*") % 2 == 0, t
        assert "—" not in t
        for line in t.splitlines():
            if "97190 89000" in line or "https://" in line:
                assert line.startswith(("📞 ", "🌐 ")), line
    assert "👉 अपना *पिनकोड या कस्बे का नाम*" in r.PIN_WHY + "\n" + r.PIN_LINE


# ---------- 10 Dec 2026: farmers ask by crop and need, not by code ----------
@pytest.mark.parametrize("msg,code", [("3808 seeds", "3808"), ("4355 seed", "4355"), ("2224 seeds chahiye", "2224")])
def test_code_followed_by_seeds_is_a_code(msg, code):
    out = r(msg)
    assert out["product_code"] == code and out["next"] == "product_card", msg


@pytest.mark.parametrize("msg,sku", [
    ("1509", "PB-1509"), ("1718 daan", "PB-1718"), ("pusa 1121", "PB-1121"), ("1692", "PB-1692"),
    ("मुझे नीव सीड्स पूसा 1718 का डिजिटल ब्रोशर भेजें।", "PB-1718"), ("pr 126", "PR-126"),
    ("एक एकड़ में कितना 4220 बीज लगेगा?", "4220"), ("नीव 7200 गाजर बीज दूसरों से बेहतर क्यों है?", "7200"),
    ("2551", "2551"), ("pusa 1401 dhan", "PB-1401"), ("kent jai", "KENT"), ("PB-1509", "PB-1509"),
])
def test_every_catalogue_code_gets_its_details(msg, sku):
    out = r(msg)
    assert out["intent"] == "product_info" and out["info_code"] == sku, (msg, out["intent"])
    assert out["next"] == "ask_pincode"
    reply = out["reply_hi"]
    assert reply.count("*") == 2 and "पिनकोड" in reply and "₹" not in reply
    assert "✅" in reply


def test_bare_1401_is_still_moong():
    assert r("1401")["product_code"] == "1401"


@pytest.mark.parametrize("msg,codes", [("bhindi ka beej", ["6500", "6505"]), ("mooli", ["4220", "4240"]),
                                       ("lauki ka beej", ["6111"]), ("matar beej", ["8501"])])
def test_neev_vegetables_are_not_told_no_seed(msg, codes):
    out = r(msg)
    assert out["intent"] in ("crop", "product_info"), msg
    for c in codes:
        assert c in out["reply_hi"] or out.get("info_code") == c


def test_sabji_lists_neev_vegetable_seeds():
    out = r("सब्जी के बीज")
    assert out["next"] == "variety_list" and "6500" in out["reply_hi"] and "8448" in out["reply_hi"]


def test_paddy_list_names_the_pusa_varieties_too():
    reply = r("paddy ka seed konsa hai")["reply_hi"]
    for c in ("1747", "2424", "1121", "1509", "1718"):
        assert c in reply


@pytest.mark.parametrize("msg", ["kitna dale", "ek acre me kitna beej dale", "beej dar kya hai", "kitne kilo ekad bona hai",
                                 "kab boye", "sowing time"])
def test_seed_rate_without_crop_asks_for_the_crop(msg):
    out = r(msg)
    assert out["intent"] == "farm_question" and out["next"] == "crop_menu", (msg, out["intent"])
    assert "फ़सल" in out["reply_hi"]


@pytest.mark.parametrize("msg", ["sabse achhi variety konsi hai", "konsi variety acchi hai", "konsa beej lagaye"])
def test_which_seed_without_crop_gets_months_list_or_crop_menu(msg):
    out = r(msg)
    assert out["intent"] in ("season", "question") and "👉" in out["reply_hi"], msg


def test_seed_rate_with_crop_lists_that_crops_seeds():
    out = r("gehu ka kitna beej dalna hai")
    assert out["next"] == "variety_list" and "4355" in out["reply_hi"]


# ---------- review of 2a6a77c: each case a farmer would hit ----------
@pytest.mark.parametrize("msg,sku", [("1509 में कितना बीज डालें", "PB-1509"), ("1509 me kitna beej dale", "PB-1509"),
                                     ("1121 me kya khasiyat hai", "PB-1121"), ("1692 me", "PB-1692"),
                                     ("p r 126 दो नंबर पानी में होता है क्या", "PR-126"), ("पी आर 126", "PR-126"),
                                     ("p.r.126", "PR-126"), ("pusa-1509", "PB-1509"), ("pusa no. 1509", "PB-1509"),
                                     ("basmati-1121", "PB-1121")])
def test_variety_survives_postpositions_and_spacing(msg, sku):
    out = r(msg)
    assert out.get("info_code") == sku, (msg, out["intent"])


def test_main_code_with_postposition_is_still_a_code():
    assert r("4355 me kya khasiyat hai sir")["product_code"] == "4355"


@pytest.mark.parametrize("msg", ["2024 me gehu boya tha", "2021 se kheti kar raha hu"])
def test_years_with_postposition_are_not_codes(msg):
    out = r(msg)
    assert out["product_code"] in ("", None) and not out.get("info_code"), msg


@pytest.mark.parametrize("msg", ["ਝੋਨਾ 1401", "1401 muchal", "dan 1401", "1718 1121 1692 1401 ye verity chaiye h ji",
                                 "ਪੂਸਾ ਬਾਸਮਤੀ 1401 ਦੀ ਕੀਮਤ ਕੀ ਹੈ?"])
def test_1401_in_paddy_context_is_never_moong(msg):
    assert r(msg)["product_code"] != "1401", msg


@pytest.mark.parametrize("msg", ["मैं अंबाला कैंट से हूँ गेहूं का बीज चाहिए", "अंबाला कैंट"])
def test_cantt_place_name_is_not_kent_oats(msg):
    assert r(msg).get("info_code") != "KENT", msg


def test_kent_oats_still_found():
    assert r("केंट ओट").get("info_code") == "KENT" and r("kent").get("info_code") == "KENT"


@pytest.mark.parametrize("msg", ["mujhe 6500 rupees ka nuksan hua", "maine 7700 rupiye diye", "4220 rupee",
                                 "6500 ka nuksan ho gaya", "7200 ka bill"])
def test_money_numbers_are_not_seed_cards(msg):
    assert r(msg).get("info_code") is None, msg


def test_call_and_quality_about_catalogue_seed_keep_their_answers():
    assert r("1121 call karo")["intent"] == "call_request"
    assert r("1121 asli hai kya")["intent"] == "seed_quality"


@pytest.mark.parametrize("msg,crop", [("abhi matar boya he ab ospe gehu lagy ge 25 nambar tk", "गेहूं"),
                                      ("गेहूं सरसों मटर", "गेहूं"), ("बाजरा, प्याज़", "बाजरा")])
def test_field_crop_beats_vegetable_word(msg, crop):
    assert r(msg)["crop"] == crop, msg


@pytest.mark.parametrize("msg", ["koi matter nahi", "kya matter hai sir", "mera naam palak hai", "palak sharma"])
def test_names_and_english_words_are_not_vegetables(msg):
    out = r(msg)
    assert out.get("info_code") is None and out["crop"] == "", msg


def test_palak_seed_still_found():
    assert r("palak ka beej").get("info_code") == "7700" and r("पालक").get("info_code") == "7700"


@pytest.mark.parametrize("msg", ["kitne kg ki packing he", "इसकी पैकिंग कितने किलो की है",
                                 "1 एकड़ में कितना क्विंटल निकलता है", "प्रति एकड़ उत्पादन कितना है"])
def test_yield_and_packing_are_not_seed_rate(msg):
    assert r(msg)["intent"] != "farm_question", msg


@pytest.mark.parametrize("msg", ["aloo kab boye", "chana kitna beej dale", "tamatar ka kaunsa beej",
                                 "सोयाबीन का अच्छा बीज कौनसा है"])
def test_crop_neev_does_not_sell_gets_honest_answer(msg):
    assert r(msg)["intent"] == "crop_other", msg


def test_which_seed_with_misspelt_crop_keeps_crop_menu():
    out = r("बाजार का बीज कौन सा है")
    assert out["next"] == "crop_menu"
    assert r("बाजरी का बीज कौन सा अच्छा है")["crop"] == "बाजरा"


def test_catalogue_text_is_clean_hindi():
    import re as _re
    for k, p in R.EXTRA.items():
        text = R.extra_reply(k)
        assert not _re.search(r"[A-Za-z]", text.replace(p.get("link", ""), "").replace(k, "")), k
        for bad in ("रहित", "हर क्षेत्र", "सबसे", "बारा", "अवधी", "शिराय", "छलली", "प्रस्तावित"):
            assert bad not in text, (k, bad)
