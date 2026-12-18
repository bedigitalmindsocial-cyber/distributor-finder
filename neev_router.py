"""GET /v2/route: understand any farmer message and pick the reply and the next step.

Rules mined from the full Botspace log (542,286 messages, 9 Dec 2025 to 8 Dec 2026). No AI:
fixed Hindi wording, facts only from data/products_hi.json (built from neev-botspace/kb/out).
The bot sends reply_hi (if not empty) and then does `next`:
  dealers        call /v2/dealers with `pincode`
  ask_pincode    reply already asks for the pincode; wait for it (pincode question)
  place_lookup   try the text as a town via /v2/dealers?pincode=<text>; on failure send reply_hi
  product_card   open the card for `product_code` (reply_hi is empty)
  variety_list   reply_hi lists this crop's Neev seeds; farmer types a code or a pincode
  crop_menu      send this month's crop menu after reply_hi
  careers/trade  side doors (reply_hi is the approved CAREERS / TRADE text)
  care           a person must follow up (complaint, order): assign to care@
  none           nothing more (reply_hi may be a short thanks, or empty for other bots' auto-replies)
"""
import datetime
import json
import os
import re

from flask import Blueprint, jsonify, request

NEXT_STEPS = {"dealers", "ask_pincode", "place_lookup", "product_card", "variety_list", "crop_menu",
              "careers", "trade", "care", "none"}
NEEV_PHONE = "97190 89000"
_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "data", "products_hi.json"), encoding="utf-8") as f:
    PRODUCTS = json.load(f)
with open(os.path.join(_HERE, "data", "menu_by_month.json"), encoding="utf-8") as f:
    MENU = {int(k): v for k, v in json.load(f).items()}
with open(os.path.join(_HERE, "data", "pitch_hi.json"), encoding="utf-8") as f:
    PITCH = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
with open(os.path.join(_HERE, "data", "catalog_extra_hi.json"), encoding="utf-8") as f:
    EXTRA = {k: v for k, v in json.load(f).items() if not k.startswith("_")}  # seeds with no bot card yet
CODES = sorted(PRODUCTS)
_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
MONTH_HI = {1: "जनवरी", 2: "फ़रवरी", 3: "मार्च", 4: "अप्रैल", 5: "मई", 6: "जून", 7: "जुलाई", 8: "अगस्त",
            9: "सितंबर", 10: "अक्टूबर", 11: "नवंबर", 12: "दिसंबर"}

# Old Background keyword flows still ON (neev-botspace audit, 9 Dec): they answer these words themselves.
# The router still classifies the message, and sets old_flow so the bot can stay quiet instead of replying twice.
OLD_FLOW_WORDS = {"7200": "7200_ Carrot_2026", "गाजर": "7200_ Carrot_2026", "gajar": "7200_ Carrot_2026",
                  "4220": "4220_ RADISH_ Flow", "मूली ": "4220_ RADISH_ Flow", "2551": "2551_Bajra_2026",
                  "bajra": "2551_Bajra_2026", "@neev2511": "2511 durga krishi seva kendra | alok",
                  "@neev2551": "2551 durga krishi seva | ALOK", "रेट और जानकारी चाहिए": "old buttons",
                  "अभी कॉल करें": "old buttons"}

# ---------- approved copy (neev-botspace/copy/messages_hi.md, 8 Dec 2026) ----------
WELCOME = "नमस्ते जी 🙏 नीव सीड्स में आपका स्वागत है।\n\nयहाँ आपको बीज की पूरी जानकारी और आपके पास के डीलर का नंबर मिलेगा।"
PIN_LINE = "👉 अपना *पिनकोड या कस्बे का नाम* लिखकर भेजें, जैसे 125001 या हिसार"
PIN_LINE_PLAIN = "👉 अपना पिनकोड या कस्बे का नाम लिखकर भेजें, जैसे 125001 या हिसार"  # when a 📞 number is the main answer
PIN_WHY = "ठीक है जी।\nआपके पास का डीलर ढूँढने के लिए आपका पिनकोड या कस्बे का नाम चाहिए, ताकि आपको बेकार चक्कर न लगाना पड़े।\n"
PRICE = ("रेट जानना ज़रूरी है जी, ताकि दुकान पर कोई उलझन न हो।\n"
         "बीज का रेट और स्टॉक डीलर ही बताते हैं, इसलिए सही रेट आपके पास का नीव सीड्स डीलर बताएगा।\n")
QUALITY = ("असली बीज की चिंता बिल्कुल सही है जी।\n"
           "बीज नीव सीड्स के डीलर से ही लें, पैकेट पर नीव सीड्स का नाम और कोड देख लें और बिल ज़रूर लें।\n")
CAREERS = ("नौकरी में रुचि के लिए धन्यवाद जी।\n\nखाली जगह और आवेदन की जानकारी यहाँ है:\n🌐 https://neevseeds.com/careers/\n\n"
           "या इसी नंबर पर फ़ोन करें:\n📞 " + NEEV_PHONE)
TRADE = ("नीव सीड्स के साथ काम करने में रुचि के लिए धन्यवाद जी।\n\nहमसे यहाँ संपर्क करें:\n🌐 https://neevseeds.com/contact-us/\n\n"
         "या इसी नंबर पर फ़ोन करें:\n📞 " + NEEV_PHONE)
PIN_REMIND = "यह जगह समझ नहीं आई जी।\n👉 *6 अंकों का पिनकोड* लिखें, जैसे 125001\nया पास के बड़े कस्बे या ज़िले का नाम लिखें।"
PIN_SHORT = "पास के नीव सीड्स डीलर का नंबर चाहिए तो\n" + PIN_LINE
PRICE_AT_PIN = "रेट डीलर ही बताते हैं जी।\n👉 बस अपना *पिनकोड या कस्बे का नाम* भेज दें, पास के डीलर का नंबर अभी मिल जाएगा।"
OK_AT_PIN = "👉 जी, बस अपना *पिनकोड या कस्बे का नाम* भेज दें, जैसे 125001 या हिसार\nपास के नीव सीड्स डीलर का नंबर अभी मिल जाएगा।"
PIN_WRONG = "*पिनकोड 6 अंकों का होता है* जी, जैसे 125001\n👉 एक बार फिर से भेज दें।"
COMPLAINT = ("आपको परेशानी हुई, इसका हमें दुख है जी।\nहमारी टीम आपसे जल्द बात करेगी।\n\n"
             "👉 बीज का कोड, अपना पिनकोड या कस्बा, और खेत या पैकेट की फ़ोटो *यहीं भेज दें*, ताकि जल्दी मदद हो सके।\n\n"
             "या सीधे फ़ोन करें:\n📞 " + NEEV_PHONE)
ORDER = ("ऑर्डर, पेमेंट और डिलीवरी की जानकारी हमारी टीम देगी जी।\nइसी नंबर पर फ़ोन करें:\n📞 " + NEEV_PHONE + "\n\n"
         "पास के डीलर से बीज लेना हो तो\n" + PIN_LINE_PLAIN)
CALL = ("नीव सीड्स से बात करने के लिए इसी नंबर पर फ़ोन करें जी:\n📞 " + NEEV_PHONE + "\n\n"
        "पास के नीव सीड्स डीलर का नंबर चाहिए तो\n" + PIN_LINE_PLAIN)
MEDIA = "आपकी फ़ोटो या वीडियो मिल गया जी, धन्यवाद।\nहमारी टीम इसे देखेगी।\n\n" + PIN_SHORT
QUESTION = "किस बीज के बारे में पूछ रहे हैं जी?\n👉 नीचे से अपनी *फ़सल* चुनें, या बीज का कोड पता हो तो लिखें (जैसे 4357)।"
FARM_Q = ("बीज दर और बुवाई का समय हर फ़सल और किस्म का अलग होता है जी।\n\n"
          "👉 नीचे से अपनी *फ़सल* चुनें, उस फ़सल के बीज की पूरी जानकारी भेजेंगे।")
DEALER_RATE = "रेट और स्टॉक आपके पास का डीलर बताएगा।"
CROP_OTHER = "इस फ़सल का बीज अभी नीव सीड्स की लिस्ट में नहीं है जी।\nनीचे इस महीने के बीज देखें।"
THANKS = "धन्यवाद जी 🙏\nकोई और सवाल हो तो यहीं लिख दें।"
CROP_ASK = "किस फ़सल का बीज देख रहे हैं जी?\nनीचे से चुनें।"

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEV = "ऀ-ॿ਀-੿"  # Devanagari + Gurmukhi letters


def _kw(words):
    """One regex for many keywords. Latin words need non-letters on both sides; Indic words need a
    non-letter before them (Hindi suffixes after are fine: रेट/रेटों)."""
    parts = []
    for w in words:
        e = re.escape(w).replace(r"\ ", r"\s*")
        if re.search("[a-z]", w):
            parts.append(r"(?<![a-z])" + e + r"(?![a-z])")
        else:
            parts.append(r"(?<![" + DEV + r"])" + e)
    return re.compile("|".join(parts))


AUTO_REPLY = re.compile(r"thank you for contacting|we'?re unavailable right now|will get back to you|"
                        r"संपर्क करने के लिए धन्यवाद|this is an automated|auto.?reply|i'?m sorry,? i didn'?t understand")
COMPLAINT_RE = re.compile(
    r"germination.{0,20}(nahi|nhi|nahin|kam|bekar|nai)|(nahi|nhi|nahin|na)\s*(uga|ugi|uge|ugaa|jama|jami|nikla|nikli)|"
    r"(uga|ugi|uge|ugaa|jama|jami)\s*(hi\s*)?(nahi|nhi|nahin)|अंकुरित\s*नहीं|नहीं\s*उग|उग[ाीे]?\s*(ही\s*)?नहीं|"
    r"जमा[वव]?\s*नहीं|kharab\s*(nikla|nikli|hai|ho|tha|hua)|खराब\s*(निकल|है|हो|था|हुआ)|"
    r"(?<![a-z])(complaint|complain|compaint|shikayat|refund|fraud|frod|farod|dhokha|bakwas beej)(?![a-z])|"
    r"शिकायत|कम्प्लेंट|फ्रॉड|फरोड|धोखा|"
    r"(nakli|नकली|fake|duplicate)\s*(beej|bij|बीज)?\s*(diya|दिया|nikla|निकला|de\s*diya|mila|मिला)|"
    r"(zyada|jyada|jada|ज़्यादा|ज्यादा)\s*(paise|पैसे|rate|रेट|le\s*raha|ले\s*रहा)|mrp\s*se\s*(zyada|jyada)")
JOB = _kw(["job", "jobs", "naukri", "naukari", "nokri", "vacancy", "vacancies", "vecancy", "resume", "resum", "cv",
           "biodata", "bio data", "career", "careers", "fresher", "bsc ag", "b.sc", "bsc agriculture", "msc", "m.sc",
           "hiring", "interview", "salary", "selery", "internship", "kaam chahiye", "kam karne ke liye",
           "kaam karne ke liye", "नौकरी", "जॉब", "काम चाहिए",
           "वैकेंसी", "बायोडाटा"])
TRADE_RE = re.compile(
    r"dealer\s*ship|distributor\s*ship|distributership|डीलर\s*शिप|डिस्ट्रीब्यूटर\s*शिप|"
    r"(distributor|distributer|dealer|delar|डीलर|डिस्ट्रीब्यूटर)\s*(ban|बन)|(agency|एजेंसी)\s*(le|chahiye|लेनी|लेना|चाहिए)|"
    r"(meri|apni|मेरी|हमारी|hamari)\s*(dukan|dukaan|shop|दुकान)|dukan\s*ke\s*liye|दुकान\s*के\s*लिए|"
    r"(dukandar|दुकानदार|retailer|रिटेलर|wholesale|wholesaler|होलसेल|thok|थोक)|"
    r"(beej|bij|बीज|khad\s*beej|खाद\s*बीज)\s*(bhandar|भंडार)|krishi\s*seva\s*kendra|कृषि\s*सेवा\s*केंद्र|"
    r"(main|mai|me|मैं)\s*(dealer|डीलर)\s*(hu|hoon|हूँ|हूं)|bechna|बेचना|बेचने")
ASKS_WHO_SELLS = re.compile(
    r"(dealer\s*ship|distributor\s*ship)\s*(kiske|kis\s*ke|kiski|किसके|किस\s*के)|"
    r"(dukandar|दुकानदार|retailer|रिटेलर)\s*(ka|की|का|ke)?\s*(number|no|nambar|नंबर|नम्बर|pata|पता|kahan|kaha|कहां|कहाँ|kaun|कौन|batao|बताओ|बताइए)")
ORDER_RE = re.compile(
    r"courier|curiyar|kuriyar|korier|coriar|कुरियर|कोरियर|cash\s*on\s*delivery|(?<!pin\s)(?<![a-z])cod(?![a-z])|"
    r"home\s*delivery|delivery|delevery|dilevery|delivary|डिलीवरी|डिलेवरी|parcel|parsal|पार्सल|"
    r"ghar\s*(pe|par|tak)?\s*bhej|घर\s*(पर|तक)?\s*भेज|online\s*(order|mang|kharid)|"
    r"payment\s*(kar|kiya|done|ho)|पेमेंट|tracking|dispatch|order\s*(kiya|kar\s*diya|kab)|ऑर्डर")
PAYMENT_HINT = re.compile(r"payment|पेमेंट")
WHERE = _kw(["kaha", "kahan", "kha", "kanha", "milega", "milegi", "mil jayega", "mil jaega", "milta", "mil sakta",
             "dealer", "delar", "dilar", "diler", "deler", "dealar", "diller", "deller", "dilr", "distributor",
             "distributer", "dukan", "dukaan", "shop", "store", "nearest", "near me", "najdik", "najdeek", "nazdik",
             "nazdeek", "najdiki", "nazdiki", "address", "adress", "डीलर", "डिलर", "डिस्ट्रीब्यूटर", "दुकान", "कहां",
             "कहाँ", "कहा मिल", "मिलेगा", "मिलेगी", "मिलता", "नज़दीक", "नजदीक", "नज़दीकी", "पता बता", "पता चाहिए"])
PRICE_KW = _kw(["rate", "rates", "ret", "rat", "rait", "reat", "rete", "reta", "price", "prise", "prize", "pric",
                "pirce", "kimat", "keemat", "kimmat", "kimt", "kemat", "bhav", "bhaav", "bhaw", "daam", "mrp", "cost",
                "kitne ka", "kitne ki", "kitna ka", "kitne rupaye", "kitne rupay", "kitne rs", "kitne paise",
                "per kg", "रेट", "कीमत", "किमत", "किंमत", "भाव", "दाम", "मूल्य", "प्राइस", "कितने का", "कितने की",
                "कितने रुपए", "रैट", "ਰੇਟ", "ਕੀਮਤ", "ਕਿੰਨੇ ਦਾ", "ਭਾਅ", "ભાવ"])
PRICE_TRAP = re.compile(r"treatment|वेरेटी|प्रभाव|स्वभाव")
QUALITY_KW = _kw(["asli", "asal", "nakli", "original", "duplicate", "guarantee", "garanti", "gaaranti", "garantee",
                  "gurantee", "guaranty", "garanty", "warranty", "bharosa", "fake", "quality", "असली", "नकली",
                  "गारंटी", "गरंटी", "भरोसा", "क्वालिटी", "वारंटी"])
CALL_RE = re.compile(r"call\s*(kar|karo|kare|karna|me|mujhe|back)|(?<![a-z])call(?![a-z])|कॉल|काल\s*कर|"
                     r"phone\s*(kar|karo|kare|karna)|फ़?फोन\s*कर|baat\s*(karni|karna|karao|karwa|kar\s*sakt|ho\s*sakt)|"
                     r"बात\s*(करनी|करना|करवा|हो\s*सक)|contact\s*(number|no|nbr)|customer\s*care|"
                     r"(manager|मैनेजर|officer|अफ़सर|staff)\s*(ka|का)?\s*(number|no|नंबर|नम्बर)|"
                     r"(?<![a-z])(number|nambar|namber|no|नंबर|नम्बर)\.?\s*(do|dijiye|dejiye|dejye|dijye|de\s*do|bhejo|bhejiye|दो|दीजिए|भेजो|भेजें)(?![a-z])|"
                     r"संपर्क|sampark")
SEASON_RE = re.compile(
    r"(kaun|kon|konsa|kaunsa|konsi|kaunsi|कौन)\s*(sa|si|सा|सी)?\s*(beej|bij|बीज|fasal|fasl|फसल|फ़सल|variety|किस्म)|"
    r"(kya|क्या)\s*(lagay|lagae|lagaen|lagai|boy|boe|bona|bijai|bijae|buai|buwai|बोए|बोयें|बोएं|लगाए|लगाएं|लगाये|बिजाई|बुवाई)|"
    r"(is|es|इस)\s*(time|samay|mausam|season|mahine|समय|मौसम|महीने|सीज़न|सीजन)|"
    r"(abhi|अभी)\s*(kya|kaun|kon|क्या|कौन)|"
    r"(january|february|march|april|may|june|july|august|september|october|november|december|जनवरी|फरवरी|फ़रवरी|मार्च|"
    r"अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर)\s*(me|mein|में)\s*(kya|kaun|कौन|क्या)")
QUESTION_KW = _kw(["jankari", "jaankari", "details", "detail", "info", "information", "khasiyat", "paidavar",
                   "pedawar", "pedavar", "paidawar", "yield", "upaj", "production", "average", "quintal", "kuntal",
                   "kitne din", "bijai", "buai", "buwai", "bowai", "khad", "spray", "dawai", "dawa", "bimari", "rog",
                   "seed rate", "kitna beej", "kitna bij", "mitti", "sinchai", "जानकारी", "खासियत", "पैदावार", "उपज",
                   "उत्पादन", "कितने दिन", "बुवाई", "बिजाई", "बुआई", "खाद", "स्प्रे", "दवाई", "बीमारी", "रोग",
                   "कितना बीज", "बीज दर", "मिट्टी", "सिंचाई", "विशेषता", "किस्म", "laga sakte", "lga sakte",
                   "bo sakte", "लगा सकते", "बो सकते", "ਜਾਣਕਾਰੀ"])
GREETING_RE = re.compile(
    r"(hi+|hii+|hy+|hey+|hai|hello+|hellow|helo|hallo|hlo+|hlw|hl|halo|hillo|namaste|namste|namaskar|namskar|"
    r"ram\s*ram|jai\s*(shree|shri|sri)\s*ram|jay\s*shri\s*ram|radhe\s*radhe|sat\s*(sri|shri)\s*akal|"
    r"good\s*(morning|afternoon|evening)|gm|नमस्ते|नमस्कार|राम\s*राम|जय\s*श्री\s*राम|हेलो|हैलो|हलो|हाय|"
    r"ਸਤਿ\s*ਸ੍ਰੀ\s*ਅਕਾਲ|ਹੈਲੋ)")
OK_RE = re.compile(
    r"(ok+|okay|oky|ohk|okh|o\.k|thanks?|thank\s*(you|u)|thanku|thankyou|thnx|thnks|tnx|tq|ty|yes|yas|ha+|haan|han|"
    r"hanji|han\s*ji|ha\s*ji|hnji|ji|jee|thik|theek|thik\s*hai|theek\s*hai|achha|acha|good|nice|done|bye|"
    r"dhanyavad|dhanyawad|shukriya|ओके|धन्यवाद|ठीक\s*है|ठीक|हाँ|हां|हा|जी|जी\s*हाँ|यस|👍|🙏|👌|✌️|👏)")
QTY_RE = re.compile(r"\d+\s*(kg|kilo|किलो|packet|pkt|packat|पैकेट|bag|bags|बैग|thaila|थैला|quintal|क्विंटल)|"
                    r"(chahiye|chaiye|chahie|चाहिए)\s*$")
SPACE_JUNK = re.compile(r"[\s.,!?।'\"*~_\-:;()\[\]]+")

CROPS = [  # (crop_hi, regex, codes or "forage", single?)  order matters: specific first
    ("राई घास", _kw(["rye grass", "ryegrass", "राई घास"]), ["5252"]),
    ("चिकरी", _kw(["chicory", "chikri", "kasni", "चिकरी", "कासनी"]), ["3942"]),
    ("तोरिया", _kw(["toria", "तोरिया"]), ["3101"]),
    ("बरसीम", _kw(["berseem", "barseem", "bersim", "barsim", "बरसीम"]), ["4547", "1001"]),
    ("जई", _kw(["oats", "oat", "जई"]), ["4602"]),
    ("ज्वार", _kw(["jowar", "jwar", "juar", "jawar", "jvar", "sorghum", "ज्वार", "जवार"]), ["3808", "5155", "5161"]),
    ("चारा", _kw(["chara", "chari", "hara chara", "fodder", "चारा", "चरी", "हरा चारा"]), "forage"),
    ("गेहूं", _kw(["gehu", "gehun", "gehoon", "genhu", "gahu", "ghau", "gehu", "geu", "kanak", "knak", "wheat",
                  "wheet", "गेहूं", "गेहूँ", "गेहू", "गेंहू", "गेंहूं", "ਕਣਕ"]), ["4355", "4357"]),
    ("सरसों", _kw(["sarso", "sarson", "sarsho", "sarsoo", "serso", "sarsa", "mustard", "mustred", "सरसों", "सरसो",
                  "सरसौं", "ਸਰ੍ਹੋਂ"]), ["2772", "3232", "3101"]),
    ("धान", _kw(["dhan", "dhaan", "paddy", "padey", "rice", "basmati", "jiri", "धान", "बासमती", "ਝੋਨਾ", "ਪਰਮਲ"]),
     ["1747", "2424", "PB-1121", "PB-1509", "PB-1692", "PB-1718", "PB-1401", "PB-1885", "PB-1886", "PR-114", "PR-126"]),
    ("बाजरा", _kw(["bajra", "bajara", "bajre", "bajro", "bajri", "pearl millet", "बाजरा", "बाजरे", "बाजरी", "ਬਾਜਰਾ"]),
     ["2511", "2571", "4751"]),
    ("मक्का", _kw(["makka", "makki", "makai", "maize", "corn", "मक्का", "मक्की", "मकई"]), ["2224", "2222", "3414"]),
    ("जौ", re.compile(r"(?<![a-z])(barley|barly)(?![a-z])|(?<![" + DEV + r"])जौ(?![" + DEV + r"])|^jau(\s+(ka|ke|ki|beej|bij|seed))?$"),
     ["2963"]),
    ("ग्वार", _kw(["guar", "gwar", "gavar", "gawar", "ग्वार", "गुवार"]), ["3322"]),
    ("मूंग", re.compile(_kw(["moong", "moongi", "mung", "मूंग", "मूँग", "मूंगी", "ਮੂੰਗੀ", "ਮੂੰਗ"]).pattern), ["1400", "1401", "1402"]),  # 1400 own card since 9 Dec 2026
    ("उड़द", _kw(["urad", "उड़द", "उड़द"]), ["2021"]),
    ("कपास", _kw(["kapas", "cotton", "narma", "कपास", "नरमा"]), ["1010"]),
    # Neev vegetables (10 Dec 2026): after the field crops, so "matar boya, ab gehu" stays wheat
    ("भिंडी", _kw(["bhindi", "bhendi", "bhindy", "okra", "भिंडी", "भिण्डी"]), ["6500", "6505"]),
    ("खीरा", _kw(["kheera", "khira", "kheere", "cucumber", "खीरा", "खीरे"]), ["5959"]),
    ("लौकी", _kw(["lauki", "louki", "ghiya", "ghia", "bottle gourd", "लौकी", "घिया"]), ["6111"]),
    ("तोरी", _kw(["tori", "torai", "turai", "tauri", "sponge gourd", "तोरी", "तौरी", "तुरई", "तोरई"]), ["6365"]),
    ("कद्दू", _kw(["kaddu", "kadu", "pumpkin", "sitafal", "कद्दू", "सीताफल"]), ["6606"]),
    ("तरबूज", _kw(["tarbuj", "tarbooj", "tarbooz", "tarbuz", "watermelon", "तरबूज"]), ["6990"]),
    ("मूली", _kw(["mooli", "muli", "radish", "मूली"]), ["4220", "4240"]),
    ("गाजर", _kw(["gajar", "gajjar", "carrot", "गाजर"]), ["7200"]),
    ("पालक", re.compile(r"^(palak|पालक)$|(palak|पालक)\s*(ka|ki|ke|का|की|के)?\s*(beej|bij|seed|बीज|kheti|खेती)|spinach"),
     ["7700"]),  # Palak is also a name
    ("धनिया", _kw(["dhaniya", "dhania", "dhaniyan", "coriander", "धनिया"]), ["9110"]),
    ("मटर", _kw(["matar", "mattar", "peas", "मटर"]), ["8501"]),
    ("प्याज", _kw(["pyaj", "pyaz", "piyaj", "piyaz", "onion", "प्याज"]), ["8448"]),
    ("सब्ज़ी", _kw(["sabji", "sabzi", "sabjiyan", "vegetable", "vegetables", "सब्जी", "सब्ज़ी", "सब्जियों"]),
     ["6500", "5959", "6111", "6365", "6606", "6990", "4220", "7200", "7700", "9110", "8501", "8448"]),
]
CROP_OTHER_RE = _kw(["aloo", "alu", "potato", "आलू", "chana", "चना", "soyabean", "soybean", "सोयाबीन", "ganna",
                     "गन्ना", "tamatar", "टमाटर", "mirch", "मिर्च", "arhar", "अरहर", "masoor", "मसूर", "mungfali",
                     "मूंगफली"])
PADDY_NAMES = re.compile(r"(pusa|पूसा|pb|basmati|बासमती|dhan|dhaan|daan|धान|paddy|pr)\W*\d{3,4}|\d{3,4}\W*(dhan|dhaan|daan|धान|basmati|बासमती)")
NOT_A_CODE_AFTER = re.compile(r"^\s*((rs|rupay|rupaye|rupee|rupees|rupiye|rupye|rupya|rupaiya)(?![a-z])|r(?![a-z])|रु|₹|/-|ka\s*saal)")
YEAR_AFTER = re.compile(r"^\s*((se|me|mein|tak)(?![a-z])|में|से|तक)")  # "2024 me": a year, only for 19xx/20xx numbers
MONEY_RE = re.compile(r"rupe|rupi|rupy|rupa|रुप|₹|(?<![a-z])rs(?![a-z])|nuksa|नुकसा|(?<![a-z])bill(?![a-z])|बिल(?![\u0900-\u097f])|"
                      r"payment|paise|pese|पैसे|diye(?![a-z])|दिए|दिये")
PADDY_CTX = re.compile(r"ਪੂਸਾ|ਝੋਨਾ|ਬਾਸਮਤੀ|(?<![a-z])(dan|muchal|mushal|muchhal)(?![a-z])|मुच्छल|मुछल|"
                       r"(?<!\d)(1121|1509|1692|1718|1885|1886)(?!\d)")
NOT_A_CODE_BEFORE = re.compile(r"(साल|saal|year|sal|₹|rs\.?|/|-|\.)\s*$")


BUTTON_PREFIX = re.compile(r"^\s*(template|list|quick)\s*reply\s*-\s*")


def norm(msg):
    s = str(msg or "").translate(DEV_DIGITS).lower()
    s = BUTTON_PREFIX.sub("", s)  # old flows' buttons come back as "Template Reply - हां"
    return re.sub(r"\s+", " ", s).strip()


PHONE_RE = re.compile(r"(?<!\d)(\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)|(?<!\d)[6-9]\d{3}[\s-]\d{6}(?!\d)")


def find_pincode(s):
    s = PHONE_RE.sub(" ", s)
    t = re.sub(r"(?<=\d)[\s-](?=\d)", "", s) if re.fullmatch(r"[\d\s-]+", s) else s
    runs = re.findall(r"(?<!\d)[1-8]\d{5}(?!\d)", t)
    return runs[0] if len(set(runs)) == 1 else ""


def _year(num, after):
    return bool(re.fullmatch(r"(19|20)\d\d", num)) and bool(YEAR_AFTER.search(after))


def paddy_context(s):
    return bool(PADDY_NAMES.search(s) or PADDY_CTX.search(s))


def find_code(s):
    """First Neev code in the text with no digit next to it, not a year, rupee amount or paddy variety."""
    best = None
    for c in CODES:
        for m in re.finditer(r"(?<!\d)" + c + r"(?!\d)", s):
            before, after = s[:m.start()], s[m.end():]
            if NOT_A_CODE_AFTER.search(after) or NOT_A_CODE_BEFORE.search(before) or _year(c, after):
                continue
            if c == "1401" and paddy_context(s):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), c)
    return best[1] if best else ""


EXTRA_NUM = {re.sub(r"^(PB|PR)-", "", k): k for k in EXTRA if k[0].isdigit() or k[:3] in ("PB-", "PR-")}
EXTRA_NAMES = re.compile(r"(?<![a-z])kent(?![a-z])|(कैंट|केंट)(?=.*(जई|ओट|चारा|oat|jai|chara))|^(कैंट|केंट)\s*(जई|ओट)?$")
PR_SPACED = re.compile(r"(?<![a-z])p\W{0,3}r\W{0,3}(?=\d)|पी\s*आर\s*")  # "p r 126", "p.r.126", "पी आर 126"


def find_extra_code(s):
    """A Neev seed with no bot card yet (catalogue code). PR-114/126 need 'pr'; 1401 alone stays moong."""
    if EXTRA_NAMES.search(s):
        return "KENT"
    if MONEY_RE.search(s):  # "6500 rupees ka nuksan" is money, not okra; price questions route on before this
        return ""
    s = PR_SPACED.sub("pr ", s)
    best = None
    for num, sku in EXTRA_NUM.items():
        rx = (r"(?<![a-z])(pr|पीआर)\W*" if sku.startswith("PR-") else r"(?<!\d)") + num + r"(?!\d)"
        for m in re.finditer(rx, s):
            # "PB-1509", "pusa-1509", "pusa no. 1509" name the code; a bare "-1509" or "/1509" does not
            before = re.sub(r"(pb|pr|पीबी|pusa|पूसा|basmati|बासमती)\s*(no\.?)?\s*-?\s*$", "", s[:m.start()])
            if NOT_A_CODE_AFTER.search(s[m.end():]) or NOT_A_CODE_BEFORE.search(before) or _year(num, s[m.end():]):
                continue
            if sku == "PB-1401" and not paddy_context(s):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), sku)
    return best[1] if best else ""


def extra_reply(sku):
    p = EXTRA[sku]
    lines = ["*नीव सीड्स " + p["title"] + "*", ""] + ["✅ " + u for u in p["usps"]]
    if p.get("link"):
        lines += ["", "पूरी जानकारी:", "🌐 " + p["link"]]
    return "\n".join(lines + ["", DEALER_RATE, "", PIN_LINE_PLAIN])  # one bold: the seed name


FARM_Q_RE = re.compile(r"kitn[ae]\s*(beej|bij|seed|dal|daal)|kitn[ae]\s*(kilo|kg)\s*(\w+\s*)?(beej|bij|seed|bona|dal|boye)|"
                       r"(beej|bij|seed)\s*(dar|rate)|बीज\s*दर|कितना\s*बीज|कितने\s*किलो\s*बीज|कितना\s*(डाल|डले)|"
                       r"(beej|bij|seed)\s*per\s*acre|प्रति\s*एकड़\s*(कितना\s*)?बीज|एकड़\s*में\s*कितना\s*(बीज|डाल)|"
                       r"kab\s*(boye|boe|boyen|bona|bote|lagaye|lagayen|lagana|bijai|buwai)|sowing\s*time|"
                       r"(buwai|buai|bijai|bowai)\s*(ka|ki)\s*(time|samay)|बुवाई\s*कब|बिजाई\s*कब|कब\s*(बोएं|बोये|बोना|लगाएं)")
WHICH_RE = re.compile(r"(konsa|konsi|kaunsa|kaunsi|kon\s*sa|kon\s*si|kaun\s*sa|kaun\s*si|कौन\s*सा|कौनसा|कौन\s*सी|कौनसी)"
                      r"\s*(beej|bij|seed|variety|verity|veraity|kism|किस्म|वैरायटी|वेराइटी|बीज)|"
                      r"(beej|bij|seed|variety|किस्म|वैरायटी|बीज)\s*(konsa|konsi|kaunsa|kaunsi|कौन\s*सा|कौनसा|कौन\s*सी|कौनसी)|"
                      r"sabse\s*(achh?a|achh?i|badhiya|best)\s*(beej|bij|seed|variety)|best\s*(seed|variety)|सबसे\s*अच्छ")


def find_crop(s):
    for crop, rx, codes in CROPS:
        if rx.search(s):
            return crop, codes
    return "", None


def old_flow_for(s):
    for w, name in OLD_FLOW_WORDS.items():
        if w in s:
            return name
    return ""


STATES = re.compile(r"(?<![a-z])(haryana|punjab|rajasthan|madhya\s*pradesh|uttar\s*pradesh|bihar|gujarat|"
                    r"maharashtra|uttarakhand|himachal|delhi|mp|up|hr)(?![a-z])|हरियाणा|पंजाब|राजस्थान|मध्य\s*प्रदेश|"
                    r"उत्तर\s*प्रदेश|बिहार|गुजरात|महाराष्ट्र|उत्तराखंड|ਪੰਜਾਬ|ਹਰਿਆਣਾ")
PLACE_STOP = {"holi", "kya", "sir", "sar", "matlab", "chahiye", "chahiy", "chaiye", "hli", "prass", "paras", "bhai",
              "bhaiya", "kisan", "beej", "seed", "seeds", "neev", "rate", "kab", "kaise", "kitna", "accha", "sahi",
              "batao", "bataye", "ji", "hello", "kaun", "kon", "mera", "meri", "mujhe", "hum", "aap", "gaon", "gav",
              "zila", "jila", "tehsil", "village", "district", "क्या", "सर", "भाई", "जी", "गांव", "जिला", "तहसील"}
_places = None


def _place_keys():
    """Exact district and post-office names (footprint states), from places.py. Empty if no data."""
    global _places
    if _places is None:
        try:
            import places
            d = places._load()
            _places = (set(d["districts"]) | set(d["offices"]), places._key)
        except Exception:  # pragma: no cover  (no place data)
            _places = (set(), lambda t: t)
    return _places


def looks_like_place(s):
    """Whole message (minus state words, 'me', 'zila' etc.) is an exact town/district name.
    Exact only: the fuzzy resolver turns 'gehu' and 'rate' into Barmer."""
    keys, key = _place_keys()
    if not keys or re.search(r"\d", s):
        return False
    words = [w for w in re.findall(r"[a-z" + DEV + r"]+", STATES.sub(" ", s)) if w not in
             ("me", "mein", "se", "में", "से", "ka", "ki", "ke", "जिला", "zila", "jila", "dist", "tehsil", "तहसील")]
    if not words or len(words) > 3 or words[0] in PLACE_STOP:
        return False
    if STATES.search(s) and not words:
        return True
    for n in (len(words), 1):  # whole remainder, else first word ("gohana sonipat")
        cand = key(" ".join(words[:n]))
        if len(cand) >= 4 and cand not in PLACE_STOP and cand in keys:
            return True
    return False


def month_now():
    return datetime.datetime.now(_IST).month


def forage_codes(month):
    return [r["code"] for r in MENU[month] if r["category"] == "Forage Crop"]


def season_codes(month):
    rows = [r for r in MENU[month] if r.get("in_season")] or MENU[month][:3]
    return [r["code"] for r in rows][:3]


def product_lines(codes):
    out = []
    for c in codes:
        if c in EXTRA:
            out.append("• " + EXTRA[c]["title"] + (": " + EXTRA[c]["usps"][0] if EXTRA[c]["usps"] else ""))
            continue
        p = PRODUCTS[c]
        line = PITCH.get(c) or p["feature"]
        out.append("• " + p["title"] + (": " + line if line else ""))
    return "\n".join(out)


def variety_reply(crop, codes):
    oblique = {"बाजरा": "बाजरे", "चारा": "चारे", "खीरा": "खीरे"}.get(crop, crop)  # बाजरे में, not बाजरा में
    return (oblique + " में नीव सीड्स के ये बीज हैं जी:\n\n" + product_lines(codes) + "\n\n"
            "👉 जिस बीज की पूरी जानकारी चाहिए *उसका कोड* लिखें, जैसे " + codes[0] + "\n"
            "👉 या पास के डीलर के लिए अपना पिनकोड या कस्बे का नाम लिखकर भेजें, जैसे 125001 या हिसार")


def season_reply(month):
    codes = season_codes(month)
    return (MONTH_HI[month] + " में लगाने के लिए नीव सीड्स के खास बीज:\n\n" + product_lines(codes) + "\n\n"
            "👉 जिस बीज की पूरी जानकारी चाहिए *उसका कोड* लिखें, जैसे " + codes[0] + "\n"
            "👉 पास के डीलर के लिए अपना पिनकोड या कस्बे का नाम लिखकर भेजें, जैसे 125001 या हिसार")


def _out(intent, reply="", nxt="none", code="", crop="", pin="", buttons=None):
    return {"intent": intent, "reply_hi": reply, "next": nxt, "product_code": code, "crop": crop,
            "pincode": pin, "buttons": buttons or [], "old_flow": ""}


def _info(sku, crop=""):
    crop = crop or ("धान" if sku[:3] in ("PB-", "PR-") else "")
    out = _out("product_info", extra_reply(sku), "ask_pincode", crop=crop)
    out["info_code"] = sku
    return out


def route(msg, stage="", month=None, **_):
    s = norm(msg)
    month = month or month_now()
    pending = stage in ("pincode_pending", "pin_pending")
    out = _route(s, pending, month)
    out["old_flow"] = old_flow_for(s) if out["next"] != "none" else ""
    return out


def _route(s, pending, month):
    bare = SPACE_JUNK.sub(" ", s).strip()
    if AUTO_REPLY.search(s):
        return _out("auto_reply")
    if s.startswith("http") and ("botspace-uploads" in s or re.search(r"\.(jpe?g|png|mp4|ogg|opus|pdf|webp)", s)):
        return _out("media", MEDIA, "ask_pincode")
    if COMPLAINT_RE.search(s):
        return _out("complaint", COMPLAINT, "care", code=find_code(s), pin=find_pincode(s))
    if JOB.search(s) and "jobner" not in s:
        return _out("job", CAREERS, "careers")
    if TRADE_RE.search(s) and not ASKS_WHO_SELLS.search(s) and not find_pincode(s):
        return _out("dealership", TRADE, "trade")
    if ORDER_RE.search(s):
        return _out("order_delivery", ORDER, "care", code=find_code(s), pin=find_pincode(s))
    pin, code = find_pincode(s), find_code(s)
    if pin:
        return _out("pincode", "", "dealers", code=code, pin=pin)
    if re.fullmatch(r"\D{0,20}(?<!\d)(\d{5}|\d{7})(?!\d)\D{0,20}", s) and not code:
        return _out("pincode_wrong", PIN_WRONG, "ask_pincode")
    price = bool(PRICE_KW.search(s)) and not PRICE_TRAP.search(s)
    where = bool(WHERE.search(s) or ASKS_WHO_SELLS.search(s)) and "pata nahi" not in s and "पता नहीं" not in s
    extra = "" if code else find_extra_code(s)
    if extra and not (price or where or CALL_RE.search(s) or QUALITY_KW.search(s)):
        return _info(extra)
    if code:
        if price:
            return _out("price", PRICE_AT_PIN if pending else PRICE + "\n" + PIN_LINE, "ask_pincode", code=code)
        if where:
            return _out("where_to_buy", PIN_WHY + "\n" + PIN_LINE, "ask_pincode", code=code)
        if QUALITY_KW.search(s):
            return _out("seed_quality", QUALITY + "\n" + PIN_SHORT, "ask_pincode", code=code)
        return _out("product", "", "product_card", code=code)
    if price:
        return _out("price", PRICE_AT_PIN if pending else PRICE + "\n" + PIN_LINE, "ask_pincode")
    if where:
        return _out("where_to_buy", PIN_WHY + "\n" + PIN_LINE, "ask_pincode")
    if QUALITY_KW.search(s):
        return _out("seed_quality", QUALITY + "\n" + PIN_SHORT, "ask_pincode")
    if CALL_RE.search(s):
        return _out("call_request", CALL, "ask_pincode")
    crop, codes = find_crop(s)
    if not crop and CROP_OTHER_RE.search(s):  # "aloo kab boye", "tamatar ka kaunsa beej": say it plainly
        return _out("crop_other", CROP_OTHER, "crop_menu")
    if SEASON_RE.search(s):
        return _out("season", season_reply(month), "ask_pincode")
    if crop:
        if codes == "forage":
            codes = forage_codes(month) or ["3808"]
        if len(codes) == 1:
            if codes[0] in EXTRA:
                return _info(codes[0], crop)
            return _out("crop", "", "product_card", code=codes[0], crop=crop)
        return _out("crop", variety_reply(crop, codes), "variety_list", crop=crop)
    if FARM_Q_RE.search(s):
        return _out("farm_question", FARM_Q, "crop_menu")
    if WHICH_RE.search(s):  # "which seed is best?" with no crop we can read: ask the crop
        return _out("question", QUESTION, "crop_menu")
    if CROP_OTHER_RE.search(s):
        return _out("crop_other", CROP_OTHER, "crop_menu")
    if QUESTION_KW.search(s):
        return _out("question", OK_AT_PIN if pending else QUESTION, "ask_pincode" if pending else "crop_menu")
    if bare and GREETING_RE.fullmatch(re.sub(r"\s*(sir|ji|sar|जी|सर)$", "", bare)):
        return _out("greeting", OK_AT_PIN if pending else WELCOME, "ask_pincode" if pending else "crop_menu")
    if (bare and OK_RE.fullmatch(re.sub(r"\s+(sir|ji|sar|जी|सर)$", "", bare))) or (s and not bare and re.fullmatch(r"[👍🙏👌✌️👏\s]+", s)):
        return _out("ok", OK_AT_PIN if pending else THANKS, "ask_pincode" if pending else "none")
    if not pending and looks_like_place(s):
        return _out("place", PIN_WHY + "\n" + PIN_LINE, "place_lookup")
    if pending and QTY_RE.search(s):
        return _out("quantity", OK_AT_PIN, "ask_pincode")
    if pending and re.search(r"[a-z" + DEV + r"]{3,}", s):
        return _out("place_or_name", PIN_REMIND, "place_lookup")
    if pending:
        return _out("unclear", OK_AT_PIN, "ask_pincode")
    return _out("unclear", WELCOME + "\n" + CROP_ASK, "crop_menu")


SAMPLE_MESSAGES = ["hi", "ok", "rate kya hai", "gehu", "sarso", "dhan", "chara", "abhi kaun sa beej lagayein",
                   "beej nahi uga", "job chahiye", "dealership chahiye", "courier se bhej do", "call karo",
                   "kaha milega", "asli hai kya", "aloo", "paidavar kitni hai", "12500", "kuch bhi",
                   "https://botspace-uploads.s3.eu-west-1.amazonaws.com/x.jpg", "नीव 4355 का क्या रेट है?"]


def _reply_keys():
    """Exact router reply text -> Sheet key R_<CONSTANT> (only whole constants map)."""
    return {v: "R_" + k for k, v in globals().items()
            if k.isupper() and isinstance(v, str) and k != "DEV" and len(v) > 8}


def sheet_reply(reply_hi, lang):
    """The Sheet's text for this reply in the farmer's language; falls back to the Hindi constant."""
    import neev_content
    from neev_v3 import DEFAULT_MSG
    key = _reply_keys().get(reply_hi)
    if not key:
        return reply_hi
    lang = lang if lang in neev_content.LANGS else "hi"
    # The Sheet keeps a router reply under the bot-message key when both share the same Hindi text.
    keys = [key] + [k for k, v in DEFAULT_MSG.items() if not k.startswith("R_") and v == reply_hi]
    for k in keys:
        t = neev_content.STORE.text(k, lang)
        if t:
            return t
    return reply_hi


def make_blueprint():
    bp = Blueprint("neev_router", __name__)

    @bp.get("/v2/route")
    def v2_route():
        m = request.args.get("m", "")
        month = request.args.get("month", type=int)
        out = route(m, stage=request.args.get("stage", ""), month=month if month in MENU else None)
        out["reply"] = sheet_reply(out.get("reply_hi", ""), request.args.get("lang", "hi"))
        out["ok"] = True
        return jsonify(out)

    return bp
