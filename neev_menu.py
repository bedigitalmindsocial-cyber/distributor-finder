"""GET /v2/menu: this month's crop menu for the WhatsApp bot.

Data: data/menu_by_month.json, built by neev-botspace/kb/build_menu.py
(field crops first, then forage, ordered by sowing time). Month defaults
to the current month in India time.
"""
import datetime
import json
import os

from flask import Blueprint, jsonify, request

MAX_ROWS = 8
_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "menu_by_month.json")
with open(_PATH, encoding="utf-8") as f:
    MENUS = {int(k): v[:MAX_ROWS] for k, v in json.load(f).items()}


def ist(dt):
    return dt.astimezone(_IST)


def _now_ist():
    return ist(datetime.datetime.now(datetime.timezone.utc))


def menu_id(month):
    """Months with the same rows share an id (the first such month), so a flow needs one list per id."""
    rows = MENUS[month]
    return "m%d" % min(m for m, r in MENUS.items() if r == rows)


def payload(month):
    rows = [{"code": r["code"], "title": r["title"]} for r in MENUS[month]]
    out = {"ok": True, "month": month, "menu_id": menu_id(month), "count": len(rows), "rows": rows,
           "text_hi": "किस फ़सल का बीज देख रहे हैं जी? नंबर या कोड लिखें:\n"
                      + "\n".join("%d. %s" % (i + 1, r["title"]) for i, r in enumerate(rows))}
    for i in range(MAX_ROWS):
        out["row_%d" % (i + 1)] = rows[i]["title"] if i < len(rows) else ""
    return out


def make_blueprint():
    bp = Blueprint("neev_menu", __name__)

    @bp.get("/v2/menu")
    def v2_menu():
        raw = request.args.get("month")
        if raw is None:
            month = _now_ist().month
        else:
            try:
                month = int(raw)
            except ValueError:
                month = 0
        if month not in MENUS:
            return jsonify({"ok": False, "error": "bad_month"}), 400
        return jsonify(payload(month))

    return bp
