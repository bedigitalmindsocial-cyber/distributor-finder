"""Pincode -> district/state and place-name -> pincode, from the India Post directory.

Data: data/india_post_pincodes.csv.gz (India Post 2019, see data/SOURCE.md) and
data/district_names.csv (2019 district spellings -> current English + Hindi name,
with a flag for rows the post office file puts in the wrong state).
Loaded once, on first use, so app start-up stays fast.
"""
import collections
import csv
import difflib
import gzip
import os
import re
import unicodedata
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_FILE = os.path.join(HERE, "data", "india_post_pincodes.csv.gz")
NAMES_FILE = os.path.join(HERE, "data", "district_names.csv")
FOOTPRINT = ("Haryana", "Punjab", "Rajasthan", "Uttar Pradesh", "Madhya Pradesh", "Uttarakhand")
FUZZY = 0.85

_lock = threading.Lock()
_data = None
# "Hansi B.O", "Barwala S.O (Panchkula)", "Barwala SO Hisar" -> the town name only
_OFFICE_SUFFIX = re.compile(r"\s+(?:B\.?\s?O|S\.?\s?O|H\.?\s?O|G\.?\s?P\.?\s?O)\.?(?:[\s(].*)?$", re.I)
_RANK = {"HO": 0, "SO": 1, "BO": 2}


def _key(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _load():
    global _data
    with _lock:
        if _data is not None:
            return _data
        names = {}  # (state, raw district) -> (canonical_en, hindi, valid)
        with open(NAMES_FILE, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                names[(r["state"], r["raw"])] = (r["canonical_en"], r["hindi"], r["valid_for_state"] == "true")
        votes = collections.defaultdict(collections.Counter)  # pin -> Counter((district, state))
        offices = collections.defaultdict(set)  # office key -> {pin}
        district_pins = collections.defaultdict(list)  # (district, state) -> [(rank, pin)]
        with gzip.open(PIN_FILE, "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                state, raw = r["state"], r["district"]
                canon, hindi, valid = names.get((state, raw), (raw.title(), "", True))
                if not valid:
                    continue  # post office file puts this district in the wrong state
                pin = r["pincode"]
                votes[pin][(canon, state)] += 1
                if state not in FOOTPRINT:
                    continue  # name search covers the six footprint states only (keeps memory low)
                offices[_key(_OFFICE_SUFFIX.sub("", r["office"]))].add(pin)
                district_pins[(canon, state)].append((_RANK.get(r["office_type"], 3), pin))
        pin_info = {}
        for pin, c in votes.items():
            (canon, state), _ = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            pin_info[pin] = (canon, state)
        hindi_of = {}
        for (state, _raw), (canon, hindi, valid) in names.items():
            if valid and hindi:
                hindi_of.setdefault((canon, state), hindi)
        district_keys = {}  # lookup key -> (canon, state)
        for (canon, state) in district_pins:
            district_keys.setdefault(_key(canon), set()).add((canon, state))
            if (canon, state) in hindi_of:
                district_keys.setdefault(_key(hindi_of[(canon, state)]), set()).add((canon, state))
        for (state, raw), (canon, _h, valid) in names.items():
            if valid:
                district_keys.setdefault(_key(raw), set()).add((canon, state))
        # a district's own pincode: head office first, then sub office, and only a pin
        # that itself resolves to that district (the file has stray rows on other pins)
        hq_pin = {}
        for k, v in district_pins.items():
            own = sorted(rp for rp in v if pin_info.get(rp[1]) == k)
            if own:
                hq_pin[k] = own[0][1]
        _data = {"pin": pin_info, "hindi": hindi_of, "offices": offices,
                 "districts": district_keys, "hq": hq_pin}
        return _data


def pincode_info(pin):
    """'125001' -> {'district': 'Hisar', 'state': 'Haryana', 'district_hi': 'हिसार'} or None.
    When a pincode spans districts, the district with most post offices wins."""
    pin = str(pin or "").strip()
    if not re.fullmatch(r"\d{6}", pin):
        return None
    d = _load()
    hit = d["pin"].get(pin)
    if not hit:
        return None
    canon, state = hit
    return {"district": canon, "state": state, "district_hi": d["hindi"].get((canon, state), "")}


def _candidate(d, pin, canon, state):
    hindi = d["hindi"].get((canon, state), "")
    return {"label_hi": hindi or canon, "pincode": pin, "district": canon, "state": state}


def _best(keys, q):
    """Exact key first, else keys whose similarity is >= FUZZY, best first."""
    if q in keys:
        return [q]
    m = difflib.SequenceMatcher(None, q, "")
    scored = []
    for k in keys:
        if abs(len(k) - len(q)) > 3:
            continue
        m.set_seq2(k)
        if m.real_quick_ratio() >= FUZZY and m.quick_ratio() >= FUZZY:
            r = m.ratio()
            if r >= FUZZY:
                scored.append((r, k))
    return [k for _r, k in sorted(scored, key=lambda x: (-x[0], x[1]))]


# Words farmers add around a town name ("jila hathras", "chhatarpur mp") or send instead of one ("punjab").
QUALIFIERS = {"up", "mp", "hp", "uttar", "pradesh", "madhya", "punjab", "haryana", "rajasthan", "gujarat", "bihar",
              "jila", "zila", "jilla", "zilla", "district", "dist", "distt", "tehsil", "teh", "thana", "gaon", "gram",
              "village", "vill", "vpo", "pind", "me", "mein", "m", "se", "ka", "ki", "ke", "hai", "ji", "mera",
              "hamara", "pin", "code", "pincode"}
# Near-spelling matches only for words this long: on 9 Dec "hello" matched the village "hellor" and a farmer
# who said Hello got a Jalandhar dealer list ("rate", "haan", "kya", "bhai", "sahi" matched towns the same way).
FUZZY_MIN_LEN = 6


def _query_key(text):
    """The farmer's text as a lookup key: no punctuation or emoji, no qualifier words."""
    s = "".join(ch if unicodedata.category(ch)[0] not in "PS" else " " for ch in (text or ""))
    words = [w for w in _key(s).split(" ") if w and w not in QUALIFIERS]
    return " ".join(words)


def resolve_place(text, limit=3):
    """Town, village (post office) or district name, English or Hindi -> up to `limit`
    candidates {label_hi, pincode, district, state}. Footprint states first; town and
    village names are searched in the six footprint states only."""
    q = _query_key(text)
    if len(q) < 3:
        return []
    fuzzy = len(q) >= FUZZY_MIN_LEN
    d = _load()
    def from_district(k):
        return [_candidate(d, d["hq"][cs], *cs) for cs in sorted(d["districts"][k]) if cs in d["hq"]]

    def from_office(k):
        return [_candidate(d, pin, *d["pin"][pin]) for pin in sorted(d["offices"][k]) if pin in d["pin"]]

    # exact district, exact town/village, then near spellings (so "hansi" is Hansi, not Jhansi)
    out = []
    if q in d["districts"]:
        out = from_district(q)
    if not out and q in d["offices"]:
        out = from_office(q)
    if not out and fuzzy:
        for k in _best(d["districts"], q)[:1]:
            out = from_district(k)
    if not out and fuzzy:
        for k in _best(d["offices"], q)[:1]:
            out = from_office(k)
    out.sort(key=lambda c: c["state"] not in FOOTPRINT)
    seen, uniq = set(), []
    for c in out:
        if c["pincode"] not in seen:
            seen.add(c["pincode"])
            uniq.append(c)
    foot = [c for c in uniq if c["state"] in FOOTPRINT]
    return (foot or uniq)[:limit]
