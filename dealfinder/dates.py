"""Works out when an offer starts and ends from the words describing it."""
import calendar
import re
from datetime import date

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?(?!\d|[%/-]?\s*(?:pc|piece|pack|oz))"
YEAR = r"(?:,?\s*(20\d\d))?"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
END = r"(?:through|thru|until|till|ends?|ending|expires?|valid until|good through|now through|by|exp)"
LAUNCH = r"\b(returns?|returning|starts?|starting|begins?|beginning|coming|launch(?:es)?|debuts?|new|is back|arrives?)\b"


def _month(name):
    return MONTHS[name[:3].lower()]


def _make(year, month, day, ref):
    """No year given? Pick the one that puts the date closest to when it was posted."""
    month, day = int(month), int(day)
    years = [int(year)] if year else [ref.year - 1, ref.year, ref.year + 1]
    found = []
    for y in years:
        try:
            found.append(date(y, month, day))
        except ValueError:
            pass
    return min(found, key=lambda d: abs((d - ref).days)) if found else None


def parse_when(text, ref):
    """Return {start, end, weekdays}. Anything not stated is None or []."""
    t = text.lower().replace("–", "-").replace("—", "-")
    out = {"start": None, "end": None, "weekdays": weekdays(t)}

    # Dec. 28-30   Dec. 30-Jan. 1   12/26-1/1
    m = re.search(rf"\b{MON}\s*{DAY}\s*(?:-|to|through|thru)\s*(?:{MON}\s*)?{DAY}{YEAR}\b", t)
    if m:
        end = _make(m[5], _month(m[3] or m[1]), m[4], ref)
        start = _make(None, _month(m[1]), m[2], end or ref)
        if start and end and start <= end:
            return {**out, "start": start, "end": end}
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\s*-\s*(\d{1,2})/(\d{1,2})\b", t)
    if m:
        start, end = _make(None, m[1], m[2], ref), _make(None, m[3], m[4], ref)
        if start and end and start <= end:
            return {**out, "start": start, "end": end}

    # through Jan. 3 / ends December 31, 2026 / thru 1/12
    m = re.search(rf"\b{END}\s*:?\s*(?:\w+day,?\s*)?{MON}\s*{DAY}{YEAR}\b", t)
    if m:
        out["end"] = _make(m[3], _month(m[1]), m[2], ref)
        return out
    m = re.search(rf"\b{END}\s*:?\s*(\d{{1,2}})/(\d{{1,2}})(?:/(\d{{2,4}}))?\b", t)
    if m:
        year = m[3] and (m[3] if len(m[3]) == 4 else "20" + m[3])
        out["end"] = _make(year, m[1], m[2], ref)
        return out

    if re.search(r"\btoday only\b", t):
        return {**out, "start": ref, "end": ref}

    # one date on its own: a one-day deal, unless the words say something is launching
    day = None
    m = re.search(rf"\b{MON}\s*{DAY}{YEAR}\b", t)
    if m:
        day = _make(m[3], _month(m[1]), m[2], ref)
    elif re.search(r"\bnew year'?’?s eve\b", t):
        day = _make(None, 12, 31, ref)
    elif re.search(r"\bnew year'?’?s day\b", t):
        day = _make(None, 1, 1, ref)
    else:
        m = re.search(r"\bon (\d{1,2})/(\d{1,2})\b", t)
        if m:
            day = _make(None, m[1], m[2], ref)
    if day:
        launch = re.search(LAUNCH, re.sub(r"\bnew year\S*", "", t))
        return {**out, "start": day, "end": None if launch else day}

    # All January / In January
    m = re.search(rf"\b(?:all|in)\s+{MON}(?!\w)(?!\s*\d)", t)
    if m:
        start = _make(None, _month(m[1]), 1, ref)
        last = calendar.monthrange(start.year, start.month)[1]
        return {**out, "start": start, "end": start.replace(day=last)}
    return out


def weekdays(text):
    """'BOGO Tuesdays', 'Moe Monday', 'every Wednesday' -> [1], [0], [2]"""
    t = re.sub(r"\b\w+day,?\s+(?=" + MON + r"\s*\d)", "", text.lower())
    found = {i for i, d in enumerate(WEEKDAYS) if re.search(rf"\b{d}s?\b", t)}
    return sorted(found)


def status(offer, today):
    """live / upcoming / expired for an offer holding ISO date strings."""
    start = date.fromisoformat(offer["start"]) if offer.get("start") else None
    end = date.fromisoformat(offer["end"]) if offer.get("end") else None
    if end and end < today:
        return "expired"
    if start and start > today:
        return "upcoming"
    return "live"

