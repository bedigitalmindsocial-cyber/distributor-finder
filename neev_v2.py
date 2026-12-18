"""JSON endpoints for the Botspace WhatsApp funnel (Phase 1).

/v2/dealers returns the 5 nearest distributors plus a ready-to-send Hindi
message for the farmer. The Sales Officer block is a fallback to Neev's main
number until the SO sheet is filled (Phase 2).
"""
import datetime
import re

from flask import Blueprint, jsonify, request

NEEV_MAIN_MOBILE = "9719089000"
FALLBACK_SO = {"name_hi": "नीव सीड्स", "mobile": NEEV_MAIN_MOBILE, "source": "fallback"}
RATE_LINE = "रेट और स्टॉक के लिए डीलर से सीधे बात करें।"
OUT_OF_AREA_MSG = ("आपके इलाके में अभी नीव सीड्स का डीलर नहीं है।\n"
                   "हमारी टीम जल्द आपसे बात करेगी।\n\nनीव सीड्स:\n📞 97190 89000")

_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _today_ist():
    return datetime.datetime.now(_IST).date()


_DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")


def normalise_pincode(raw):
    """Devanagari digits to ASCII, drop spaces/dashes; 6 digits or None.
    Also takes the one 6-digit number inside a sentence ("पिनकोड 125001")."""
    t = str(raw or "").translate(_DEVANAGARI)
    s = re.sub(r"[\s\-.,]", "", t)
    if re.fullmatch(r"\d{6}", s):
        return s
    runs = re.findall(r"(?<!\d)\d{6}(?!\d)", t)  # a pincode inside a sentence: exactly one 6-digit run
    return runs[0] if len(runs) == 1 else None


def pretty_mobile(m):
    """9306401471 -> '93064 01471' (first number only)."""
    m = (m or "").split(",")[0].strip()
    return m[:5] + " " + m[5:] if len(m) == 10 else m


def pretty_mobiles(ms):
    """'7505821866, 9897361858' -> '75058 21866, 98973 61858' (every number)."""
    return ", ".join(pretty_mobile(m) for m in (ms or "").split(",") if m.strip())


_MOBILE_PART = re.compile(r"[,\s]*(मोबाइल|मो\.?\s*[:-]|एम\s*[:.-]\s*(?=\d)|फ़ोन\s*[:-]|फोन\s*[:-]|mobile).*$", re.S | re.I)


def hindi_address(details_hi):
    """Hindi address from the sheet's details text: lines after the name, 'पता:' dropped, phone part cut off."""
    lines = [l.strip() for l in (details_hi or "").split("\n")[1:] if l.strip()]
    text = " ".join(lines)
    text = re.sub(r"^पता\s*[:：-]\s*", "", text)
    return _MOBILE_PART.sub("", text).strip(" ,.-")


def bold_name(name):
    """'एस.पी. सिंह एग्रो ट्रेडर्स (जटऊ)' -> '*एस.पी. सिंह एग्रो ट्रेडर्स* (जटऊ)': WhatsApp bold, town kept outside."""
    m = re.fullmatch(r"(.+?)\s+(\([^()]*\))", (name or "").strip())
    core, town = (m.group(1), " " + m.group(2)) if m else ((name or "").strip(), "")
    return ("*" + core + "*" if core else "") + town


def farmer_message(pin, dealers, so, place="", town=""):
    if not dealers:
        return OUT_OF_AREA_MSG
    where = pin + (" (" + place + ")" if place else "")
    head = (town + " के पास नीव सीड्स के डीलर:") if town else ("आपके पिनकोड " + where + " के पास नीव सीड्स के डीलर:")
    lines = [head, ""]
    for i, d in enumerate(dealers, 1):
        if i > 1:
            lines.append("")
        lines.append(str(i) + ". " + bold_name(d["name"]))
        if d.get("address_hi"):
            lines.append("   📍 " + d["address_hi"])
        if d.get("mobiles") or d.get("mobile"):
            lines.append("   📞 " + pretty_mobiles(d.get("mobiles") or d["mobile"]))
    if so.get("source") == "fallback":
        lines += ["", "और मदद के लिए नीव सीड्स:", "📞 " + pretty_mobile(so["mobile"])]
    else:
        lines += ["", "आपके इलाके के नीव सीड्स अफ़सर:",
                  "👤 " + so["name_hi"] + "  📞 " + pretty_mobile(so["mobile"])]
    lines += ["", RATE_LINE]
    return "\n".join(lines)


def farmer_message_lang(message_hi, pin, has_dealers, lang, town=""):
    """Swap the Hindi head/foot/no-dealer lines for the Sheet's D_* texts in the farmer's language."""
    import neev_content
    if lang not in neev_content.LANGS:
        return message_hi
    t = lambda k: (neev_content.STORE.text(k, lang) or "").replace("{pin}", pin)
    if not has_dealers:
        return t("D_NONE") or message_hi
    lines = message_hi.split("\n")
    head, foot = (t("D_HEAD_TOWN").replace("{place}", town) if town else t("D_HEAD")), t("D_FOOT")
    if head:
        lines[0] = head
    if foot and lines and lines[-1] == RATE_LINE:
        lines[-1] = foot
    return "\n".join(lines)


def make_blueprint(nearest_fn, mobile_fn, place_fn=None, resolve_fn=None):
    """nearest_fn(pin) -> (rows, level); mobile_fn(details_hi) -> 'm1, m2';
    place_fn(pin) -> {'district','state','district_hi'} | None;
    resolve_fn(text) -> [{'label_hi','pincode','district','state'}] (Task 3)."""
    bp = Blueprint("neev_v2", __name__)

    @bp.route("/v2/resolve", methods=["GET"])
    def resolve():
        q = (request.args.get("q") or "").strip()
        return jsonify({"ok": True, "candidates": resolve_fn(q) if (resolve_fn and q) else []})

    @bp.route("/v2/dealers", methods=["GET"])
    def dealers():
        raw = request.args.get("pincode", "")
        pin = normalise_pincode(raw)
        town = ""
        place = (request.args.get("place") or "").strip()
        if not pin and not place and resolve_fn and re.search(r"[^\W\d_]", raw or ""):
            # The bot sends whatever the farmer typed as ?pincode=; a town name is resolved here.
            # The bot cannot show choices yet, so several places is a 400 and the bot asks again.
            cands = resolve_fn(raw.strip())
            if len(cands) > 1:
                return jsonify({"ok": False, "error": "need_choice", "candidates": cands}), 400
            if cands:
                pin = cands[0]["pincode"]
                town = cands[0].get("label_hi") or raw.strip()
        if not pin and place and resolve_fn:
            cands = resolve_fn(place)
            if len(cands) > 1:
                return jsonify({"ok": True, "need_choice": True, "candidates": cands})
            if not cands:
                return jsonify({"ok": False, "error": "place_not_found"}), 400
            pin = cands[0]["pincode"]
        if not pin:
            return jsonify({"ok": False, "error": "bad_pincode"}), 400
        rows, level = nearest_fn(pin)
        out = [{
            "name": (r.get("name") or (r.get("details_hi") or "").split("\n")[0][:80]).strip(),
            "address": (r.get("address") or "").strip(),
            "address_hi": hindi_address(r.get("details_hi")),
            "mobile": mobile_fn(r.get("details_hi")).split(",")[0].strip(),
            "mobiles": mobile_fn(r.get("details_hi")),
            "pincode": r.get("pincode", ""),
        } for r in rows]
        info = (place_fn(pin) if place_fn else None) or {}
        so = dict(FALLBACK_SO)
        message_hi = farmer_message(pin, out, so, town=town)
        return jsonify({
            "ok": True, "pincode": pin, "match_level": level,
            "district": info.get("district", ""), "state": info.get("state", ""),
            "dealers": out, "so": so,
            "dealers_shown": ", ".join(d["name"] for d in out),  # flat fields: Botspace reads {var.field}
            "dealers_count": len(out),
            "date": _today_ist().isoformat(),
            "message_hi": message_hi,  # no place name: 2019 data predates district splits
            "message": farmer_message_lang(message_hi, pin, bool(out), request.args.get("lang", "hi"), town=town),
        })

    return bp
