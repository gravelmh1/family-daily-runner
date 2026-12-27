"""Makes today's issue: gather sources -> Gemini writes -> fact check -> photos -> page -> checks -> save.
Run by .github/workflows/daily.yml. Exit code 0 even when the issue is already out today (skip)."""
import datetime as dt
import json
import os
import shutil
import sys

from .util import SITE, IMG, today_pt, now_pt, load_state, save_state
from . import sources, writer, media, family, render, safety, gemini

DRY = os.environ.get("DRY_RUN", "false").lower() == "true"
FORCE = os.environ.get("FORCE", "false").lower() == "true"
LOG = []


def log(msg):
    print(msg, flush=True)
    LOG.append(msg)
    return False


def summary(text):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a") as f:
            f.write(text + "\n")


def main():
    st = load_state()
    today = today_pt()
    REMAKE = FORCE and st.get("last_issue") == today.isoformat()
    # GitHub's timer can start very late. Stay out of the K-Beauty blog's slot (starts 9:47 AM PT)
    # so the two never run at the same time; the 10:45 AM try picks it up after.
    n = now_pt()
    busy = [((5, 0), (5, 40), "Red Denva brief"), ((9, 35), (10, 40), "K-Beauty blog")]
    for a, b, who in busy:
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and a <= (n.hour, n.minute) < b:
            log(f"It's the {who}'s time slot. Waiting for the next try.")
            return
    if st.get("last_issue") == today.isoformat() and not FORCE:
        log(f"Issue for {today} is already out. Nothing to do.")
        return 0
    if os.environ.get("CHECK_SOURCES", "false").lower() == "true":
        sci, good = sources.gather_news(set(), log)
        an = sources.pick_animals([], 2, log)
        town = sources.town_events(log)
        kp = sources.gather_kpop(set(), log)
        log(f"CHECK: {len(sci)} science, {len(good)} good news, {len(an)} animals, {len(town)} town items, {len(kp)} k-pop")
        for x in (sci[:3] + good[:3]):
            log(f"  - [{x['source']}] {x['title']} ({len(x['text'])} chars, animal={x['animal']})")
        summary(f"### Sources check\n- science {len(sci)}, good news {len(good)}, animals {len(an)}, town {len(town)}")
        return 0
    if not gemini.key():
        log("GEMINI_API_KEY secret is missing: add it in Settings > Secrets and variables > Actions.")
        return 1
    models = gemini.list_models(gemini.key())
    log(f"gemini models: {models[:4]}")

    # clear yesterday's day files (stickers stay)
    IMG.mkdir(parents=True, exist_ok=True)
    for p in IMG.iterdir():
        if p.name.startswith(("ph_", "vd_", "px_")) and not (REMAKE and p.name.startswith(("ph_", "vd_"))):
            p.unlink()

    used_links = set(st.get("used_links", []))
    sci, good = sources.gather_news(used_links, log)
    log(f"sources: {len(sci)} science, {len(good)} good news")
    recent_animals = st.get("recent_animals", [])
    # 12/26 (the reader's wish): no Animal of the Day / Animal Gallery any more; more science, K-pop is the favorite
    animals = []
    animal, gallery = None, []
    town = sources.town_events(log)
    kpop = sources.gather_kpop(used_links, log)

    content = writer.write(sci, good, animal, gallery, town, st.get("recent_jokes", []), models, log, kpop=kpop)
    srcmap = {f"S{i}": x for i, x in enumerate(sci, 1)} | {f"G{i}": x for i, x in enumerate(good, 1)} | {f"K{i}": x for i, x in enumerate(kpop, 1)}
    if animal:
        srcmap["A1"] = animal
    log(f"k-pop cards written: {len((content.get('kpop') or {}).get('cards', []))}")
    content = writer.fact_check(content, srcmap, models, log)
    content = writer.scrub(content, log)
    log(f"k-pop cards kept: {len((content.get('kpop') or {}).get('cards', []))}, "
        f"science cards: {len((content.get('science') or {}).get('cards', []))}")
    if content.get("animal") and animal:
        content["animal"]["name"] = animal["title"]
        if safety.bad_reason(json.dumps(content["animal"], ensure_ascii=False)):
            content.pop("animal")

    # photos
    used_photos = set(st.get("used_photos", []))
    pics = {}
    a = content.get("animal")
    if a:
        pics["animal"] = media.get_photo(a.get("photo_query") or animal["title"], f"px_{today:%m%d}_a.jpg", used_photos, log)
    for sec in ("science", "good"):
        for i, c in enumerate((content.get(sec) or {}).get("cards", [])):
            q = c.get("photo_query") or c.get("title", "")
            if not safety.has_snake(q):
                pics[f"{sec}:{i}"] = media.get_photo(q, f"px_{today:%m%d}_{sec[0]}{i}.jpg", used_photos, log)
    for i, z in enumerate((content.get("gallery") or {}).get("items", [])):
        q = z.get("photo_query") or (gallery[i]["title"] if i < len(gallery) else "")
        if q and not safety.has_snake(q):
            pics[f"zoo:{i}"] = media.get_photo(q, f"px_{today:%m%d}_z{i}.jpg", used_photos, log)

    if REMAKE and (st.get("family_today") or {}).get("date") == today.isoformat():
        fam = st["family_today"]["fam"]  # remaking today's issue keeps today's family photos
        log("remake: keeping today's family photos")
    else:
        fam = family.collect(st, today, log, dry=DRY)
    log(f"family photos: mode={fam['mode']} photos={len(fam['photos'])} videos={len(fam['videos'])}")

    # footer sources (plain text, no links)
    names = []
    for sec, pre in (("science", "S"), ("good", "G"), ("kpop", "K")):
        for c in (content.get(sec) or {}).get("cards", []):
            x = srcmap.get(c.get("source", ""))
            if x and x["source"] not in names:
                names.append(x["source"])
    if animal:
        names.append("Wikipedia (animal facts)")
    if content.get("town", {}).get("events"):
        names.append("Town calendar")
    credits = sorted({p["credit"].split(",")[-1].split("/")[-1].strip() for p in pics.values() if p})
    line = f"Read on {today:%B} {today.day}, {today.year}, from {', '.join(names) or 'our news sources'}."
    if credits:
        line += f" Animal photos from {', '.join(credits)}."
    line += " Made by our family newspaper robot."

    # Numbered by day (#5 was 12/19), so it lines up with any issue the Claude backup routine made meanwhile.
    issue = max(int(st.get("issue", 4)) + 1, (today - dt.date(2026, 12, 14)).days)
    if FORCE and st.get("last_issue") == today.isoformat():
        issue = int(st.get("issue", issue))  # remaking today's issue keeps its number
    html = render.page(content, fam, pics, issue, today, line, seed=today.toordinal())
    probs = safety.check_page(html)
    if not (content.get("science", {}).get("cards") or content.get("good", {}).get("cards")):
        probs.append("no news cards")
    if DRY and os.environ.get("PUBLIC_LOGS") != "true":  # show the written paper in the run log (never in a public repo)
        print("CONTENT_JSON " + json.dumps(content, ensure_ascii=False))
        print("PICS " + json.dumps({k: (v or {}).get("credit") for k, v in pics.items()}, ensure_ascii=False))
    if probs:
        log("PAGE NOT PUBLISHED: " + "; ".join(probs))
        summary("### Not published\n" + "\n".join(f"- {p}" for p in probs))
        return 1

    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(html)
    (SITE / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (SITE / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow, noarchive\n  Referrer-Policy: no-referrer\n")
    (SITE / "content.json").unlink(missing_ok=True)

    # remember what we used
    st["issue"] = issue
    st["last_issue"] = today.isoformat()
    st["used_links"] = (list(used_links) + [srcmap[c["source"]]["link"] for sec in ("science", "good", "kpop")
                        for c in (content.get(sec) or {}).get("cards", []) if c.get("source") in srcmap])[-200:]
    st["recent_animals"] = (recent_animals + [x["name"] for x in animals])[-40:]
    jokes = [content.get("fun", {}).get(k, {}).get("q") for k in ("joke", "riddle")]
    st["recent_jokes"] = (st.get("recent_jokes", []) + [j for j in jokes if j])[-60:]
    st["used_photos"] = sorted(used_photos)[-800:]
    st["family_today"] = {"date": today.isoformat(), "fam": fam}
    st["last_run"] = {"at": now_pt().isoformat(timespec="minutes"), "factcheck": content.get("_factcheck"),
                      "family": fam["mode"], "note": fam.get("note", "")}
    if not DRY:
        save_state(st)
    summary(f"### Issue #{issue} made for {today}\n- family photos: {fam['mode']} ({len(fam['photos'])} photos, {len(fam['videos'])} videos)\n"
            f"- science cards: {len(content.get('science', {}).get('cards', []))}, good news: {len(content.get('good', {}).get('cards', []))}\n"
            f"- photos found: {sum(1 for p in pics.values() if p)}/{len(pics)}\n- fact check: {content.get('_factcheck')}")
    log(f"done: issue #{issue}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
