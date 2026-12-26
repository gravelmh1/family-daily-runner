"""Small shared helpers: dates in Pacific time, HTTP with a polite User-Agent, state file."""
import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from zoneinfo import ZoneInfo

CODE = Path(__file__).resolve().parent.parent
# DATA_DIR: where site/, library/ and state.json live (the private repo when the code runs from a public runner)
ROOT = Path(os.environ["DATA_DIR"]).resolve() if os.environ.get("DATA_DIR") else CODE
SITE = ROOT / "site"
IMG = SITE / "img"
LIB = ROOT / "library" / "photos"
STATE = ROOT / "state.json"
PT = ZoneInfo("America/Los_Angeles")
UA = "FamilyDailyBot/1.0 (private family newsletter; noncommercial)"

# Personal details (names, town) live in config.json in the private data repo, never in this code.
_CFG_DEFAULT = {"paper": "Family Daily", "kid": "our reader", "kid_born": "", "town": "", "dateline": "",
                "kid_pet": "Kapi", "town_feeds": []}


def cfg():
    p = ROOT / "config.json"
    c = dict(_CFG_DEFAULT)
    if p.exists():
        c.update(json.loads(p.read_text()))
    return c


def personal(text):
    """Fill {PAPER}/{KID}/{TOWN}/{DATELINE}/{BORN} placeholders from config.json."""
    c = cfg()
    for k, v in {"PAPER": c["paper"], "KID": c["kid"], "TOWN": c["town"] or "our town", "DATELINE": c["dateline"],
                 "BORN": f"born {c['kid_born']}, " if c.get("kid_born") else ""}.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def now_pt():
    return dt.datetime.now(PT)


def today_pt():
    d = os.environ.get("FORCE_DATE", "").strip()
    return dt.date.fromisoformat(d) if d else now_pt().date()


def http(url, data=None, headers=None, timeout=40, method=None, retries=2):
    h = {"User-Agent": UA}
    h.update(headers or {})
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=h, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504) and i < retries:
                time.sleep(15 * (i + 1))
                continue
            raise
        except Exception as e:  # network hiccup
            last = e
            if i < retries:
                time.sleep(5)
                continue
            raise
    raise last


def http_json(url, **kw):
    return json.loads(http(url, **kw))


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


def clean_text(html):
    import html as H
    t = re.sub(r"(?is)<(script|style|noscript|figure|figcaption|nav|header|footer|aside)[^>]*>.*?</\1>", " ", html or "")
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = H.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def esc(s):
    import html as H
    return H.escape(str(s or ""), quote=True)
