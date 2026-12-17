"""Sheet-driven bot content (17 Dec 2026).

The Google Sheet "Neev Bot Content" pushes its Approved rows as one JSON
document (see docs/plans/2026-12-17-sheet-bot-connect-plan.md, Task 1).
ContentStore checks every row again, merges it over the last good version
and answers lookups with a pa/en -> hi fallback. A row that fails a check,
or is missing from a push, keeps its last good value, so a bad edit in the
Sheet never blanks the bot. Products (Live flags) and menus are replaced
whole on every accepted push.
"""
import os
import re
import threading

LANGS = ("hi", "pa", "en")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MAX_SLOTS = 4
LIMITS = {"text": 1024, "name": 24, "label": 20}
PRICE_RE = re.compile(r"₹|रुपये|रुपए|रुपया|\bRs\.?\s?\d|/\s?kg|प्रति किलो", re.I)
MEDIA_EXT = {"poster": (".jpg", ".jpeg", ".png", ".webp"), "video": (".mp4",), "voice": (".ogg", ".opus")}
MEDIA_REASON = {"poster": "poster_bad_link", "video": "video_bad_link", "voice": "voice_not_ogg"}


def _norm_phone(p):
    d = re.sub(r"\D", "", str(p or ""))
    return d[-10:] if len(d) >= 10 else d


def text_problem(s, limit):
    """Reason a farmer-facing text must not go out, or ''."""
    s = (s or "").strip()
    if not s:
        return "empty"
    if PRICE_RE.search(s):
        return "price"
    if "नींव" in s:
        return "brand"
    if len(s) > limit:
        return "too_long"
    return ""


def media_ok(field, url):
    url = (url or "").strip()
    if not url:
        return True
    path = url.split("?", 1)[0].lower()
    return url.startswith("https://") and path.endswith(MEDIA_EXT[field])


class ContentStore:
    def __init__(self):
        self._lock = threading.Lock()
        self.version = None
        self.content = {}    # (code, lang) -> {name, text, poster, video, voice}
        self.messages = {}   # (key, lang) -> text
        self.buttons = {}    # (key, lang) -> label
        self.live = set()
        self.menus = {}      # "Dec" / "Fallback" -> [codes]

    # ---- push -------------------------------------------------------
    def load(self, doc):
        version = str(doc.get("version") or "")
        with self._lock:
            if self.version and version and version < self.version:
                return {"version": self.version, "ignored": True, "accepted": 0, "rejected": []}
            rejected, accepted = [], 0

            def bad(tab, key, lang, reason):
                rejected.append({"tab": tab, "key": key, "lang": lang, "reason": reason})

            for r in doc.get("content") or []:
                code, lang = str(r.get("code", "")).strip(), r.get("lang")
                if not code or lang not in LANGS:
                    bad("content", code, lang, "bad_key"); continue
                why = text_problem(r.get("text"), LIMITS["text"]) or (
                    text_problem(r.get("name"), LIMITS["name"]) if (r.get("name") or "").strip() else "")
                if why:
                    bad("content", code, lang, why); continue
                row = {"name": (r.get("name") or "").strip(), "text": r["text"].strip()}
                for f in MEDIA_EXT:
                    if media_ok(f, r.get(f)):
                        row[f] = (r.get(f) or "").strip()
                    else:
                        row[f] = ""
                        bad("content", code, lang, MEDIA_REASON[f])
                self.content[(code, lang)] = row
                accepted += 1

            for tab, store, field, limit in (("messages", self.messages, "text", LIMITS["text"]),
                                             ("buttons", self.buttons, "label", LIMITS["label"])):
                for r in doc.get(tab) or []:
                    key, lang = str(r.get("key", "")).strip(), r.get("lang")
                    if not key or lang not in LANGS:
                        bad(tab, key, lang, "bad_key"); continue
                    why = text_problem(r.get(field), limit)
                    if why:
                        bad(tab, key, lang, why); continue
                    store[(key, lang)] = r[field].strip()
                    accepted += 1

            if doc.get("products"):
                self.live = {str(p.get("code")).strip() for p in doc["products"] if p.get("live")}
            if doc.get("menus"):
                self.menus = {str(m.get("month")).strip(): [str(c).strip() for c in (m.get("slots") or []) if str(c).strip()]
                              for m in doc["menus"]}
            if version:
                self.version = version
            return {"version": self.version, "accepted": accepted, "rejected": rejected}

    # ---- lookups ----------------------------------------------------
    @staticmethod
    def _chain(lang):
        return (lang, "hi") if lang in LANGS and lang != "hi" else ("hi",)

    def text(self, key, lang):
        for l in self._chain(lang):
            if (key, l) in self.messages:
                return self.messages[(key, l)]
        return None

    def button(self, key, lang):
        for l in self._chain(lang):
            if (key, l) in self.buttons:
                return self.buttons[(key, l)]
        return None

    def card(self, code, lang):
        rows = [self.content.get((code, l)) for l in self._chain(lang)]
        rows = [r for r in rows if r]
        if not rows:
            return None
        out = {}
        for f in ("name", "text", "poster", "video", "voice"):
            out[f] = next((r[f] for r in rows if r.get(f)), "")
        return out

    def menu(self, month, lang):
        slots = self.menus.get(MONTHS[month - 1]) if month and 1 <= month <= 12 else None
        if slots is None:
            slots = self.menus.get("Fallback", [])
        out = []
        for code in slots:
            if code in self.live and len(out) < MAX_SLOTS:
                c = self.card(code, lang)
                out.append({"code": code, "name": (c or {}).get("name") or code})
        return out

    # ---- switch -----------------------------------------------------
    @staticmethod
    def mode():
        m = (os.environ.get("CONTENT_MODE") or "off").strip().lower()
        return m if m in ("off", "test", "live") else "off"

    def allowed(self, phone):
        m = self.mode()
        if m == "live":
            return True
        if m == "test":
            allow = {_norm_phone(p) for p in (os.environ.get("CONTENT_TEST_PHONES") or "").split(",") if p.strip()}
            return _norm_phone(phone) in allow
        return False


STORE = ContentStore()
