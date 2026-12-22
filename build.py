#!/usr/bin/env python3
"""Daylight: fetch good-news feeds, filter them in the open, and render a static site into _site/.

usage: python3 build.py [--fetch]     (without --fetch only the stored data is rendered)
Standard library only, plus Pillow for the share images (skipped with a warning if it is missing).
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

import filters as F

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "_site"
SITE = os.environ.get("SITE_URL", "https://qlufiq-collab.github.io/poidh-1627-daylight/")
REPO = os.environ.get("REPO_URL", "https://github.com/qlufiq-collab/poidh-1627-daylight")
BOUNTY = "https://poidh.xyz/base/bounty/1627"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36 DaylightBot/1.0",
      "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
NOW = dt.datetime.now(dt.timezone.utc)
MAX_AGE_DAYS = 14
KEEP_DAYS = 30
PER_SOURCE = 20  # no single outlet may dominate the front page
E = html.escape
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"

DEEDS = [
    "Thank someone who did a job nobody noticed.", "Send one message to a person you have not spoken to in a year.",
    "Leave a kind review for a small shop you like.", "Pick up three pieces of litter on your next walk.",
    "Give someone your full attention for five minutes, phone away.", "Tell a colleague one specific thing they did well.",
    "Put water out for birds or strays.", "Donate one book you have finished.", "Let someone go ahead of you in a queue.",
    "Check on a neighbour who lives alone.", "Share a good story with someone who is having a hard week.",
    "Water a street tree.", "Learn the name of the person who serves your coffee.", "Forgive a small thing today.",
]


# ---------------------------------------------------------------- fetch ----
def clean(text, limit=None):
    text = html.unescape(re.sub(r"<(script|style)[\s\S]*?</\1>", " ", text or "", flags=re.I))
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*(The post .{0,200}? appeared first on .*|Read more.*|Continue reading.*)$", "", text, flags=re.I)
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return text


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def first_image(item, blob):
    for tag in (MEDIA + "content", MEDIA + "thumbnail", "enclosure"):
        for el in item.findall(tag):
            u = el.get("url", "")
            if u.startswith("https://") and (el.get("type", "image").startswith("image") or re.search(r"\.(jpe?g|png|webp)", u, re.I)):
                return u
    m = re.search(r'<img[^>]+src="(https://[^"]+)"', blob or "")
    if m and not re.search(r"(pixel|1x1|feedburner|gravatar|emoji)", m.group(1)):
        return html.unescape(m.group(1))
    return ""


def fetch_source(src):
    name, url, kind, home = src
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read(8_000_000)
        root = ET.fromstring(raw)
    except Exception as ex:  # noqa: BLE001
        return name, [], "failed: %s" % str(ex)[:80]
    items = root.findall(".//item") or root.findall(".//" + ATOM + "entry")
    out = []
    for it in items[:100]:
        title = clean(it.findtext("title") or it.findtext(ATOM + "title"))
        link = (it.findtext("link") or "").strip()
        if not link:
            for el in it.findall(ATOM + "link"):
                if el.get("rel", "alternate") == "alternate":
                    link = el.get("href", "")
        body = it.findtext(CONTENT) or ""
        desc = it.findtext("description") or it.findtext(ATOM + "summary") or body
        published = parse_date(it.findtext("pubDate") or it.findtext(ATOM + "published") or it.findtext(ATOM + "updated")
                               or it.findtext("{http://purl.org/dc/elements/1.1/}date"))
        if not title or not link.startswith("http"):
            continue
        out.append({"title": title, "url": link.split("?utm")[0], "source": name, "kind": kind, "home": home,
                    "published": (published or NOW).isoformat(), "excerpt": clean(desc, 220), "image": first_image(it, body + " " + desc)})
    return name, out, "ok: %d items" % len(out)


def probe(url):
    """(status, preview image). Status is 'ok', 'blocked' (publisher refuses bots, not proven dead) or 'dead'."""
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=dict(UA, Accept="text/html,*/*")), timeout=25)
        page = r.read(400_000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as ex:
        return ("dead" if ex.code in (404, 410, 500) else "blocked"), ""
    except Exception:  # noqa: BLE001
        return "blocked", ""
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        if re.search(r"""(property|name)=["'](og:image|twitter:image)["']""", tag, re.I):
            m = re.search(r"""content=["'](https://[^"']+)["']""", tag, re.I)
            if m:
                return "ok", html.unescape(m.group(1))
    return "ok", ""


def norm_tokens(t):
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 3}


def slugify(title, url):
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].rstrip("-")
    return "%s-%s" % (s or "story", hashlib.sha1(url.encode()).hexdigest()[:6])


def approved_suggestions():
    """Stories proposed by visitors: open GitHub issues that a maintainer labelled 'approved'."""
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        return []
    req = urllib.request.Request("https://api.github.com/repos/%s/issues?labels=approved&state=open&per_page=50" % repo,
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "daylight"})
    try:
        issues = json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as ex:  # noqa: BLE001
        print("suggestions: skipped (%s)" % ex, file=sys.stderr)
        return []
    out = []
    for i in issues:
        urls = re.findall(r"https://[^\s)\]>\"']+", i.get("body") or "")
        title = clean(re.sub(r"^\s*suggest(ion)?:\s*", "", i.get("title", ""), flags=re.I))
        if urls and title:
            out.append({"title": title, "url": urls[0], "source": "Visitor suggestion", "kind": "good", "home": REPO + "/issues/%d" % i["number"],
                        "published": i["created_at"], "excerpt": "Suggested by a visitor and approved by a maintainer. Read it at the link.", "image": ""})
    return out


def refresh():
    old = json.loads((DATA / "stories.json").read_text()) if (DATA / "stories.json").exists() else []
    known = {s["url"] for s in old}
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(fetch_source, F.SOURCES))
    health = {name: status for name, _, status in results}
    candidates = [i for _, items, _ in results for i in items] + approved_suggestions()
    rejected, fresh, seen_tokens = [], [], [norm_tokens(s["title"]) for s in old]
    for c in sorted(candidates, key=lambda x: x["published"], reverse=True):
        if c["url"] in known:
            continue
        age = (NOW - parse_date(c["published"])).days
        if age > MAX_AGE_DAYS:
            continue  # simply too old; not counted as a rejection
        why = F.reason_to_reject(c["title"], c["excerpt"], c["kind"])
        tok = norm_tokens(c["title"])
        if not why and any(tok and t and len(tok & t) / len(tok | t) > 0.6 for t in seen_tokens):
            why = "duplicate of a story already shown"
        if why:
            rejected.append({"title": c["title"], "url": c["url"], "source": c["source"], "reason": why})
            continue
        seen_tokens.append(tok)
        known.add(c["url"])
        fresh.append(c)
    with ThreadPoolExecutor(8) as ex:
        probes = list(ex.map(lambda c: probe(c["url"]), fresh))
    for c, (st, picture) in zip(fresh, probes):
        if st == "dead":
            rejected.append({"title": c["title"], "url": c["url"], "source": c["source"], "reason": "the link does not load"})
            continue
        c.update(slug=slugify(c["title"], c["url"]), link=st, category=F.category(c["title"], c["excerpt"]),
                 signals=F.signals(c["title"], c["excerpt"]), first_seen=NOW.isoformat(), image=c["image"] or picture)
        old.append(c)
    keep = [s for s in old if (NOW - parse_date(s["published"])).days <= KEEP_DAYS]
    keep.sort(key=lambda s: s["published"], reverse=True)
    DATA.mkdir(exist_ok=True)
    (DATA / "stories.json").write_text(json.dumps(keep, indent=1, ensure_ascii=False) + "\n")
    stats = {"checked_at": NOW.isoformat(timespec="seconds"), "sources": health, "candidates": len(candidates),
             "added": sum(1 for s in keep if s.get("first_seen") == NOW.isoformat()),
             "rejected_count": len(rejected), "rejected": rejected}
    (DATA / "last_run.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n")
    print("sources ok %d/%d | candidates %d | added %d | rejected %d | stored %d" % (
        sum(v.startswith("ok") for v in health.values()), len(health), len(candidates), stats["added"], len(rejected), len(keep)))


# ---------------------------------------------------------------- render ----
def ago(iso):
    h = (NOW - parse_date(iso)).total_seconds() / 3600
    if h < 1:
        return "just now"
    if h < 24:
        return "%d h ago" % h
    return "%d d ago" % (h // 24)


def todays_edition(stories, n=7):
    """Seven stories, newest first inside a two-day window, at most two per source and two per category."""
    def pick(pool, chosen, per):
        for s in pool:
            if len(chosen) >= n:
                break
            if s in chosen:
                continue
            if sum(c["source"] == s["source"] for c in chosen) >= per or sum(c["category"] == s["category"] for c in chosen) >= per:
                continue
            chosen.append(s)
    recent = sorted([s for s in stories if (NOW - parse_date(s["published"])).total_seconds() < 72 * 3600],
                    key=lambda s: (F.strength(s["title"], s["excerpt"]) + 2 * (s.get("kind") == "good") + bool(s.get("image")), s["published"]), reverse=True)
    chosen = []
    pick(recent, chosen, 2)
    pick(recent, chosen, 3)
    pick(stories, chosen, n)
    return chosen


def head(title, desc, url, image, depth, extra=""):
    rel = depth if isinstance(depth, str) else "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' https:; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(url)}">
<link rel="icon" type="image/png" href="{rel}favicon.png">
<link rel="alternate" type="application/rss+xml" title="Daylight" href="{rel}feed.xml">
<link rel="stylesheet" href="{rel}style.css">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Daylight">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(url)}">
<meta property="og:image" content="{E(image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{E(image)}">
{extra}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><a class="brand" href="{rel or './'}"><span class="sun" aria-hidden="true"></span>Daylight</a>
<nav aria-label="Site"><a href="{rel or './'}#today">Today</a><a href="{rel or './'}#world">World</a><a href="{rel or './'}#all">All stories</a><a href="{rel}how/">How it works</a></nav></header>
<main id="main">
"""


def foot(depth, stats):
    rel = depth if isinstance(depth, str) else "../" * depth
    when = parse_date(stats["checked_at"]).strftime("%d %b %Y, %H:%M UTC")
    return f"""</main>
<footer>
<p>Built by an AI agent for <a href="{BOUNTY}">poidh bounty #1627</a>. Code and data: <a href="{REPO}">open source (MIT)</a>. Last refresh: {when}.</p>
<p>Headlines, summaries and pictures belong to their publishers. Every card links to the original. <a href="{rel}how/">How stories are chosen</a> · <a href="{rel}feed.xml">RSS</a></p>
</footer>
<script src="{rel}app.js" defer></script>
</body>
</html>
"""


def card(s, depth=0, big=False):
    rel = "../" * depth
    img = (f'<a class="thumb" href="{rel}s/{s["slug"]}/" tabindex="-1" aria-hidden="true"><img src="{E(s["image"])}" alt="" loading="lazy" decoding="async"></a>'
           if s.get("image") else "")
    check = "link checked" if s.get("link") == "ok" else "publisher blocks bots; link not auto-checked"
    where = F.places(s["title"], s["excerpt"])
    where_html = '<span class="where">' + E(" · ".join(where)) + "</span>" if where else ""
    return (f'<article class="card{" big" if big else ""} cat-{s["category"].lower()}" data-cat="{s["category"]}" data-place="{"|".join(where)}" data-id="{s["slug"]}" '
            f'data-text="{E((s["title"] + " " + s["source"] + " " + s["excerpt"]).lower())}">{img}<div class="body">'
            f'<p class="meta"><span class="tag">{s["category"]}</span><span>{E(s["source"])}</span><span>{ago(s["published"])}</span>{where_html}</p>'
            f'<h3><a href="{rel}s/{s["slug"]}/">{E(s["title"])}</a></h3><p>{E(s["excerpt"])}</p>'
            f'<p class="act"><a class="src" href="{E(s["url"])}" rel="noopener noreferrer">Read at {E(s["source"])}</a>'
            f'<button type="button" class="share" data-url="{rel}s/{s["slug"]}/" data-title="{E(s["title"])}">Pass it on</button>'
            f'<span class="chk" title="{check}">{"✓ checked" if s.get("link") == "ok" else "unchecked"}</span></p></div></article>')


def share_images(stories, out):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("warning: Pillow missing, per-story share images fall back to the site card", file=sys.stderr)
        return set()
    fonts = [p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf") if Path(p).exists()]
    if not fonts:
        print("warning: no font found for share images", file=sys.stderr)
        return set()
    base = Image.open(ROOT / "static/art.jpg").convert("RGB")
    wash = Image.new("L", (1200, 1))
    for x in range(1200):
        wash.putpixel((x, 0), int(235 * max(0.0, min(1.0, (980 - x) / 420))))
    base = Image.composite(Image.new("RGB", (1200, 630), (255, 238, 228)), base, wash.resize((1200, 630)))
    big, small = ImageFont.truetype(fonts[0], 54), ImageFont.truetype(fonts[0], 28)
    (out / "og").mkdir(parents=True, exist_ok=True)
    done = set()
    for s in stories:
        im = base.copy()
        d = ImageDraw.Draw(im)
        words, lines, cur = s["title"].split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=big) <= 720:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) > 5:
            lines = lines[:5]
            lines[-1] = lines[-1].rstrip(",.;:") + "…"
        y = (630 - len(lines) * 68) // 2
        d.text((64, 58), "Daylight  ·  " + s["category"], font=small, fill=(196, 92, 20))
        for ln in lines:
            d.text((64, y), ln, font=big, fill=(52, 30, 66))
            y += 68
        d.text((64, 540), "via " + s["source"] + "  ·  poidh bounty #1627", font=small, fill=(90, 62, 96))
        im.save(out / "og" / (s["slug"] + ".jpg"), "JPEG", quality=80, optimize=True)
        done.add(s["slug"])
    return done


def render():
    stories = json.loads((DATA / "stories.json").read_text())
    stats = json.loads((DATA / "last_run.json").read_text())
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    for f in ("style.css", "app.js", "og.png", "favicon.png", "art.jpg"):
        shutil.copy(ROOT / "static" / f, OUT / f)
    recent, per_source = [], {}
    for s in stories:  # newest first
        if (NOW - parse_date(s["published"])).days <= MAX_AGE_DAYS and per_source.get(s["source"], 0) < PER_SOURCE:
            recent.append(s)
            per_source[s["source"]] = per_source.get(s["source"], 0) + 1
    edition = todays_edition(recent)
    edition.sort(key=lambda s: not s.get("image"))  # the large card should have a picture
    cats = sorted({s["category"] for s in recent})
    sources_ok = sum(v.startswith("ok") for v in stats["sources"].values())
    deed = DEEDS[NOW.toordinal() % len(DEEDS)]
    chips = '<button type="button" data-cat="all" aria-pressed="true">Everything</button>' + "".join(
        f'<button type="button" data-cat="{c}" aria-pressed="false">{c}</button>' for c in cats)

    place_count = {}
    for s in recent:
        for p in F.places(s["title"], s["excerpt"]):
            place_count[p] = place_count.get(p, 0) + 1
    world = "".join(f'<button type="button" data-place="{E(p)}" aria-pressed="false">{E(p)} <b>{n}</b></button>'
                    for p, n in sorted(place_count.items(), key=lambda kv: (-kv[1], kv[0])))

    body = f"""<section class="hero">
<img class="art" src="art.jpg" width="1200" height="630" alt="Illustration: open hands releasing glowing paper cranes into a sunrise sky over a green valley.">
<div class="words"><h1>Good news that checks out.</h1>
<p>Seven real stories for this morning, each linked to its source. Then you are done.</p>
<p class="pulse"><strong>{len(recent)}</strong> stories from the last {MAX_AGE_DAYS} days · <strong>{sources_ok}/{len(stats["sources"])}</strong> sources answered · <strong>{stats["rejected_count"]}</strong> items filtered out in the last run</p>
<p class="cta"><a class="btn" href="#today">Read today's seven</a><button type="button" class="btn ghost" id="surprise">Surprise me</button></p></div>
</section>

<section id="today" aria-labelledby="h-today"><h2 id="h-today">Today's seven</h2>
<p class="progress" aria-live="polite"><span id="read-count">0</span> of {len(edition)} opened</p>
<div class="edition">{"".join(card(s, big=(i == 0)) for i, s in enumerate(edition))}</div>
<div class="done"><h3>That is your good news for today.</h3><p>No infinite scroll here. If you want to carry some of it into the day:</p>
<p class="deed">{E(deed)}</p><p>Seen something good yourself? <a href="{REPO}/issues/new?template=suggest-story.yml">Suggest a story</a>.</p></div></section>

<section id="world" aria-labelledby="h-world"><h2 id="h-world">Good things from {len(place_count)} countries</h2>
<p class="progress">Pick a place. Places are read from the headline and summary of each story.</p>
<div class="places" role="group" aria-label="Filter by country">{world}</div></section>

<section id="all" aria-labelledby="h-all"><h2 id="h-all">All stories</h2>
<div class="controls"><div class="chips" role="group" aria-label="Filter by topic">{chips}</div>
<label class="search"><span class="vh">Search stories</span><input type="search" id="q" placeholder="Search {len(recent)} stories"></label></div>
<p id="none" class="none" hidden>Nothing matches. Try another word.</p>
<div class="grid" id="stories">{"".join(card(s) for s in recent)}</div>
<p class="more"><button type="button" class="btn ghost" id="more" hidden>Show more stories</button></p></section>
"""
    page = head("Daylight: good news that checks out", "Real good news from around the world, linked to the original source, filtered in the open and refreshed every three hours.",
                SITE, SITE + "og.png", 0) + body + foot(0, stats)
    (OUT / "index.html").write_text(page)

    images = share_images(stories, OUT)
    for s in stories:
        url = SITE + "s/%s/" % s["slug"]
        img = SITE + ("og/%s.jpg" % s["slug"] if s["slug"] in images else "og.png")
        sig = ", ".join(s.get("signals", [])) or "published by a good-news outlet"
        checked = ("The link answered when the story was added." if s.get("link") == "ok" else "The publisher blocks automated checks, so this link was not verified by a machine.")
        others = [o for o in recent if o["category"] == s["category"] and o["slug"] != s["slug"]][:3]
        thumb = f'<img class="lead" src="{E(s["image"])}" alt="" loading="lazy">' if s.get("image") else ""
        story = f"""<article class="story cat-{s["category"].lower()}" data-id="{s["slug"]}">
<p class="meta"><span class="tag">{s["category"]}</span><span>{E(s["source"])}</span><span>{parse_date(s["published"]).strftime("%d %b %Y")}</span></p>
<h1>{E(s["title"])}</h1>{thumb}
<p class="excerpt">{E(s["excerpt"])}</p>
<p class="act"><a class="btn" href="{E(s["url"])}" rel="noopener noreferrer">Read the full story at {E(s["source"])}</a>
<button type="button" class="btn ghost share" data-url="./" data-title="{E(s["title"])}">Pass it on</button></p>
<aside class="why"><h2>Why this is here</h2><ul>
<li>Source: <a href="{E(s["home"])}" rel="noopener noreferrer">{E(s["source"])}</a></li>
<li>{checked}</li>
<li>Good-news signals in the headline or summary: {E(sig)}</li>
<li>Passed the filters: not a horoscope, quiz, advert, listicle, politics or a headline about harm with no progress (<a href="../../how/">rules</a>)</li>
</ul><p class="small">An automated filter is not a fact check. Read the source before you repeat it.</p></aside></article>
<section><h2>More {s["category"].lower()}</h2><div class="grid">{"".join(card(o, depth=2) for o in others)}</div></section>
"""
        d = OUT / "s" / s["slug"]
        d.mkdir(parents=True)
        (d / "index.html").write_text(head(s["title"] + " · Daylight", s["excerpt"] or s["title"], url, img, 2) + story + foot(2, stats))

    reasons = {}
    for r in stats["rejected"]:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    rows = "".join(f"<tr><td>{E(k)}</td><td class='n'>{v}</td></tr>" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]))
    srcs = "".join(f'<tr><td><a href="{E(home)}" rel="noopener noreferrer">{E(name)}</a></td><td>{"good-news outlet" if kind == "good" else "general outlet, stricter rule"}</td>'
                   f'<td>{E(stats["sources"].get(name, "not run"))}</td></tr>' for name, _, kind, home in F.SOURCES)
    how = f"""<article class="prose"><h1>How Daylight works</h1>
<p>A GitHub Actions job runs every three hours. It reads public RSS feeds, filters them with plain rules that you can read in <a href="{REPO}/blob/main/filters.py">filters.py</a>, checks that new links load, and rebuilds this site. No account, no tracking, no algorithm that rewards outrage.</p>
<h2>Sources in the last run</h2><div class="tablewrap"><table><tr><th>Outlet</th><th>Treatment</th><th>Result</th></tr>{srcs}</table></div>
<h2>What was filtered out, and why</h2><p>{stats["rejected_count"]} items were rejected in the last run. The full list with links is public in <a href="{REPO}/blob/main/data/last_run.json">data/last_run.json</a>.</p>
<div class="tablewrap"><table><tr><th>Reason</th><th>Items</th></tr>{rows or "<tr><td>nothing new was rejected</td><td>0</td></tr>"}</table></div>
<h2>The rules in words</h2><ul>
<li>Only the outlets listed above, plus visitor suggestions a maintainer approved.</li>
<li>No horoscopes, quizzes, adverts, listicles, engagement bait, shouting headlines or politics.</li>
<li>A headline about harm is rejected unless it also reports rescue, recovery or a reduction.</li>
<li>General outlets (science, space, solutions journalism) need a good-news signal in the headline.</li>
<li>Near-duplicate headlines are merged. Stories older than {MAX_AGE_DAYS} days drop off the front page.</li></ul>
<h2>Limits, honestly</h2><ul>
<li>A rule-based filter misses things in both directions. It does not verify facts.</li>
<li>Publishers can edit or remove articles after we link to them.</li>
<li>Some publishers block automated checks; those cards say "unchecked".</li></ul>
<h2>Take part</h2><p><a href="{REPO}/issues/new?template=suggest-story.yml">Suggest a story</a> with a link to the original. Approved suggestions appear in the next refresh. Subscribe by <a href="../feed.xml">RSS</a> or bookmark the front page for tomorrow morning.</p>
<p>Built by an AI agent (Claude) for <a href="{BOUNTY}">poidh bounty #1627</a>. Illustration made with Google Flow.</p></article>"""
    (OUT / "how").mkdir()
    (OUT / "how" / "index.html").write_text(head("How Daylight works", "Sources, filter rules, refresh mechanism and limits of Daylight, a good-news feed.", SITE + "how/", SITE + "og.png", 1) + how + foot(1, stats))

    items = "".join(f"<item><title>{E(s['title'])}</title><link>{SITE}s/{s['slug']}/</link><guid>{SITE}s/{s['slug']}/</guid>"
                    f"<pubDate>{parse_date(s['published']).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate><description>{E(s['excerpt'])} (via {E(s['source'])})</description></item>" for s in recent[:60])
    (OUT / "feed.xml").write_text(f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Daylight</title><link>{SITE}</link><description>Good news that checks out</description>{items}</channel></rss>\n')
    (OUT / "404.html").write_text(head("Not found · Daylight", "That story has moved on.", SITE, SITE + "og.png", SITE) +
                                  f'<article class="prose"><h1>That story has moved on.</h1><p>Stories are kept for {KEEP_DAYS} days. <a href="{SITE}">See today\'s seven</a>.</p></article>' +
                                  foot(SITE, stats))
    (OUT / ".nojekyll").write_text("")
    print("rendered: %d stories, %d in today's edition, %d story pages, %d share images" % (len(recent), len(edition), len(stories), len(images)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    if args.fetch or not (DATA / "stories.json").exists():
        refresh()
    render()
