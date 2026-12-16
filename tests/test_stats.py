import neev_stats as ns


def rows(n, pin):
    return [{"pincode": pin, "details_hi": f"dealer {pin} {i}"} for i in range(n)]


def test_rounds_down_to_50_and_dedupes():
    r = rows(620, "152116") + rows(3, "152116")[:3]  # 3 duplicates of existing dealers
    d = ns.compute(r)
    assert d["distributors"] == 600 and d["distributors_label"] == "600+"


def test_state_needs_min_dealers():
    r = rows(10, "152116") + rows(5, "125001") + rows(4, "302001") + rows(3, "462001") + rows(1, "110001")
    d = ns.compute(r)
    assert d["states"] == 4  # Punjab, Haryana, Rajasthan, MP; Delhi has 1 only
    assert "MP" in d["state_names"] and "Delhi" not in d["state_names"]


def test_small_count_not_rounded():
    assert ns.compute(rows(30, "152116"))["distributors_label"] == "30"
