import os, sys
os.environ.setdefault("DATABASE_URL", "")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import main  # noqa: E402  (init() fails quietly without a DB)

FAKE_ROWS = [
    {"pincode": "125001", "name": "बालाजी कृषि स्टोर (बांदाहेड़ी)", "address": "Bandaheri, Hisar", "details_hi": "बालाजी कृषि स्टोर (बांदाहेड़ी)\nपता: बस स्टैंड के पास, हिसार\nमो: 93064 01471"},
    {"pincode": "125001", "name": "भारत बीज केंद्र (हिसार)", "address": "Sirsa Road, Hisar", "details_hi": "भारत बीज केंद्र (हिसार)\nमो: 98123 41306"},
    {"pincode": "125001", "name": "सैनी बीज भंडार (निजोली कलां)", "address": "Nijoli Kalan, Hisar", "details_hi": "सैनी बीज भंडार\nमो: 98128 65711"},
    {"pincode": "125005", "name": "उत्तम खाद बीज भंडार", "address": "Behbalpur, Hisar", "details_hi": "उत्तम खाद बीज भंडार\nमो: 83988 88054"},
    {"pincode": "125033", "name": "बाबा श्री राम एंटरप्राइजेज", "address": "Petwar, Hisar", "details_hi": "बाबा श्री राम एंटरप्राइजेज\nमो: 99929 15457"},
    {"pincode": "152116", "name": "बराड़ कीटनाशक", "address": "Bazidpur, Abohar", "details_hi": "बराड़ कीटनाशक\nमो: 94644 61796"},
    {"pincode": "152107", "name": "एशिया एग्रो सेंटर", "address": "Malout", "details_hi": "एशिया एग्रो सेंटर\nमो: 98152 12128"},
    {"pincode": "301001", "name": "शुभम ट्रेडर्स", "address": "Alwar", "details_hi": "शुभम ट्रेडर्स\nमो: 94140 17423"},
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "sheet_rows", lambda force=False: [dict(r) for r in FAKE_ROWS])
    main.app.config["TESTING"] = True
    return main.app.test_client()
