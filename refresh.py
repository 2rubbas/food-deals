"""Collect today's deals and write site/deals.js.   Run: python refresh.py"""
import json
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dealfinder.dates import status
from dealfinder.offers import same_offer
from dealfinder.sources import SOURCES

ROOT = Path(__file__).parent
OUT = ROOT / "site" / "deals.js"
STATE = ROOT / "data" / "last_good.json"


def usable(d, today, cfg, rule):
    """Drop anything ended, or with no end date and too old to trust."""
    if status(d, today) == "expired":
        return False
    if d["end"] or (d["start"] and d["start"] > today.isoformat()):
        return True
    limits = cfg["max_age_days_without_end_date"]
    return (today - date.fromisoformat(d["posted"])).days <= limits.get(rule, limits["default"])


def collect(cfg, today, state, sources=SOURCES):
    """Ask every source. One that fails keeps its last good deals for a few days and is reported."""
    deals, report, new_state = [], [], {}
    for name, (fn, rule, remember) in sources.items():
        old = state.get(name, {"checked": None, "deals": []})
        try:
            found, checked, error = fn(cfg), today.isoformat(), None
            if remember:
                urls = {d["url"] for d in found}
                found += [d for d in old["deals"] if d["url"] not in urls]
        except Exception as e:  # any one site breaking must not stop the rest
            checked, error = old["checked"], f"{type(e).__name__}: {e}"[:160]
            fresh = checked and (today - date.fromisoformat(checked)).days <= cfg["failed_source_keep_days"]
            found = old["deals"] if fresh else []
        found = [d for d in found if usable(d, today, cfg, rule)]
        new_state[name] = {"checked": checked, "deals": found}
        report.append({"name": name, "ok": error is None, "count": len(found), "last_good": checked, "error": error})
        deals += found
    return deals, report, new_state


def group(deals, cfg, today):
    """One card per chain, best offer first, repeats across sites merged."""
    chains = {}
    for d in sorted(deals, key=lambda d: -d["score"]):
        card = chains.setdefault(d["chain"], {"chain": d["chain"], "kind": d["kind"], "near": d["chain"] not in cfg["not_near_me"], "link": cfg["links"].get(d["chain"]), "offers": []})
        offer = {k: v for k, v in d.items() if k not in ("chain", "kind")}
        age = (today - date.fromisoformat(d["posted"])).days
        offer["unconfirmed"] = d["kind"] == "delivery" and age > cfg["code_unconfirmed_after_days"]
        if offer["unconfirmed"]:
            offer["score"] -= 30
        twin = next((o for o in card["offers"] if same_offer(o, offer)), None)
        if twin:
            twin["also"] = sorted((set(twin.get("also", [])) | {d["source"]}) - {twin["source"]})
            twin["end"] = twin["end"] or offer["end"]
            twin["start"] = twin["start"] or offer["start"]
            twin["unconfirmed"] = twin["unconfirmed"] and offer["unconfirmed"]
        else:
            card["offers"].append(offer)
    for card in chains.values():
        card["offers"].sort(key=lambda o: -o["score"])
    return sorted(chains.values(), key=lambda c: -c["offers"][0]["score"])


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo(cfg["timezone"]))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    deals, report, new_state = collect(cfg, now.date(), state)
    for r in report:
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['name']:28}{r['count']:4} deals  {r['error'] or ''}")
    if not deals:
        sys.exit("No deals from any source. Kept yesterday's page.")
    cards = group(deals, cfg, now.date())
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(new_state, ensure_ascii=False, indent=1), encoding="utf-8")
    page_data = json.dumps({"updated": now.isoformat(timespec="minutes"), "area": cfg["area"], "sources": report, "chains": cards}, ensure_ascii=False, indent=1)
    OUT.write_text("window.DEALS = " + page_data + ";\n", encoding="utf-8")
    print(f"{sum(len(c['offers']) for c in cards)} offers from {len(cards)} places")


if __name__ == "__main__":
    main()
