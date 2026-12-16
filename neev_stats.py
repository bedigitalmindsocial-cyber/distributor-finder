"""Public finder stats for the website: GET /v2/stats (16 Dec 2026).

Distributors = unique dealers in the sheet, rounded DOWN to the nearest 50 ("600+").
States = states with at least MIN_PER_STATE dealers (pincode -> state from India Post),
so one stray dealer elsewhere does not add a state. Cached for an hour.
"""
import time

from flask import Blueprint, jsonify

import places

MIN_PER_STATE = 3
TTL = 3600
SHORT = {"Uttar Pradesh": "UP", "Madhya Pradesh": "MP", "Himachal Pradesh": "HP"}
_cache = {"at": 0, "data": None}


def round_down(n, step=50):
    return (n // step) * step


def compute(rows):
    seen, per_state = set(), {}
    for r in rows:
        key = " ".join(str(r.get("details_hi") or r.get("name") or "").split())
        if not key or key in seen:
            continue
        seen.add(key)
        info = places.pincode_info(r.get("pincode"))
        if info:
            per_state[info["state"]] = per_state.get(info["state"], 0) + 1
    n = len(seen)
    states = sorted([s for s, c in per_state.items() if c >= MIN_PER_STATE], key=lambda s: -per_state[s])
    shown = round_down(n) if n >= 50 else n
    return {"ok": True, "distributors": shown, "distributors_label": f"{shown}+" if n >= 50 else str(n),
            "states": len(states), "state_names": [SHORT.get(s, s) for s in states]}


def make_blueprint(rows_fn):
    bp = Blueprint("neev_stats", __name__)

    @bp.route("/v2/stats", methods=["GET"])
    def stats():
        if _cache["data"] is None or time.time() - _cache["at"] > TTL:
            _cache["data"], _cache["at"] = compute(rows_fn()), time.time()
        resp = jsonify(_cache["data"])
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    return bp
