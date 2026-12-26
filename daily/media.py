"""Animal and story photos: Pixabay first (free license, preferred), then Wikimedia Commons
(CC0 / public domain / CC BY / CC BY-SA only, credited). Photos are downloaded and become the site's own
files (no outside links or remote images on the page). Never a snake: tags and titles are checked."""
import io
import json
import os
import random
import urllib.parse

from .util import http, http_json, IMG
from . import safety

BAD_TAGS = ["people", "person", "woman", "man", "girl", "boy", "child", "children", "kid", "baby girl", "baby boy",
            "face", "portrait", "text", "logo", "dead", "blood", "hunt", "hunting", "meat", "cage", "spider"]


def pixabay_key():
    for name in ("PIXABAY_API_KEY", "PEXELS_API_KEY"):
        v = os.environ.get(name, "").strip()
        if v and "-" in v:  # Pixabay keys look like 12345678-abcdef...
            return v
    return ""


def _save(raw, name, max_w=1000):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(raw))
    im = ImageOps.exif_transpose(im).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    IMG.mkdir(parents=True, exist_ok=True)
    im.save(IMG / name, quality=80, optimize=True, progressive=True)
    return im.width, im.height


def pixabay(query, used, log):
    k = pixabay_key()
    if not k:
        return None
    q = urllib.parse.urlencode({"key": k, "q": query[:90], "image_type": "photo", "safesearch": "true",
                                "per_page": 30, "min_width": 900, "orientation": "horizontal"})
    try:
        j = http_json("https://pixabay.com/api/?" + q, timeout=30)
    except Exception as e:
        log(f"pixabay '{query}' failed: {str(e)[:80]}")
        return None
    hits = j.get("hits", [])
    random.shuffle(hits)
    hits.sort(key=lambda h: -min(h.get("likes", 0), 300))
    for h in hits[:20]:
        pid = f"pixabay:{h['id']}"
        tags = (h.get("tags") or "").lower()
        if pid in used or safety.has_snake(tags) or any(b in tags.split(", ") for b in BAD_TAGS):
            continue
        url = h.get("largeImageURL") or h.get("webformatURL")
        try:
            raw = http(url, timeout=60)
        except Exception:
            continue
        return {"raw": raw, "id": pid, "alt_hint": tags, "credit": f"Photo: {h.get('user', 'Pixabay')} / Pixabay"}
    return None


def wikimedia(query, used, log):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                                "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": 15, "prop": "imageinfo",
                                "iiprop": "url|extmetadata|size", "iiurlwidth": 1000})
    try:
        j = http_json("https://commons.wikimedia.org/w/api.php?" + q, timeout=30)
    except Exception as e:
        log(f"wikimedia '{query}' failed: {str(e)[:80]}")
        return None
    pages = list((j.get("query") or {}).get("pages", {}).values())
    pages.sort(key=lambda p: p.get("index", 99))
    why = []
    for p in pages:
        title = p.get("title", "")
        if safety.has_snake(title) or f"commons:{title}" in used:
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = (md.get("LicenseShortName", {}).get("value") or "")
        if not any(x in lic.lower() for x in ("cc0", "public domain", "cc by 4", "cc by 3", "cc by 2", "cc by-sa", "pd", "cc-by")):
            why.append("license " + lic[:20]); continue
        if "nc" in lic.lower().split("-") or "nd" in lic.lower().split("-"):
            continue
        if ii.get("width", 0) < 600:
            why.append("small"); continue
        artist = safety.re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value") or "unknown")[:60].strip()
        try:
            raw = http(ii.get("thumburl") or ii["url"], timeout=60)
        except Exception:
            continue
        return {"raw": raw, "id": f"commons:{title}", "alt_hint": title,
                "credit": f"Photo: {artist}, {lic}, Wikimedia Commons"}
    log(f"wikimedia '{query}': {len(pages)} results, none usable {why[:5]}")
    return None


def get_photo(query, name, used, log):
    """Returns {file, w, h, credit, id} or None. `name` is the file name to save under site/img/."""
    words = query.split()
    tries = [(pixabay, query), (pixabay, " ".join(words[:2])), (wikimedia, query), (wikimedia, " ".join(words[:2]))]
    seen = set()
    for fn, q in tries:
        if not q or (fn, q) in seen:
            continue
        seen.add((fn, q))
        r = fn(q, used, log)
        if r:
            try:
                w, h = _save(r["raw"], name)
            except Exception as e:
                log(f"photo save failed: {str(e)[:80]}")
                continue
            used.add(r["id"])
            return {"file": f"img/{name}", "w": w, "h": h, "credit": r["credit"], "id": r["id"]}
    log(f"no photo for '{query}'")
    return None
