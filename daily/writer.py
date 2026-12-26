"""Gemini writes the day's paper as JSON, only from the sources gathered today. A second pass checks
every news card against its source and removes anything the source doesn't say."""
import json

from . import gemini, safety, util

RULES = """You are the writer of "{PAPER}", a fun daily newspaper for {KID} ({BORN}reads English) and her
parents. Hosts: Red Denva (a sleepy, funny red panda, the news panda, {KID}'s dad's character), Tina (a cheerful mint dinosaur
with yellow sunglasses, {KID}'s mom's character, hosts Good News and the Fun Corner) and Kapi ({KID}'s own capybara, pops up
anywhere, a little silly). Make it FUN, warm and surprising so {KID} wants to read it every day. Lots of animals.

HARD RULES (never break):
- NEVER mention snakes or any snake (no snake words, facts, jokes or emoji). Pick another animal.
- Nothing scary, violent, sad or about death, war, crime or illness.
- K-pop news (K sources only): GIRL GROUPS only, and only bright, healthy, happy news: new albums and songs first, then
  concerts, awards and fun moments. Never money (sales, prices, earnings, contracts), dating, rumors, fights, health,
  the army, weight or looks. Sources marked [GIRL GROUP] come first. Always write 2 cards when any K source is a
  bright girl-group story (a solo female singer is fine if no girl group fits).
- Facts ONLY from the SOURCES given below. Never add numbers, names, dates or details that the source text doesn't say.
  If a source doesn't give enough real facts for a card, don't use it.
- Simple words for an 8-to-10-year-old. Short sentences. No links, no "read more", no URLs.
- Never write the date or weekday inside the stories (the masthead shows it).
- Korean notes ("ko") are for the parents: one short, natural Korean sentence that sums up the section's real facts.
- Output JSON only, exactly in the shape asked."""

SHAPE = """{
 "greeting": "one fun line to {KID} for under the masthead (start 'Good morning, {KID}!')",
 "lead": {"section": "science or good", "card": 0, "kicker": "Today's news · Science or Good News", "headline": "big headline of the best (animal) story", "dek": "1-2 sentence teaser"},
 "headlines": [{"section": "science|good|animal|zoo|fun", "kicker": "1-2 words", "text": "short headline that matches a card on the page"}],   // exactly 4
 "hosts": {"denva": "funny one-liner about today's news", "tina": "one-liner", "kapi": "one-liner to {KID}"},
 "front_ko": "Korean: what's in today's paper",
 "photos_bubble": "Red Denva's line over the family photos (no description of the photos)",
 "animal": {"source": "A1", "title": "fun heading", "text": "2 kid-friendly sentences", "facts": ["Wow fact 1 with a number", "Wow fact 2", "Wow fact 3"], "kapi": "Kapi's funny line", "emoji": "one emoji", "photo_query": "2-3 word photo search", "ko": "Korean summary"},
 "science": {"bubble": "Red Denva's funny line", "cards": [{"source": "S1", "tag": "1-2 words", "title": "headline", "text": "3-4 sentences: who, where, what happened, why it's cool", "facts": [["Label", "number or date from the source"], ["Label", "..."]], "photo_query": "2-3 word photo search for the subject (an animal or thing, never people)", "emoji": "one emoji"}],   // 2 or 3 cards
   "try": {"title": "Try it at home: ...", "text": "a safe 2-3 sentence experiment linked to a story (with a grown-up)", "facts": [["You need", "..."], ["Step 1", "..."], ["Step 2", "..."]]},
   "ko": "Korean summary"},
 "good": {"bubble": "Tina's line", "cards": [same shape as science cards, sources G1, G2...], "ko": "Korean summary"},   // 1 or 2 cards
 "kpop": {"bubble": "Kapi's excited line", "cards": [{"source": "K1", "tag": "New song|Concert|Award|Record|Fun", "title": "headline", "text": "2-3 sentences, only facts from the source", "emoji": "one emoji"}], "ko": "Korean summary"},   // 2 or 3 cards from K sources; [] if no K sources
 "gallery": {"bubble": "Kapi's funny line", "items": [{"source": "Z1", "title": "2-4 word title", "caption": "one TRUE fun line about this animal from its source", "photo_query": "2-3 words, e.g. 'baby otter'"}], "ko": "Korean list of the animals"},   // one item per Z source
 "fun": {"bubble": "Tina's line", "joke": {"q": "kind kid joke question", "a": "punchline"}, "riddle": {"q": "riddle", "a": "answer"}, "ko": "Korean: the joke and riddle with answers"},
 "town": {"bubble": "Red Denva's line", "events": [{"source": "T1", "tag": "Library or City", "title": "event", "text": "1 sentence", "when": "day and time exactly as the source says", "where": "place from the source"}], "ko": "Korean summary"},   // only events with a clear upcoming date in the source; [] if none
 "word": {"word": "word of the day linked to today's stories", "pos": "noun/verb/adjective", "meaning": "kid definition", "example": "fun example sentence with Kapi, Tina or Red Denva", "ko": "Korean"},
 "dinner": {"q": "a fun dinner question or 'Would you rather...' linked to today's stories", "ko": "Korean"}
}"""


def _src_block(prefix, items, n=2500):
    out = []
    for i, it in enumerate(items, 1):
        tag = " [GIRL GROUP]" if it.get("girl_group") else ""
        out.append(f"[{prefix}{i}]{tag} {it.get('source', '')} | {it.get('title', '')}\n{(it.get('text') or '')[:n]}")
    return "\n\n".join(out)


def write(sci, good, animal, gallery, town, recent_jokes, models, log, kpop=None):
    prompt = f"""{RULES}

Pick the 2-3 best kid-friendly SCIENCE stories (animals first) from S sources and the 1-2 best GOOD NEWS stories from G sources.
The Animal of the Day uses source A1 only. Gallery items use Z sources (one item per Z source, in order).
K-pop cards use K sources only: girl-group news, new albums first ({{KID}} loves K-pop; keep it bright and healthy).
Town events use T sources only (skip anything without a clear upcoming date and time).
Don't repeat these recent jokes/riddles: {json.dumps(recent_jokes[-20:], ensure_ascii=False)}

Reply with JSON in this shape (comments show how many):
{SHAPE}

SOURCES (read today):

SCIENCE:
{_src_block('S', sci)}

GOOD NEWS:
{_src_block('G', good)}

ANIMAL OF THE DAY:
{_src_block('A', [animal] if animal else [])}

GALLERY ANIMALS:
{_src_block('Z', gallery, 900)}

K-POP NEWS:
{_src_block('K', kpop or [], 1200)}

TOWN ({{TOWN}}):
{_src_block('T', town, 600)}
"""
    return gemini.ask_json(util.personal(prompt), models, log=log)


def fact_check(content, sources, models, log):
    """Second pass: each card vs its source. Returns content with unsupported cards fixed or dropped."""
    cards = []
    for sec in ("science", "good", "kpop"):
        for i, c in enumerate((content.get(sec) or {}).get("cards", [])):
            cards.append({"id": f"{sec}:{i}", "source": c.get("source"), "title": c.get("title"), "text": c.get("text"),
                          "facts": c.get("facts")})
    a = content.get("animal") or {}
    if a:
        cards.append({"id": "animal", "source": a.get("source"), "title": a.get("title"), "text": a.get("text"), "facts": a.get("facts")})
    if not cards:
        return content
    src = "\n\n".join(f"[{k}] {v.get('title', '')}\n{(v.get('text') or '')[:2500]}" for k, v in sources.items()
                      if any(c["source"] == k for c in cards))
    prompt = f"""Check each newspaper card against its SOURCE. Every number, name, place, date and claim in the card's text and
facts must be stated in that source. Rewrite a card to keep only supported facts (same style, simple words, same length or
shorter). If too little is left, mark it "drop". Never add anything new. Never mention snakes.
Reply JSON: {{"cards": [{{"id": "...", "verdict": "ok|fixed|drop", "title": "...", "text": "...", "facts": [...]}}]}}

CARDS:
{json.dumps(cards, ensure_ascii=False, indent=1)}

SOURCES:
{src}"""
    try:
        res = gemini.ask_json(prompt, models, temperature=0.1, log=log)
    except Exception as e:
        log(f"fact check could not run: {str(e)[:100]}")
        content["_factcheck"] = "not run"
        return content
    by = {c.get("id"): c for c in res.get("cards", [])}
    for sec in ("science", "good", "kpop"):
        keep = []
        for i, c in enumerate((content.get(sec) or {}).get("cards", [])):
            v = by.get(f"{sec}:{i}", {})
            if v.get("verdict") == "drop":
                log(f"fact check dropped {sec} card: {c.get('title')}")
                continue
            if v.get("verdict") == "fixed":
                for k in ("title", "text", "facts"):
                    if v.get(k):
                        c[k] = v[k]
            keep.append(c)
        if sec in content:
            content[sec]["cards"] = keep
    v = by.get("animal", {})
    if v.get("verdict") == "fixed" and content.get("animal"):
        for k in ("title", "text", "facts"):
            if v.get(k):
                content["animal"][k] = v[k]
    content["_factcheck"] = "ok"
    return content


def scrub(content, log):
    """Drop any card or line that breaks the house rules (snakes, scary; K-pop gossip)."""
    k = content.get("kpop") or {}
    k["cards"] = [c for c in k.get("cards", []) if not safety.has_gossip(json.dumps(c, ensure_ascii=False))
                  or log(f"dropped k-pop card (gossip word): {c.get('title')}")]
    for sec in ("science", "good", "kpop"):
        s = content.get(sec) or {}
        s["cards"] = [c for c in s.get("cards", []) if not safety.bad_reason(json.dumps(c, ensure_ascii=False))
                      or log(f"dropped {sec} card ({safety.bad_reason(json.dumps(c, ensure_ascii=False))}): {c.get('title')}")]
    g = content.get("gallery") or {}
    g["items"] = [c for c in g.get("items", []) if not safety.bad_reason(json.dumps(c, ensure_ascii=False))]
    t = content.get("town") or {}
    t["events"] = [c for c in t.get("events", []) if not safety.bad_reason(json.dumps(c, ensure_ascii=False))]
    return content
