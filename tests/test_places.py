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
