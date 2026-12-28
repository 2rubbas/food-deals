"""Turns headlines into offers, names the chain, and ranks them."""
import html
import re

from .dates import parse_when

DEAL = re.compile(r"[$¢%]|\bfree\b|\bbogo\b|\bb\dg\d\b|buy (?:one|two|1|2)|\bhalf\b|\boff\b|1/2|\bcents?\b|happy hour", re.I)
NOT_FOOD = re.compile(r"\b(cigar|gift cards? at|soap|cleaner|diaper|hoodie|calendar|ornament|toilet|detergent|lysol|for dogs|"
                      r"wine club|giveaway|sweepstakes|napkins?|cough|vitamins?|shampoo|dog|cat|pet|printables|meal plans?|medicine|beauty|"
                      r"flower|electronics|lyft|send as a gift|full moon)\b", re.I)
GIFT = re.compile(r"gift ?cards?|e-?gift|bonus cards?|\$\d+ bonus|\$\d+ cards|bonus bucks|\$\d+ reward with", re.I)

POINTS = re.compile(r"with [\d,]+ (?:points|crumbs|stars)", re.I)
STOP = {"with", "free", "bogo", "deal", "deals", "through", "only", "order", "purchase", "buy", "one", "get", "for", "the", "any", "off", "and", "new"}


def clean(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s*\[?(?:…|\.\.\.)\]?\s*$", "…", s).strip()


def find_chain(text, chains):
    """Earliest chain named in the text wins."""
    low, best = clean(text).lower(), None
    for name, spec in chains.items():
        for word in [name.lower()] + [clean(a) for a in spec[1:]]:
            m = re.search(rf"(?<![a-z]){re.escape(word)}", low)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), name)
    return best[1] if best else None


def split_offers(headline):
    """'Free Drinks Dec. 28-30, Free Cookie Dec. 31' -> two offers"""
    parts = []
    for p in re.split(r",\s+(?!20\d\d)", headline):
        if parts and re.match(r"(?:plus|and|with|for)\b", p, re.I):
            parts[-1] += ", " + p
        else:
            parts.append(p)
    return [p.strip(" .!") for p in parts if DEAL.search(p) and not GIFT.search(p) and not POINTS.search(p)]


def _keys(text):
    keys = re.findall(r"\$\d+(?:\.\d+)?|\d+%", text)
    if re.search(r"\bbogo\b|\bbuy (?:one|two|\d)\b.{0,40}\bget (?:one|two|\d)\b|free .{3,40} when (?:they|you) buy", text, re.I):
        keys.append("bogo")
    return keys


def fill_dates(offer_text, summary, ref):
    """Use the headline's own dates; otherwise borrow from the matching bit of the summary."""
    when = parse_when(offer_text, ref)
    clause = matching_clause(offer_text, summary)
    if when["start"] or when["end"] or when["weekdays"] or not clause:
        return when
    return parse_when(clause, ref)


def matching_clause(offer_text, summary):
    """The part of the summary that talks about this offer, or ''."""
    keys = _keys(offer_text)
    for clause in re.split(r",\s+(?!20\d\d|get\b)|(?<!Dec)(?<!Jan)\. (?=[A-Z])|\bplus\b|;", summary):
        if keys and keys[0] in _keys(clause):
            return clause
        if not keys and re.search(r"\bfree\b", offer_text + "|" + clause, re.I) and "free" in clause.lower() and _words(offer_text) & _words(clause):
            return clause
    return ""


def _words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower())} - STOP


def find_code(text):
    m = re.search(r"\bcodes?:?\s+[\"“]?([A-Z0-9]*[A-Z][A-Z0-9]{3,}|[A-Za-z]+\d+[A-Za-z0-9]*)\b", text)
    if not m:
        m = re.search(r"[Ww]ith ([A-Z]*\d+[A-Z]+[A-Z0-9]*|[A-Z]{3,}\d+)\b", text)
    return m[1] if m and m[1] not in {"BOGO"} else None


def make_offer(text, when, **extra):
    iso = lambda d: d.isoformat() if d else None
    offer = {"text": clean(text), "start": iso(when["start"]), "end": iso(when["end"]), "weekdays": when["weekdays"], **extra}
    offer["app_only"] = bool(re.search(r"\b(app|rewards?|perks|members?)\b", offer["text"] + " " + offer.get("detail", ""), re.I))
    offer["score"] = score(offer)
    return offer


def score(o):
    """Bigger = better deal. Plain rules, so it is easy to see why something ranked."""
    t = o["text"].lower()
    s = 20
    if re.search(r"\bfree\b", t):
        s += 35
    if re.search(r"\bbogo\b|buy one,? get one|b1g1", t) and "50%" not in t:
        s += 35
    pct = [int(p) for p in re.findall(r"(\d+)%", t)]
    if pct:
        s += min(max(pct), 60) // 2
    if re.search(r"\bhalf\b|1/2", t):
        s += 25
    if "¢" in t or re.search(r"\b\d+ cents\b", t):
        s += 45
    money = [float(p) for p in re.findall(r"\$(\d+(?:\.\d+)?)", t)]
    if money and not re.search(r"\boff\b", t):
        s += 25 if min(money) <= 3 else 18 if min(money) <= 6 else 8 if min(money) <= 10 else 0
    spend = re.search(r"with \$(\d+)|\$(\d+)\+? (?:order|purchase)", t)
    if spend and int(spend[1] or spend[2]) >= 20:
        s -= 20
    if re.search(r"first order|new customers?", t + o.get("detail", "").lower()):
        s -= 15
    if o.get("end") or o.get("weekdays"):
        s += 5
    return s


def same_offer(a, b):
    """The same deal reported by two sites."""
    ka, kb = set(_keys(a["text"])), set(_keys(b["text"]))
    if a.get("code") and a.get("code") == b.get("code"):
        return True
    if ka != kb or not ka:
        return clean(a["text"]).lower() == clean(b["text"]).lower()
    if a.get("source") == b.get("source"):
        return False  # one site listing two things means they are two things
    return bool(_words(a["text"]) & _words(b["text"]))
