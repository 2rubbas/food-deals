"""One function per website. Each returns a list of raw deals and raises if the page can't be read.

Rules: read only what a site's robots.txt allows, one slow request at a time, and never work
around a block. Slickdeals SEARCH feeds are off limits (robots.txt), so they are not used here.
"""
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from .dates import parse_when
from .offers import DEAL, NOT_FOOD, clean, fill_dates, find_chain, find_code, make_offer, matching_clause, split_offers

UA = "FoodDealsReader/1.0 (personal daily deal reader)"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


def fetch(url):
    time.sleep(2)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def rss(text):
    for it in ET.fromstring(text.encode("utf-8")).iter("item"):
        get = lambda tag: it.findtext(tag) or ""
        expires = next((c.text for c in it if c.tag.endswith("}expires")), None)
        yield {"title": clean(get("title")), "url": get("link").strip(), "posted": parsedate_to_datetime(get("pubDate")).date(),
               "summary": clean(re.sub(r"The post .*? appeared first.*", "", get("description"), flags=re.S)),
               "tags": [c.text or "" for c in it.findall("category")], "expires": expires and date.fromisoformat(expires[:10])}


def deal(chain, kind, offer, source, url, posted):
    return {"chain": chain, "kind": kind, **offer, "source": source, "url": url, "posted": posted.isoformat()}


def _kind(chain, cfg, default):
    return cfg["chains"][chain][0] if chain in cfg["chains"] else default


# ---------- EatDrinkDeals: chain headlines, updated daily ----------
def eatdrinkdeals(cfg, get=fetch):
    out, cards = [], 0
    for page in ("", "page/2/", "page/3/"):
        for art in re.findall(r"<article\b.*?</article>", get("https://www.eatdrinkdeals.com/" + page), re.S):
            head = re.search(r'<h2 class="entry-title"><a href="([^"]+)"[^>]*>(.*?)</a>', art, re.S)
            day = re.search(r'class="updated">([^<]+)<', art)
            if not head or not day:
                continue
            cards += 1
            title, posted = clean(head[2]), datetime.strptime(day[1].strip(), "%B %d, %Y").date()
            body = re.search(r'<div class="entry-content">(.*?)</div>', art, re.S)
            summary = clean(body[1]) if body else ""
            if ":" not in title:
                continue  # weekday round-ups, not a single chain
            name, headline = title.split(": ", 1) if ": " in title else title.split(":", 1)
            name = re.sub(r"\s+(Deals?|Specials|Coupons)$", "", name.strip())
            if re.search(r"gift card deals|restaurant", name, re.I):
                continue
            chain = find_chain(name, cfg["chains"]) or name
            kind = _kind(chain, cfg, "fast" if "category-fastfoodcoupons" in art or "category-pizza" in art else "sit")
            for text in split_offers(headline):
                when = fill_dates(text, summary, posted)
                out.append(deal(chain, kind, make_offer(text, when, code=find_code(text) or find_code(matching_clause(text, summary)), detail=summary), "EatDrinkDeals", head[1], posted))
    if cards < 20:
        raise ValueError(f"only {cards} posts found; the page layout probably changed")
    return out


# ---------- DealNews: restaurants, DoorDash ----------
def _dealnews(url, cfg, get, only=None):
    out, seen = [], 0
    for it in rss(get(url)):
        seen += 1
        chain = only or find_chain(it["title"], cfg["chains"])
        summary = re.sub(r"\s*(?:Shop|Buy) Now at .*", "", it["summary"])
        code = find_code(summary)
        if not chain or NOT_FOOD.search(it["title"]) or not DEAL.search(it["title"]) or code in cfg["skip_codes"]:
            continue
        text = re.sub(rf"^{re.escape(chain)}\s*(?:[A-Z][a-z]+ 20\d\d )?(?:Promo Code|Dashpass|Dashmart)?\s*(?::|for)?\s*", "", it["title"], flags=re.I)
        when = parse_when(summary, it["posted"])
        placeholder = it["expires"] and (it["expires"] - it["posted"]).days == 90  # DealNews' filler when no end date is known
        when["end"] = when["end"] or (None if placeholder else it["expires"])
        when["weekdays"] = []
        out.append(deal(chain, _kind(chain, cfg, "sit"), make_offer(text or it["title"], when, code=code, detail=summary), "DealNews", it["url"], it["posted"]))
    if not seen:
        raise ValueError("feed was empty")
    return out


def dealnews_restaurants(cfg, get=fetch):
    return _dealnews("https://www.dealnews.com/c377/Home-Garden/Food-Drink/Restaurants/?rss=1", cfg, get)


def dealnews_doordash(cfg, get=fetch):
    found = _dealnews("https://www.dealnews.com/s61024/Door-Dash/?rss=1", cfg, get, only="DoorDash")
    return [d for d in found if d["code"] or "first order" in d["text"].lower()]


# ---------- Slickdeals editors' pages (allowed by robots.txt) ----------
def _article_date(page):
    m = re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d", page[page.find("<h1"):])
    if not m:
        raise ValueError("no date on the page")
    return datetime.strptime(m[0], "%B %d, %Y").date()


def slickdeals_doordash(cfg, get=fetch):
    url = "https://daily.slickdeals.net/stores/doordash-promo-code/"
    page = get(url)
    posted = _article_date(page)
    out = []
    for code, text in re.findall(r"<li>\s*<strong>([A-Za-z0-9]{5,})</strong>:\s*(.*?)</li>", page, re.S):
        text = clean(text)
        out.append(deal("DoorDash", "delivery", make_offer(text, parse_when(text, posted), code=code, detail="Works at select stores only."), "Slickdeals", url, posted))
    for code, text in re.findall(r"standing <strong>([A-Za-z0-9]{5,})</strong> code for (.*?), with", page, re.S):
        out.append(deal("DoorDash", "delivery", make_offer(clean(text), parse_when("", posted), code=code, detail=""), "Slickdeals", url, posted))
    return out


def slickdeals_fastfood(cfg, get=fetch):
    url = "https://daily.slickdeals.net/food/best-fast-food-deals-this-week/"
    page = get(url)
    out, posted = [], _article_date(page)
    for head, body in re.findall(r"<h2[^>]*>(.*?)</h2>(.*?)(?=<h2|$)", page, re.S):
        head = clean(head)
        chain = find_chain(head, cfg["chains"])
        if not chain or ":" not in head or re.search(r"\btoday\b", head, re.I):
            continue
        para = clean(re.split(r"</p>", body)[0])
        text = head.split(":", 1)[1].strip()
        when = parse_when(para, posted)
        when["weekdays"] = parse_when(text, posted)["weekdays"]
        out.append(deal(chain, _kind(chain, cfg, "fast"), make_offer(text, when, code=find_code(para), detail=para[:260].rsplit(" ", 1)[0] + "…"), "Slickdeals", url, posted))
    if not out:
        raise ValueError("no deals found; the page layout probably changed")
    return out


# ---------- News-style feeds ----------
def _feed(url, cfg, get, source, wanted):
    out, seen = [], 0
    for it in rss(get(url)):
        seen += 1
        if not any(re.search(wanted, t, re.I) for t in it["tags"]) or NOT_FOOD.search(it["title"]) or not DEAL.search(it["title"]):
            continue
        chain = find_chain(it["title"], cfg["chains"])
        if not chain:
            continue
        when = parse_when(it["title"], it["posted"])
        if not (when["start"] or when["end"]):
            when = {**parse_when(it["summary"], it["posted"]), "weekdays": when["weekdays"]}
        out.append(deal(chain, _kind(chain, cfg, "sit"), make_offer(it["title"], when, code=find_code(it["summary"]), detail=it["summary"]), source, it["url"], it["posted"]))
    if not seen:
        raise ValueError("feed was empty")
    return out


def hip2save(cfg, get=fetch):
    return _feed("https://hip2save.com/feed/", cfg, get, "Hip2Save", "^restaurant deals")


def triangle(cfg, get=fetch):
    return _feed("https://triangleonthecheap.com/feed/", cfg, get, "Triangle on the Cheap", "^restaurant deal")


# ---------- Grocery weekly ads ----------
STORES = {"Harris Teeter": "harris-teeter", "Publix": "publix", "Lowes Foods": "lowes-foods"}
SKIP_SECTION = re.compile(r"floral|holiday dinner|catering|gift|household|health|beauty|pet|cleaning|personal|baby", re.I)


def _section_note(section):
    if re.search(r"buy (one|1),? get (one|1)", section, re.I):
        return "Buy one, get one free. Price shown is for each."
    if re.search(r"^buy ", section, re.I):
        return f"{section} free. Price shown is for each."
    return "Needs the store's digital coupon." if re.search(r"evic|digital", section, re.I) else section


def weekly_ad(page, store, title, url, posted):
    """Pull the food lines and the worked-out price for each from a weekly-ad article."""
    week = parse_when(title, posted)
    if not week["end"]:
        return []
    start = page.find("<h3")
    text = re.sub(r"<h3[^>]*>(.*?)</h3>", lambda m: "\n## " + clean(m[1]) + "\n", page[start:], flags=re.S)
    text = re.split(r"<h[124]\b|id=\"comments|class=\"comments", text)[0]
    text = re.sub(r"</?(?:p|li|ul|br|div)\b[^>]*>", "\n", text)
    items, section = [], ""
    for line in (clean(x) for x in text.split("\n")):
        if line.startswith("## "):
            section = line[3:]
            continue
        if not line or SKIP_SECTION.search(section):
            continue
        made = re.search(r"makes it (\$[\d.]+|\d+¢)\+? ?ea", line)
        if made and items and line.startswith("(buy"):
            items[-1]["price"] = made[1]
            continue
        if line[0] in "-(" or "$" not in line or re.match(r"thru|exp", line, re.I) or len(line) > 170:
            continue
        half = re.search(r"\((\$[\d.]+)\)( per lb)?", line)
        plain = re.search(r"(\$[\d.]+)( ?(?:per|/) ?lb)?", line)
        price = (half or plain)[1] + (" per lb" if (half or plain)[2] or "per lb" in line else "")
        name = re.split(r",?\s*(?:at )?\$", line)[0]
        items.append({"name": ", ".join(name.split(", ")[:2])[:80].strip(" ,"), "price": price, "section": section})
    out = []
    for i in items:
        if NOT_FOOD.search(i["name"]):
            continue
        o = make_offer(f"{i['name']}: {i['price']}", week, code=None, detail=_section_note(i["section"]))
        value = 40 if re.search(r"buy one", i["section"], re.I) else 32 if re.search(r"buy (two|2) get (two|three|2|3)", i["section"], re.I) else 20
        staple = re.search(r"chicken|beef|pork|steak|egg|milk|butter|cheese|bread|shrimp|bacon|pasta|rice|fruit|berr|apple|vegetable|salad", i["name"], re.I)
        o.update(score=value + (12 if staple else 0), app_only=bool(re.search("evic|digital", i["section"], re.I)))
        out.append(deal(store, "grocery", o, "Southern Savers", url, posted))
    return sorted(out, key=lambda d: -d["score"])[:14]


def groceries(cfg, get=fetch, today=None):
    out, today = [], today or date.today()
    for store, slug in STORES.items():
        ads = 0
        for it in rss(get(f"https://www.southernsavers.com/{slug}/feed/")):
            if (today - it["posted"]).days > 21:
                continue
            if re.search(r"weekly ad|publix ad", it["title"], re.I):
                week = parse_when(it["title"], it["posted"])
                if ads < 2 and week["end"] and week["end"] >= today:
                    ads += 1
                    out += weekly_ad(get(it["url"]), store, it["title"], it["url"], it["posted"])
                continue
            if NOT_FOOD.search(it["title"]) or "$" not in it["title"] and "¢" not in it["title"]:
                continue
            named = find_chain(it["title"], {store: ["grocery"]}) or (store if len([t for t in it["tags"] if t in STORES]) == 1 else None)
            if not named:
                continue
            when = parse_when(it["summary"], it["posted"])
            if not when["end"]:
                continue  # grocery prices change weekly; no end date means we can't trust it
            when["weekdays"] = []
            text = re.sub(rf"\s*(?:\||at {store}).*$", "", it["title"])
            out.append(deal(store, "grocery", make_offer(text, when, code=None, detail=it["summary"]), "Southern Savers", it["url"], it["posted"]))
    return out


# name -> (function, age rule in config, True when old items drop off the feed and must be remembered)
SOURCES = {
    "EatDrinkDeals": (eatdrinkdeals, "default", False),
    "DealNews restaurants": (dealnews_restaurants, "dealnews", False),
    "DealNews DoorDash": (dealnews_doordash, "delivery", False),
    "Slickdeals DoorDash": (slickdeals_doordash, "slickdeals", False),
    "Slickdeals fast food": (slickdeals_fastfood, "slickdeals", False),
    "Hip2Save": (hip2save, "rss", True),
    "Triangle on the Cheap": (triangle, "rss", True),
    "Southern Savers groceries": (groceries, "default", False),
}
