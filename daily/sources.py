"""Where the day's facts come from. Gemini writes ONLY from what these functions return
(free Gemini has no web search), so every fact on the page traces back to a source read today."""
import datetime as dt
import email.utils
import json
import random
import re
import urllib.parse
import xml.etree.ElementTree as ET

from .util import http, http_json, clean_text, now_pt
from . import safety

# Kid-friendly science and good-news feeds (RSS/Atom). Animal stories are preferred (lots of animals).
FEEDS = [
    ("Science News Explores", "science", "https://www.snexplores.org/feed"),
    ("ScienceDaily (animals)", "science", "https://www.sciencedaily.com/rss/plants_animals.xml"),
    ("ScienceDaily (space)", "science", "https://www.sciencedaily.com/rss/space_time.xml"),
    ("NASA", "science", "https://www.nasa.gov/feed/"),
    ("ScienceDaily (top science)", "science", "https://www.sciencedaily.com/rss/top/science.xml"),
    ("ScienceDaily (strange & offbeat)", "science", "https://www.sciencedaily.com/rss/strange_offbeat.xml"),
    ("Good News Network (animals)", "good", "https://www.goodnewsnetwork.org/category/news/animals/feed/"),
    ("Good News Network", "good", "https://www.goodnewsnetwork.org/feed/"),
    ("Good News Network (science)", "good", "https://www.goodnewsnetwork.org/category/news/science/feed/"),
]

# K-pop news (text only, no photos). Only happy news passes the filter. Girl-group news is put first.
GIRL_GROUPS = ["aespa", "ive", "newjeans", "le sserafim", "lesserafim", "illit", "babymonster", "twice", "blackpink",
               "itzy", "nmixx", "kiss of life", "i-dle", "(g)i-dle", "gidle", "red velvet", "fromis_9", "stayc", "kep1er",
               "triples", "hearts2hearts", "meovv", "izna", "katseye", "qwer", "unis", "badvillain", "say my name",
               "girl group", "girls' generation", "mamamoo", "oh my girl", "viviz", "billlie", "purple kiss", "weeekly",
               "woo!ah!", "cignature", "lightsum", "loossemble", "artms", "rescene", "kiiikiii", "aria", "fifty fifty"]


def _is_girl_group(text):
    t = " " + (text or "").lower() + " "
    return any((" " + g + " ") in t or (" " + g + "'") in t or (" " + g + ",") in t or (" " + g + ".") in t
               for g in GIRL_GROUPS)
KPOP_FEEDS = [("Soompi", "kpop", "https://www.soompi.com/feed")]

ANIMAL_HINTS = ["animal", "bird", "fish", "whale", "dolphin", "elephant", "panda", "bear", "dog", "cat", "otter", "owl",
                "penguin", "turtle", "frog", "bee", "butterfly", "monkey", "ape", "gorilla", "chimp", "fox", "wolf", "deer",
                "koala", "kangaroo", "shark", "seal", "octopus", "insect", "puppy", "kitten", "zoo", "wildlife", "species",
                "rabbit", "horse", "cow", "goat", "sheep", "parrot", "bat", "lion", "tiger", "giraffe", "zebra", "hippo",
                "rhino", "squirrel", "hedgehog", "sloth", "capybara", "beaver", "crab", "coral", "jellyfish", "ant"]

# Animal of the Day / Gallery pool: cute, kid-safe, never a snake. Wikipedia page titles.
ANIMALS = [
    "Giant panda", "Red panda", "Sea otter", "Capybara", "Koala", "Emperor penguin", "African bush elephant", "Giraffe",
    "Snowy owl", "Fennec fox", "Red fox", "Arctic fox", "Quokka", "Hedgehog", "Sloth", "Bottlenose dolphin",
    "Humpback whale", "Polar bear", "Kangaroo", "Meerkat", "Raccoon", "Beaver", "Alpaca", "Llama", "Hippopotamus",
    "Zebra", "Cheetah", "Snow leopard", "Orangutan", "Gorilla", "Chimpanzee", "Ring-tailed lemur", "Flamingo",
    "Toucan", "Puffin", "Hummingbird", "Monarch butterfly", "Honey bee", "Ladybird", "Axolotl", "Sea turtle",
    "Manatee", "Harbor seal", "Walrus", "Narwhal", "Beluga whale", "Octopus", "Seahorse", "Clownfish",
    "Golden retriever", "Corgi", "Rabbit", "Guinea pig", "Hamster", "Chinchilla", "Pygmy goat", "Miniature horse",
    "Highland cattle", "Red-eyed tree frog", "Chameleon", "Tortoise", "Wombat", "Platypus", "Pangolin", "Okapi",
    "Tapir", "Bison", "Moose", "Reindeer", "Squirrel", "Chipmunk", "Barn owl", "Peafowl", "Mandarin duck",
    "Koi", "Jellyfish", "Starfish", "Hermit crab", "Arctic hare", "Ermine", "Pika", "Gibbon", "Bactrian camel",
]


def _date(s):
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except Exception:
        pass
    try:
        return dt.datetime.fromisoformat((s or "").replace("Z", "+00:00"))
    except Exception:
        return None


def read_feed(name, kind, url, days=7):
    raw = http(url, timeout=30)
    root = ET.fromstring(raw)
    out = []
    ns = {"a": "http://www.w3.org/2005/Atom", "c": "http://purl.org/rss/1.0/modules/content/"}
    items = root.findall(".//item") or root.findall(".//a:entry", ns)
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    for it in items:
        title = clean_text(it.findtext("title") or it.findtext("a:title", namespaces=ns) or "")
        link = it.findtext("link") or ""
        if not link:
            le = it.find("a:link", ns)
            link = le.get("href") if le is not None else ""
        d = _date(it.findtext("pubDate") or it.findtext("a:updated", namespaces=ns) or it.findtext("a:published", namespaces=ns) or "")
        if d and d < since:
            continue
        body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or it.findtext("a:summary", namespaces=ns) or ""
        text = clean_text(body)
        if not title:
            continue
        out.append({"source": name, "kind": kind, "title": title, "link": link.strip(),
                    "date": d.astimezone(dt.timezone.utc).date().isoformat() if d else "", "text": text[:3000]})
    return out


def is_animal(it):
    t = (it["title"] + " " + it["text"][:600]).lower()
    return any(re.search(r"(?<![a-z])" + h + r"s?(?![a-z])", t) for h in ANIMAL_HINTS)


def gather_news(used_links, log):
    items = []
    for name, kind, url in FEEDS:
        try:
            got = read_feed(name, kind, url)
            log(f"feed {name}: {len(got)} recent items")
            items += got
        except Exception as e:
            log(f"feed {name} failed: {str(e)[:100]}")
    seen = set()
    keep = []
    for it in items:
        key = it["title"].lower()
        if key in seen or it["link"] in used_links:
            continue
        seen.add(key)
        why = safety.bad_reason(it["title"] + " " + it["text"])
        if why:
            continue
        it["animal"] = is_animal(it)
        keep.append(it)
    # Fill in more text from the article page when the feed only gives a teaser
    for it in keep[:30]:
        if len(it["text"]) < 900 and it["link"].startswith("http"):
            try:
                page = http(it["link"], timeout=25).decode("utf-8", "ignore")
                m = re.search(r"(?is)<article[^>]*>(.*?)</article>", page)
                txt = clean_text(m.group(1) if m else page)
                if len(txt) > len(it["text"]):
                    it["text"] = txt[:3000]
            except Exception:
                pass
    # animals first, then newest
    keep.sort(key=lambda x: (not x["animal"], x["date"]), reverse=False)
    keep.sort(key=lambda x: x["date"], reverse=True)
    sci = [x for x in keep if x["kind"] == "science"][:18]
    good = [x for x in keep if x["kind"] == "good"][:10]
    return sci, good


def wiki_summary(title):
    t = urllib.parse.quote(title.replace(" ", "_"))
    j = http_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{t}", timeout=25)
    text = j.get("extract", "")
    try:  # a bit more than the summary: the first few paragraphs
        q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "exchars": 2500,
                                    "titles": j.get("title", title), "format": "json", "redirects": 1})
        jj = http_json("https://en.wikipedia.org/w/api.php?" + q, timeout=25)
        pages = jj.get("query", {}).get("pages", {})
        for p in pages.values():
            if len(p.get("extract", "")) > len(text):
                text = p["extract"]
    except Exception:
        pass
    return {"title": j.get("title", title), "text": re.sub(r"\s+", " ", text)[:2500]}


def pick_animals(recent, n, log, avoid=()):
    pool = [a for a in ANIMALS if a not in recent and a not in avoid]
    if len(pool) < n:
        pool = [a for a in ANIMALS if a not in avoid]
    random.shuffle(pool)
    out = []
    for a in pool:
        if len(out) >= n:
            break
        try:
            s = wiki_summary(a)
            if safety.has_snake(s["title"]):
                continue
            s["name"] = a
            out.append(s)
        except Exception as e:
            log(f"wikipedia {a} failed: {str(e)[:80]}")
    return out


def town_events(log):
    """Local library/city events (feeds from config.json). Only events with a clear date are kept; the section is
    skipped when nothing can be confirmed (spec: leave out anything you can't confirm)."""
    from .util import cfg
    out = []
    feeds = [(f.get("name", "Town calendar"), f["url"]) for f in cfg().get("town_feeds", []) if f.get("url")]
    for name, url in feeds:
        try:
            got = read_feed(name, "town", url, days=30)
            for it in got[:15]:
                out.append({"source": name, "title": it["title"], "text": it["text"][:600], "link": it["link"]})
            log(f"town feed: {len(got)} items")
        except Exception as e:
            log(f"town feed failed: {str(e)[:100]}")
    return out


def gather_kpop(used_links, log, n=10):
    """Happy K-pop news (new songs, concerts, awards, records). Text only; photos never used."""
    from . import safety
    out = []
    for name, kind, url in KPOP_FEEDS:
        try:
            items = read_feed(name, kind, url, days=7)
        except Exception as e:
            log(f"{name} feed failed: {str(e)[:80]}")
            continue
        for it in items:
            blob = it["title"] + " " + it["text"]
            if it["link"] in used_links or safety.bad_reason(blob) or safety.has_gossip(blob):
                continue
            it["girl_group"] = _is_girl_group(it["title"] + " " + it["text"][:600])
            out.append(it)
    out.sort(key=lambda x: not x["girl_group"])
    log(f"k-pop: {len(out)} happy stories, {sum(x['girl_group'] for x in out)} about girl groups")
    return out[:n]
