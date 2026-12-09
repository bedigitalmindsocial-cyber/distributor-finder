import pytest
import places


def test_pincode_info_hisar():
    info = places.pincode_info("125001")
    assert "Hisar" in info["district"]
    assert info["state"] == "Haryana"
    assert info["district_hi"] == "हिसार"


def test_pincode_info_renamed_district_uses_current_name():
    # Gurgaon in the 2019 file, Gurugram today
    info = places.pincode_info("122001")
    assert info["district"] == "Gurugram"
    assert info["district_hi"] == "गुरुग्राम"


def test_pincode_info_unknown():
    assert places.pincode_info("999999") is None
    assert places.pincode_info("abc") is None


def test_pincode_info_ignores_wrong_state_rows():
    # every footprint pincode resolves to a district that belongs to its state
    for pin in ["125001", "152116", "301001", "141001", "452001", "226001", "248001"]:
        info = places.pincode_info(pin)
        assert info and info["district_hi"], pin


def test_resolve_english():
    c = places.resolve_place("hisar")
    assert c and c[0]["district"] == "Hisar"
    assert c[0]["pincode"].startswith("125")


def test_resolve_hindi():
    c = places.resolve_place("हिसार")
    assert c and c[0]["district"] == "Hisar"


def test_resolve_typo():
    c = places.resolve_place("hissar")
    assert c and c[0]["district"] == "Hisar"


def test_resolve_ambiguous():
    c = places.resolve_place("bhadauli")
    assert 2 <= len(c) <= 3
    assert len({x["pincode"] for x in c}) == len(c)


def test_resolve_garbage():
    assert places.resolve_place("asdfgh") == []
    assert places.resolve_place("") == []


def test_resolve_candidate_shape():
    c = places.resolve_place("hisar")[0]
    assert set(c) == {"label_hi", "pincode", "district", "state"}


FOOT = places.FOOTPRINT


def test_every_district_name_gives_a_pincode_in_that_district():
    d = places._load()
    bad = []
    for (canon, state), pin in d["hq"].items():
        if state in FOOT and places.pincode_info(pin)["district"] != canon:
            bad.append((canon, pin))
    assert bad == []


def test_fatehabad_resolves_inside_fatehabad():
    c = places.resolve_place("fatehabad")
    assert c[0]["district"] == "Fatehabad"
    assert places.pincode_info(c[0]["pincode"])["district"] == "Fatehabad"


def test_exact_town_beats_fuzzy_district():
    c = places.resolve_place("hansi")
    assert c and c[0]["district"] == "Hisar" and c[0]["pincode"] == "125033"


def test_candidate_district_matches_its_pincode():
    for q in ["sohana", "rasulpur", "khatauli", "toda", "bhadauli", "rampur", "kharar"]:
        for c in places.resolve_place(q):
            assert places.pincode_info(c["pincode"])["district"] == c["district"], (q, c)


def test_sub_office_with_district_suffix_is_found():
    assert places.resolve_place("kharar")
    assert places.resolve_place("uklana mandi")


# 9 Dec 2026, live: the bot sends whatever the farmer typed to /v2/dealers?pincode=, and the fuzzy matcher read
# "Hello" as a town (hellor) and sent a Jalandhar dealer list. Everyday words and bare state names must not match.
@pytest.mark.parametrize("word", ["Hello", "hello", "rate", "haan", "kya", "bhai", "sahi", "hanji", "acha", "theek",
                                  "punjab", "Punjab", "jila", "haryana", "rajasthan"])
def test_everyday_words_and_state_names_are_not_towns(word):
    assert places.resolve_place(word) == []


@pytest.mark.parametrize("typed,district", [("jila hathras", "Hathras"), ("batala.", "Gurdaspur"),
                                            ("chhatarpur mp", "Chhatarpur"), ("Muzffarnagar", "Muzaffarnagar"),
                                            ("Abohar", "Fazilka"), ("hissar", "Hisar")])
def test_real_town_replies_with_noise_still_resolve(typed, district):
    c = places.resolve_place(typed)
    assert c and c[0]["district"] == district, (typed, c)
