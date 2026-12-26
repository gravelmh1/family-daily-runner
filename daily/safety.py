"""House rules that no day may break (family rules):
- NO SNAKES ever (a family member strongly dislikes them): no word, emoji, photo or fact.
- No K-pop anywhere.
- No outside links on the page (the kid's iPad asks permission for every outside site).
- Nothing scary or violent."""
import re

SNAKE_WORDS = [
    "snake", "snakes", "serpent", "serpents", "cobra", "cobras", "viper", "vipers", "rattlesnake", "rattlesnakes",
    "python", "pythons", "boa", "boas", "anaconda", "anacondas", "mamba", "mambas", "adder", "adders", "asp",
    "garter snake", "copperhead", "cottonmouth", "king cobra", "sidewinder", "taipan", "krait", "constrictor",
    "slither", "slithering", "slithers", "reptile house",
    "뱀", "구렁이", "독사", "코브라", "비단뱀", "살모사", "방울뱀", "아나콘다",
]
SNAKE_EMOJI = ["\U0001F40D"]  # 🐍
KPOP_WORDS = ["k-pop", "kpop", "케이팝", "k pop", "idol group", "blackpink", "newjeans", "illit", "aespa",
              "stray kids", "le sserafim"]
SCARY_WORDS = ["killed", "kill", "killing", "dead body", "murder", "shooting", "gun", "guns", "war", "wars", "bomb", "bombs",
               "attack", "attacked", "blood", "bloody", "died", "death toll", "terror", "terrorist", "kidnap", "kidnapped", "abuse", "deadly",
               "semen", "sperm", "sex", "sexual", "genital", "genitals", "mating", "drug", "drugs", "alcohol", "poison", "poisonous", "venom", "venomous"]
_scary_re = re.compile(r"(?<![a-z])(" + "|".join(re.escape(w) for w in SCARY_WORDS) + r")(?![a-z])", re.I)

_snake_re = re.compile(r"(?<![a-z])(" + "|".join(re.escape(w) for w in SNAKE_WORDS) + r")(?![a-z])", re.I)


def has_snake(text):
    t = text or ""
    if any(e in t for e in SNAKE_EMOJI):
        return True
    return bool(_snake_re.search(t))


def has_kpop(text):
    t = (text or "").lower()
    return any(w in t for w in KPOP_WORDS)


# K-pop news is in again (asked for, 12/24), but only happy news: no dating, rumors, fights, health or legal trouble.
GOSSIP_WORDS = ["dating", "dated", "breakup", "broke up", "divorce", "married", "wedding", "pregnant", "rumor", "rumors",
                "scandal", "controversy", "controversial", "lawsuit", "sued", "court", "police", "arrest", "arrested", "dui",
                "hiatus", "health", "hospital", "hospitalized", "injury", "injured", "surgery", "passed away", "funeral",
                "military", "enlist", "enlistment", "contract dispute", "terminate", "leaves group", "departure", "bullying",
                "apology", "apologizes", "apologises", "malicious", "hate comments", "plastic surgery", "diet", "weight",
                "bikini", "sexy", "racy", "19+", "explicit", "smoking", "drunk", "gambling", "investigation",
                # no money talk either (12/24)
                "revenue", "profit", "profits", "earnings", "salary", "income", "net worth", "stock", "stocks", "shares",
                "debt", "settlement", "royalties", "lawsuit", "billion won", "million won",
                "price", "prices", "ticket prices", "sales figures", "valuation", "investor", "investors", "rich"]
_gossip_re = re.compile(r"(?<![a-z])(" + "|".join(re.escape(w) for w in GOSSIP_WORDS) + r")(?![a-z])", re.I)


def has_gossip(text):
    return bool(_gossip_re.search(text or ""))


def has_scary(text):
    return bool(_scary_re.search(text or ""))


def bad_reason(text):
    if has_snake(text):
        return "snake"
    if has_scary(text):
        return "scary"
    return ""


def check_page(html):
    """Final gate on the whole page. Returns a list of problems (empty = OK)."""
    probs = []
    if has_snake(html):
        m = _snake_re.search(html)
        probs.append("snake word on page: " + (m.group(0) if m else "emoji"))
    if re.search(r'href="https?:', html, re.I):
        probs.append("outside link on page")
    if "<script" in html.lower():
        probs.append("script on page")
    return probs
