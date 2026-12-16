"""Website dealer finder lead capture: POST /v2/web-lead.

The farmer searches a PIN on neevseeds.com and may add a WhatsApp number.
The dealer list always shows on the page; this endpoint only stores the lead
and, when allowed, asks Botspace to send the approved dealer template.

Sending is controlled by WEBLEAD_MODE (default "off"):
  off   store the lead, never send (the page shows the wa.me fallback)
  test  send only to numbers listed in WEBLEAD_TEST_PHONES (comma separated)
  live  send to every valid number
Secrets live in Render env vars: BOTSPACE_API_KEY, TURNSTILE_SECRET (optional).
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import Blueprint, jsonify, request

from neev_v2 import bold_name, hindi_address, normalise_pincode, pretty_mobiles

BOTSPACE_BASE = "https://public-api.bot.space"
CHANNEL_ID = os.environ.get("BOTSPACE_CHANNEL_ID", "6761a10cf5b0bfa3fa8a79b5")
TEMPLATE_2 = os.environ.get("WEBLEAD_TEMPLATE_2", "neev_web_dealers_2")
TEMPLATE_1 = os.environ.get("WEBLEAD_TEMPLATE_1", "neev_web_dealers_1")
CONSENT_VERSION = "web-v1-2026-12-16"
WA_NUMBER = "919719089000"
PER_IP_PER_HOUR = 10
CROPS = {"wheat": "गेहूं", "paddy": "धान", "maize": "मक्का", "mustard": "सरसों", "bajra": "बाजरा",
         "moong": "मूंग", "fodder": "चारा", "vegetables": "सब्ज़ी"}

_ip_hits = {}
_ip_lock = threading.Lock()
_table_ready = {"ok": False}
_db = {"run": None, "qry": None}  # set by make_blueprint; tests swap them


def normalise_phone(raw):
    """Indian mobile to 10 digits, or None. Takes +91, 91, 0 prefixes, spaces, dashes, Hindi digits."""
    d = re.sub(r"\D", "", str(raw or "").translate(str.maketrans("०१२३४५६७८९", "0123456789")))
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return d if re.fullmatch(r"[6-9]\d{9}", d) else None


def wa_link(pin):
    return "https://wa.me/" + WA_NUMBER + "?text=" + urllib.parse.quote("डीलर " + (pin or ""))


def _mode():
    return (os.environ.get("WEBLEAD_MODE") or "off").strip().lower()


def send_allowed(phone):
    mode = _mode()
    if mode == "live":
        return True
    if mode == "test":
        allow = {normalise_phone(p) for p in (os.environ.get("WEBLEAD_TEST_PHONES") or "").split(",")}
        return phone in allow
    return False


def dealer_slots(rows, mobile_fn, pin):
    """[(name_with_bold, address, mobiles)] for the template, never an empty value."""
    out = []
    for r in rows[:2]:
        hi = r.get("details_hi") or ""
        name = (r.get("name") or hi.split("\n")[0][:80]).strip()
        addr = hindi_address(hi) or (r.get("address") or "").strip() or ("पिनकोड " + (r.get("pincode") or pin))
        mob = pretty_mobiles(mobile_fn(hi)) or "97190 89000"
        out.append((bold_name(name) or "नीव सीड्स डीलर", addr, mob))
    return out


def template_payload(phone, pin, slots):
    variables = [pin]
    for s in slots:
        variables += list(s)
    return {
        "name": "Farmer " + phone[-4:],
        "phone": "+91" + phone,
        "templateId": TEMPLATE_2 if len(slots) >= 2 else TEMPLATE_1,
        "variables": variables,
    }


def _post(path, body, timeout=8):
    key = os.environ.get("BOTSPACE_API_KEY", "")
    url = BOTSPACE_BASE + path + "?apiKey=" + urllib.parse.quote(key)
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")[:500]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:500]
    except Exception as e:  # timeout, DNS, TLS
        return 0, str(e)[:500]


def botspace_send(phone, pin, slots, dealers_shown):
    """Create/refresh the contact (best effort), then send the template. Returns (ok, detail)."""
    _post("/v1/contact", {
        "name": "Farmer " + phone[-4:], "phone": "+91" + phone, "labels": ["S-web"],
        "contactProperties": {"source": "website", "pincode": pin, "dealers_shown": dealers_shown,
                              "lead_stage": "web_dealers_sent", "lead_date": time.strftime("%Y-%m-%d"),
                              "updates_optin": "yes"},
    })
    status, text = _post("/v1/" + CHANNEL_ID + "/message/send-message", template_payload(phone, pin, slots))
    return 200 <= status < 300, (str(status) + " " + text)[:500]


def verify_turnstile(token, ip):
    secret = os.environ.get("TURNSTILE_SECRET", "")
    if not secret:
        return True
    data = urllib.parse.urlencode({"secret": secret, "response": token or "", "remoteip": ip}).encode()
    try:
        with urllib.request.urlopen("https://challenges.cloudflare.com/turnstile/v0/siteverify", data, timeout=5) as r:
            return bool(json.loads(r.read()).get("success"))
    except Exception as e:
        logging.warning("turnstile check failed open: %s", e)
        return True  # Cloudflare down must not block farmers; rate limits still apply


def ip_ok(ip, now=None):
    now = now or time.time()
    with _ip_lock:
        hits = [t for t in _ip_hits.get(ip, []) if now - t < 3600]
        if len(hits) >= PER_IP_PER_HOUR:
            _ip_hits[ip] = hits
            return False
        hits.append(now)
        _ip_hits[ip] = hits
        return True


def make_blueprint(nearest_fn, mobile_fn, run_fn, qry_fn):
    bp = Blueprint("neev_weblead", __name__)
    _db["run"], _db["qry"] = run_fn, qry_fn

    def ensure_table():
        if _table_ready["ok"]:
            return
        _db["run"]("""CREATE TABLE IF NOT EXISTS web_leads(
            id SERIAL PRIMARY KEY, created_at TIMESTAMPTZ DEFAULT NOW(),
            phone TEXT NOT NULL, pincode TEXT NOT NULL, match_level TEXT,
            dealers_shown TEXT, dealers_count INT, consent_version TEXT,
            send_status TEXT, send_detail TEXT, ip_hash TEXT, page TEXT)""")
        _db["run"]("CREATE INDEX IF NOT EXISTS idx_web_leads_phone ON web_leads(phone, created_at)")
        _db["run"]("ALTER TABLE web_leads ADD COLUMN IF NOT EXISTS crop TEXT")
        _table_ready["ok"] = True

    @bp.route("/v2/web-lead", methods=["POST", "OPTIONS"])
    def web_lead():
        if request.method == "OPTIONS":
            return "", 204
        body = request.get_json(silent=True) or {}
        pin = normalise_pincode(body.get("pincode"))
        phone = normalise_phone(body.get("phone"))
        if body.get("website"):  # honeypot field, humans never fill it
            return jsonify({"ok": True, "sent": False, "wa_link": wa_link(pin)})
        if not pin:
            return jsonify({"ok": False, "error": "bad_pincode"}), 400
        if not phone:
            return jsonify({"ok": False, "error": "bad_phone", "wa_link": wa_link(pin)}), 400
        if body.get("consent") is not True:
            return jsonify({"ok": False, "error": "no_consent", "wa_link": wa_link(pin)}), 400
        ip = (request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", "")
              .split(",")[0].strip() or request.remote_addr or "")
        if not ip_ok(ip):
            return jsonify({"ok": False, "error": "rate_limited", "wa_link": wa_link(pin)}), 429
        if not verify_turnstile(body.get("ts"), ip):
            return jsonify({"ok": False, "error": "bot_check", "wa_link": wa_link(pin)}), 400

        rows, level = nearest_fn(pin)
        names = ", ".join((r.get("name") or (r.get("details_hi") or "").split("\n")[0][:80]).strip() for r in rows)
        slots = dealer_slots(rows, mobile_fn, pin)

        recent = None
        try:
            ensure_table()
            recent = _db["qry"]("SELECT id FROM web_leads WHERE phone=%s AND send_status='sent' "
                            "AND created_at > NOW() - INTERVAL '24 hours' LIMIT 1", (phone,))
        except Exception as e:
            logging.error("web_leads table: %s", e)

        if not slots:
            status, detail = "no_dealer", ""
        elif recent and _mode() != "test":  # test numbers can be re-sent while testing
            status, detail = "skipped_24h", ""
        elif not send_allowed(phone):
            status, detail = "not_sent_" + _mode(), ""
        else:
            ok, detail = botspace_send(phone, pin, slots, names)
            status = "sent" if ok else "failed"

        try:
            _db["run"]("INSERT INTO web_leads(phone,pincode,match_level,dealers_shown,dealers_count,consent_version,"
                   "send_status,send_detail,ip_hash,page) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                   (phone, pin, level, names, len(rows), CONSENT_VERSION, status, detail,
                    hashlib.sha256(ip.encode()).hexdigest()[:16], str(body.get("page") or "")[:200]))
        except Exception as e:
            logging.error("web_leads insert: %s", e)

        return jsonify({"ok": True, "sent": status in ("sent", "skipped_24h"), "status": status,
                        "dealers_count": len(rows), "wa_link": wa_link(pin)})

    @bp.route("/v2/web-lead/crop", methods=["POST", "OPTIONS"])
    def web_lead_crop():
        """Optional one-tap crop after the lead is saved. Updates the latest lead row for this phone."""
        if request.method == "OPTIONS":
            return "", 204
        body = request.get_json(silent=True) or {}
        phone = normalise_phone(body.get("phone"))
        crop = str(body.get("crop") or "").strip().lower()
        if not phone or crop not in CROPS:
            return jsonify({"ok": False, "error": "bad_input"}), 400
        ip = (request.headers.get("CF-Connecting-IP") or request.remote_addr or "")
        if not ip_ok(ip):
            return jsonify({"ok": False, "error": "rate_limited"}), 429
        found = []
        try:
            ensure_table()
            found = _db["qry"]("UPDATE web_leads SET crop=%s WHERE id=(SELECT id FROM web_leads WHERE phone=%s "
                               "AND created_at > NOW() - INTERVAL '1 day' ORDER BY created_at DESC LIMIT 1) "
                               "RETURNING id", (crop, phone)) or []
        except Exception as e:
            logging.error("web_leads crop: %s", e)
        if not found:
            return jsonify({"ok": False, "error": "no_recent_lead"}), 404
        if send_allowed(phone) and os.environ.get("BOTSPACE_API_KEY"):
            _post("/v1/contact", {"name": "Farmer " + phone[-4:], "phone": "+91" + phone,
                                  "contactProperties": {"crop_interest": crop}})
        return jsonify({"ok": True, "crop": crop})

    return bp
