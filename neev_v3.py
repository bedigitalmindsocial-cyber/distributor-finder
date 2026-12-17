"""Botspace-facing endpoints for the sheet-driven bot (17 Dec 2026).

Every endpoint answers 200 with ok:true even when content is missing, so a
Botspace flow always has something to send. Text falls back pa/en -> hi ->
bundled Hindi defaults (data/*_hi_default.json, today's live copy).
Media goes out through the Botspace public API only when CONTENT_MODE lets
this phone through (off / test allow-list / live).
"""
import datetime
import json
import os
import re

from flask import Blueprint, jsonify, request

import neev_content
from neev_weblead import CHANNEL_ID, _post as _weblead_post

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MSG = json.load(open(os.path.join(_HERE, "data", "messages_hi_default.json"), encoding="utf-8"))
DEFAULT_BTN = json.load(open(os.path.join(_HERE, "data", "buttons_hi_default.json"), encoding="utf-8"))
GURMUKHI = re.compile(r"[਀-੿]")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
EN_WORDS = {"the", "is", "are", "where", "what", "how", "can", "i", "you", "buy", "want", "need", "please",
            "seed", "seeds", "price", "dealer", "near", "my", "do", "does", "which", "when", "of", "for", "and"}
HINGLISH = {"ka", "ki", "ke", "kaha", "kahan", "hai", "kya", "mujhe", "chahiye", "beej", "bij", "milega", "bhai",
            "ji", "kitne", "kaise", "wala", "nahi", "haan", "gehu", "dhan", "sarso", "batao", "bataye"}
MEDIA_ORDER = (("voice", "audio"), ("poster", "image"), ("video", "video"))


def _post(path, body, timeout=5):
    return _weblead_post(path, body, timeout=timeout)


def detect_lang(text):
    t = text or ""
    if GURMUKHI.search(t):
        return "pa"
    if DEVANAGARI.search(t):
        return "hi"
    words = re.findall(r"[a-z]+", t.lower())
    if sum(w in EN_WORDS for w in words) >= 3 and not any(w in HINGLISH for w in words):
        return "en"
    return "hi"


def msg(key, lang):
    return neev_content.STORE.text(key, lang) or DEFAULT_MSG.get(key, "")


def _lang(v):
    return v if v in neev_content.LANGS else "hi"


def _month():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)).month


def _phone(p):
    d = re.sub(r"\D", "", p or "")[-10:]
    return "+91" + d if len(d) == 10 else ""


def make_blueprint(qry_fn):
    bp = Blueprint("neev_v3", __name__)

    @bp.before_request
    def _load():
        neev_content.ensure_loaded(qry_fn)

    @bp.get("/v3/lang")
    def lang():
        given = request.args.get("lang", "").strip()
        if given in neev_content.LANGS:
            return jsonify({"ok": True, "lang": given, "confirm": False})
        found = detect_lang(request.args.get("m", ""))
        return jsonify({"ok": True, "lang": found, "confirm": found != "hi"})

    @bp.get("/v3/card")
    def card():
        lang, code = _lang(request.args.get("lang")), request.args.get("code", "").strip()
        c = neev_content.STORE.card(code, lang)
        if not c:
            return jsonify({"ok": True, "text": msg("CARD_FALLBACK", lang), "name": code, "sent": []})
        sent, phone = [], _phone(request.args.get("phone"))
        if phone and neev_content.STORE.allowed(phone):
            for field, kind in MEDIA_ORDER:
                if c.get(field):
                    status, _ = _post("/v1/" + CHANNEL_ID + "/message/send-session-media-message",
                                      {"phone": phone, "mediaUrl": c[field], "mediaType": kind,
                                       "label": c["name"] if kind != "audio" else ""})
                    if 200 <= status < 300:
                        sent.append(field)
        return jsonify({"ok": True, "text": c["text"], "name": c["name"], "sent": sent})

    @bp.get("/v3/menu")
    def menu():
        lang = _lang(request.args.get("lang"))
        month = request.args.get("month", type=int) or _month()
        rows = neev_content.STORE.menu(month, lang)
        out = {"ok": True, "body": msg("CROP_MENU", lang), "count": len(rows), "menu_id": "S%d" % len(rows)}
        for i in range(neev_content.MAX_SLOTS):
            out["row%d" % (i + 1)] = rows[i]["name"] if i < len(rows) else ""
            out["code%d" % (i + 1)] = rows[i]["code"] if i < len(rows) else ""
        return jsonify(out)

    @bp.get("/v3/msgs")
    def msgs():
        lang = _lang(request.args.get("lang"))
        keys = [k.strip() for k in request.args.get("keys", "").split(",") if k.strip()]
        return jsonify(dict({k: msg(k, lang) for k in keys}, ok=True))

    @bp.get("/v3/btn")
    def btn():
        lang = _lang(request.args.get("lang"))
        out = {k.replace(".", "_"): neev_content.STORE.button(k, lang) or v for k, v in DEFAULT_BTN.items()}
        return jsonify(dict(out, ok=True))

    return bp
