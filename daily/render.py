"""Builds the page in the same newspaper design as the Claude-made issues (plain HTML + CSS, no script,
no outside links, system font, light/dark)."""
import random
from pathlib import Path

from .util import esc

CSS = (Path(__file__).parent / "style.css").read_text()

DENVA = ["a02", "a05", "a12", "a16", "a17", "a19", "a20", "a22", "a23", "w00"]
TINA = ["t_cool", "t_dance", "t_fight", "t_hi", "t_icecream", "t_music", "t_read", "t_snow", "t_thanks", "t_thumb"]
KAPI = ["k_cheer", "k_cool", "k_hi", "k_love", "k_music", "k_party", "k_rainbow", "k_read", "k_snow", "k_star", "k_sun"]
ALT = {"a": "Red Denva the red panda", "w": "Red Denva the red panda", "t": "Tina the mint dinosaur", "k": "Kapi the capybara"}


class Stickers:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.pools = {"a": self.r.sample(DENVA, len(DENVA)), "t": self.r.sample(TINA, len(TINA)), "k": self.r.sample(KAPI, len(KAPI))}

    def get(self, who):
        p = self.pools[who]
        n = p.pop(0)
        p.append(n)
        return f'<img src="img/{n}.png" alt="{ALT[n[0]]}">'


def _facts(facts):
    if not facts:
        return ""
    lis = []
    for f in facts[:4]:
        if isinstance(f, (list, tuple)) and len(f) >= 2:
            lis.append(f"<li><b>{esc(f[0])}:</b> {esc(f[1])}</li>")
        elif f:
            lis.append(f"<li>{esc(f)}</li>")
    return f'<ul class="facts">{"".join(lis)}</ul>'


def _pic(photo, emoji="", alt=""):
    if photo:
        return (f'<img class="pic photo" src="{photo["file"]}" alt="{esc(alt)}" width="{photo["w"]}" height="{photo["h"]}" loading="lazy">'
                f'<p class="credit">{esc(photo["credit"])}</p>')
    return f'<div class="pic emo" aria-hidden="true">{esc(emoji or "🌟")}</div>'


def _ko(text, card_bg=False):
    if not text:
        return ""
    st = ' style="background:var(--card);color:var(--ink)"' if card_bg else ""
    return f'<div class="ko"{st} lang="ko"><b>엄마 아빠:</b> {esc(text)}</div>'


TOTOP = '<a class="totop" href="#top">↑ Back to front page</a>'


def _head(kicker, title, bubble, who, st, sticker_who):
    k = f'<div class="kicker">{esc(kicker)}</div>' if kicker else ""
    return (f'<div class="head"><div>{k}<h2>{esc(title)}</h2>'
            f'<div class="bub">"{esc(bubble)}"<small>{who}</small></div></div>{st.get(sticker_who)}</div>')


def card(c, photo, tag_bg=None):
    tag = f'<span class="tag"{f" style=background:{tag_bg}" if tag_bg else ""}>{esc(c.get("tag"))}</span>' if c.get("tag") else ""
    return (f'<div class="card has-pic">{_pic(photo, c.get("emoji"), c.get("title"))}{tag}'
            f'<h3>{esc(c.get("title"))}</h3><p>{esc(c.get("text"))}</p>{_facts(c.get("facts"))}</div>')


def page(c, fam, pics, issue, date, sources_line, seed):
    from .util import cfg
    CFG = cfg()
    st = Stickers(seed)
    dow, dmy = date.strftime("%A"), f"{date:%B} {date.day}, {date.year}"
    has = {k: bool(v) for k, v in {
        "photos": fam.get("photos") or fam.get("videos"),
        "animal": c.get("animal"),
        "science": (c.get("science") or {}).get("cards"),
        "good": (c.get("good") or {}).get("cards"),
        "kpop": (c.get("kpop") or {}).get("cards"),
        "zoo": (c.get("gallery") or {}).get("items"),
        "fun": c.get("fun"),
        "town": (c.get("town") or {}).get("events"),
    }.items()}
    nav = [("photos", "Photos"), ("news", "News"), ("kpop", "K-pop"), ("animal", "Animal"), ("science", "Science"),
           ("good", "Good News"), ("zoo", "Gallery"), ("fun", "Fun"), ("town", "Town")]
    navh = "".join(f'<a href="#{i}">{t}</a>' for i, t in nav if i == "news" or has.get(i))
    out = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive">
<meta name="referrer" content="no-referrer">
<title>{esc(CFG['paper'])}</title>
<link rel="apple-touch-icon" href="img/k_hi.png">
<style>
{CSS}
</style>
</head>
<body>
<header class="front mastonly" id="top"><div class="in"><div class="mast">
<div class="mast-top"><span>Issue #{issue}</span><span>{esc(CFG['dateline'])}</span></div>
<h1 class="paper">{esc(CFG['paper'])}</h1>
<div class="dateline"><span class="dow">{dow}</span><span class="dmy">{dmy}</span></div>
<div class="mast-sub">{esc(c.get("greeting"))}</div>
<nav class="sections" aria-label="Sections">{navh}</nav>
</div></div></header>
"""]
    # Family photos (main feature at the top)
    if has["photos"]:
        lb = fam["mode"] == "lookback"
        kicker = "Look back · Family" if lb else "Top story · Family"
        title = "From our photo box 📸" if lb else "Yesterday's family photos 📸"
        bubble = c.get("photos_bubble") or ("No new photos today, so I dug into the photo box!" if lb else "Look who's in the news today!")
        if lb:
            bubble = "No new photos today, so I dug into the photo box. Look what I found!"
        pol = "".join(
            f'<input type="checkbox" class="zt" id="z{i}"><div><label class="zoom" for="z{i}"><img src="{p["file"]}" alt="Family photo {i}" '
            f'width="{p["w"]}" height="{p["h"]}" loading="lazy"></label></div>' for i, p in enumerate(fam.get("photos", []), 1))
        vids = "".join(
            f'<div class="vid"><video controls playsinline preload="none" poster="{v["poster"]}" width="{v["w"]}" height="{v["h"]}">'
            f'<source src="{v["file"]}" type="video/mp4"></video></div>' for v in fam.get("videos", []))
        ko = "새 사진이 없어서 예전 사진을 다시 골랐어요." if lb else f"어제 하트 누른 사진 {len(fam.get('photos', []))}장" + (f", 영상 {len(fam['videos'])}개" if fam.get("videos") else "") + "이에요."
        out.append(f"""<section class="band photos" id="photos"><div class="in">
{_head(kicker, title, bubble, "Red Denva", st, "a")}
{'<p class="savehint">🔍 Tap a photo to make it big (on a phone, swipe sideways to look around), tap again to make it small. Love it? Tap and hold, then <b>Save to Photos</b>.</p>' if pol else ''}
{f'<div class="pol">{pol}</div>' if pol else ''}
{f'<h3 class="vidh">🎬 Family video</h3>{vids}' if vids else ''}
{_ko(ko, True)}
{TOTOP}
</div></section>
""")
    # News front
    lead = c.get("lead") or {}
    sec = lead.get("section") if lead.get("section") in ("science", "good") else ("good" if has["good"] else "science")
    hl = "".join(f'<a class="sh" href="#{esc(h.get("section", "science"))}"><span class="kicker">{esc(h.get("kicker"))}</span><b>{esc(h.get("text"))}</b></a>'
                 for h in (c.get("headlines") or [])[:4] if has.get(h.get("section"), True))
    hosts = c.get("hosts") or {}
    out.append(f"""<div class="front" id="news"><div class="in">
<div class="fp"><article class="lead">
<div class="lead-art">{st.get("k")}{st.get("a")}{st.get("t")}</div>
<div class="kicker">{esc(lead.get("kicker") or "Today's news")}</div>
<h2 class="hl"><a href="#{sec}">{esc(lead.get("headline"))}</a></h2>
<p class="dek">{esc(lead.get("dek"))}</p>
<a class="more" href="#{sec}">Read the {"Good News" if sec == "good" else "Science"} Corner</a>
</article>
<aside class="side"><div class="side-h">More headlines</div>{hl}</aside></div>
<div class="hostrow">
<div class="host">{st.get("a")}<p>"{esc(hosts.get("denva"))}"<small>Red Denva, news panda</small></p></div>
<div class="host">{st.get("t")}<p>"{esc(hosts.get("tina"))}"<small>Tina, mint dino</small></p></div>
<div class="host">{st.get("k")}<p>"{esc(hosts.get("kapi"))}"<small>Kapi, {esc(CFG['kid'])}'s capybara</small></p></div>
</div>
{_ko(c.get("front_ko"), True).replace('class="ko"', 'class="ko fpko"')}
</div></div>
""")
    # K-pop Corner (the reader's favorite, right after the front page)
    k = c.get("kpop") or {}
    if has["kpop"]:
        cards = "".join(f'<div class="card"><span class="pic emo">{esc(x.get("emoji") or "🎤")}</span>'
                        + (f'<span class="tag">{esc(x.get("tag"))}</span>' if x.get("tag") else "")
                        + f'<h3>{esc(x.get("title"))}</h3><p>{esc(x.get("text"))}</p></div>' for x in k["cards"])
        out.append(f"""<section class="band" id="kpop"><div class="in">
{_head("", "K-pop Corner 🎤", k.get("bubble"), "Kapi", st, "k")}
<div class="grid">{cards}</div>
{_ko(k.get("ko"))}
{TOTOP}
</div></section>
""")
    a = c.get("animal")
    if a:
        out.append(f"""<section class="band" id="animal"><div class="in">
{_head("Animal of the Day", f'{a.get("name") or ""} {a.get("emoji") or ""}'.strip() or "Animal of the Day", a.get("kapi"), "Kapi", st, "k")}
<div class="card has-pic">{_pic(pics.get("animal"), a.get("emoji"), a.get("name"))}<span class="tag" style="background:#e3f6d8">Wow facts</span>
<h3>{esc(a.get("title"))}</h3><p>{esc(a.get("text"))}</p>
<ul class="facts">{"".join(f"<li><b>Wow {i}:</b> {esc(f)}</li>" for i, f in enumerate(a.get("facts", [])[:3], 1))}</ul></div>
{_ko(a.get("ko"))}
{TOTOP}
</div></section>
""")
    # Science
    s = c.get("science") or {}
    if has["science"]:
        cards = "".join(card(x, pics.get(f"science:{i}")) for i, x in enumerate(s["cards"]))
        t = s.get("try")
        if t:
            cards += (f'<div class="card has-pic"><div class="pic emo" aria-hidden="true">🧪</div><span class="tag">Try it at home</span>'
                      f'<h3>{esc(t.get("title"))}</h3><p>{esc(t.get("text"))}</p>{_facts(t.get("facts"))}</div>')
        out.append(f"""<section class="band sci" id="science"><div class="in">
{_head("", "Science Corner 🔬", s.get("bubble"), "Red Denva", st, "a")}
<div class="grid">{cards}</div>
{_ko(s.get("ko"))}
{TOTOP}
</div></section>
""")
    g = c.get("good") or {}
    if has["good"]:
        cards = "".join(card(x, pics.get(f"good:{i}")) for i, x in enumerate(g["cards"]))
        out.append(f"""<section class="band good" id="good"><div class="in">
{_head("", "Good News 🌟", g.get("bubble"), "Tina", st, "t")}
<div class="grid">{cards}</div>
{_ko(g.get("ko"))}
{TOTOP}
</div></section>
""")
    z = c.get("gallery") or {}
    items = [(i, x) for i, x in enumerate(z.get("items", [])) if pics.get(f"zoo:{i}")]
    if items:
        cards = "".join(f'<div class="card has-pic">{_pic(pics[f"zoo:{i}"], "", x.get("title"))}<h3>{esc(x.get("title"))}</h3><p>{esc(x.get("caption"))}</p></div>'
                        for i, x in items)
        out.append(f"""<section class="band" id="zoo"><div class="in">
{_head("", "Cute Animal Gallery 🦊", z.get("bubble"), "Kapi", st, "k")}
<div class="grid">{cards}</div>
{_ko(z.get("ko"))}
{TOTOP}
</div></section>
""")
    f = c.get("fun") or {}
    if f.get("joke") or f.get("riddle"):
        parts = ""
        if f.get("joke"):
            parts += (f'<div class="card"><span class="tag" style="background:#ffe2cf">Joke</span><h3>{esc(f["joke"].get("q"))}</h3>'
                      f'<details><summary>Tap for the answer</summary><p>{esc(f["joke"].get("a"))}</p></details></div>')
        if f.get("riddle"):
            parts += (f'<div class="card"><span class="tag" style="background:#e3dcff">Riddle</span><h3>{esc(f["riddle"].get("q"))}</h3>'
                      f'<details><summary>Tap for the answer</summary><p>{esc(f["riddle"].get("a"))}</p></details></div>')
        out.append(f"""<section class="band" id="fun"><div class="in">
{_head("", "Fun Corner 😄", f.get("bubble"), "Tina", st, "t")}
<div class="grid">{parts}</div>
{_ko(f.get("ko"))}
{TOTOP}
</div></section>
""")
    t = c.get("town") or {}
    if has["town"]:
        cards = "".join(f'<div class="card"><span class="tag" style="background:#d8f2ff">{esc(e.get("tag") or "Town")}</span><h3>{esc(e.get("title"))}</h3>'
                        f'<p>{esc(e.get("text"))}</p>{_facts([["When", e.get("when")], ["Where", e.get("where")]])}</div>' for e in t["events"][:4])
        out.append(f"""<section class="band" id="town"><div class="in">
{_head("", f"Around {CFG['town'] or 'town'}", t.get("bubble"), "Red Denva", st, "a")}
<div class="grid">{cards}</div>
{_ko(t.get("ko"))}
{TOTOP}
</div></section>
""")
    w, d = c.get("word") or {}, c.get("dinner") or {}
    ko_end = " ".join(x for x in (w.get("ko"), d.get("ko")) if x)
    out.append(f"""<section class="band"><div class="in end">
<div class="card word"><span class="tag" style="background:#ffe2cf">Word of the day</span><p><b>{esc(w.get("word"))}</b></p>
<p>({esc(w.get("pos"))}) {esc(w.get("meaning"))}</p><p><i>"{esc(w.get("example"))}"</i></p>{st.get("k").replace('">', '" style="width:120px;margin-top:10px">')}</div>
<div class="card"><span class="tag" style="background:#fff1b8">Question for dinner</span><h3>{esc(d.get("q"))}</h3>{st.get("a").replace('">', '" style="width:120px;margin-top:10px">')}</div>
{_ko(ko_end, True)}
{TOTOP}
</div></section>
<footer><div class="in">{st.get("t")}
<div><b>See you tomorrow at 3!</b><br>{esc(sources_line)}</div>
</div></footer>
<a class="fab" href="#top" aria-label="Back to the front page">↑ Top</a>
</body>
</html>
""")
    return "".join(out)
