"""Run: python -m unittest discover tests     (wording below is copied from real posts)"""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from dealfinder.dates import parse_when, status
from dealfinder.offers import fill_dates, find_code, same_offer, split_offers
from dealfinder.sources import _dealnews, eatdrinkdeals, weekly_ad
from refresh import collect, group

CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
D = date
POSTED, TODAY = D(2026, 12, 27), D(2026, 12, 28)


def span(text, ref=POSTED):
    w = parse_when(text, ref)
    return w["start"], w["end"], w["weekdays"]


class Dates(unittest.TestCase):
    def test_real_wording(self):
        for text, want in {
            "Free Smoothie With Food Through Jan. 3": (None, D(2027, 1, 3), []),
            "Free Drinks Dec. 28-30": (D(2026, 12, 28), D(2026, 12, 30), []),
            "20% Off & Double Points Dec. 30-Jan. 1": (D(2026, 12, 30), D(2027, 1, 1), []),
            "Publix Weekly Ad: 12/26-1/1": (D(2026, 12, 26), D(2027, 1, 1), []),
            "31% Off Scoops Dec. 31 For Rewards Members": (D(2026, 12, 31), D(2026, 12, 31), []),
            "Free Toast On New Year's Eve": (D(2026, 12, 31), D(2026, 12, 31), []),
            "$4.99 Burger Returns Dec. 29": (D(2026, 12, 29), None, []),
            "$29 Bubbles & Bites All January": (D(2027, 1, 1), D(2027, 1, 31), []),
            "BOGO Tuesdays": (None, None, [1]),
            "On Wednesday, December 30, 2026, get one free": (D(2026, 12, 30), D(2026, 12, 30), []),
            "The code is valid through December 31.": (None, D(2026, 12, 31), []),
            "$8 QPC Meal": (None, None, []),
        }.items():
            with self.subTest(text):
                self.assertEqual(span(text), want)

    def test_january_post_about_december_is_last_year(self):
        self.assertEqual(span("Free Fries Through Dec. 31", D(2027, 1, 2))[1], D(2026, 12, 31))

    def test_status_flips_the_day_after(self):
        o = {"start": None, "end": "2026-12-28"}
        self.assertEqual([status(o, D(2026, 12, d)) for d in (28, 29)], ["live", "expired"])


class Offers(unittest.TestCase):
    def test_one_headline_two_end_dates(self):
        self.assertEqual(split_offers("Free Entree Through Dec. 27, Free Dessert"), ["Free Entree Through Dec. 27", "Free Dessert"])

    def test_non_deals_and_gift_cards_dropped(self):
        self.assertEqual(split_offers("Patty Melts And Protein Shakes Dec. 28"), [])
        self.assertEqual(split_offers("$30 Bonus With $100 Cards, $7 Martini Mondays"), ["$7 Martini Mondays"])

    def test_end_date_borrowed_from_the_right_clause(self):
        subway = "Subway gives you a free Footlong with a $50 gift card through Dec. 31, plus buy 2 Footlongs, get 1 free through Dec. 22…"
        self.assertEqual(fill_dates("BOGO Footlongs", subway, POSTED)["end"], D(2026, 12, 22))
        habit = "Habit Burger & Grill has a free Grilled Chicken Sandwich with an $8 order good through Dec. 29 and more deals."
        self.assertEqual(fill_dates("Free Chicken Sandwich", habit, POSTED)["end"], D(2026, 12, 29))

    def test_codes(self):
        self.assertEqual(find_code("$5.99 Small Subs With 599SUB Through Dec. 31"), "599SUB")
        self.assertEqual(find_code("Alfredo with code NewYear26, plus"), "NewYear26")
        self.assertIsNone(find_code("no code needed at checkout"))

    def test_same_deal_two_sites(self):
        a, b = {"text": "Single ShackBurger: Buy one get one free", "source": "A"}, {"text": "ShackBurger BOGO", "source": "B"}
        self.assertTrue(same_offer(a, b))
        self.assertFalse(same_offer({"text": "Salsa: $2.74", "source": "A"}, {"text": "Salad: $2.74", "source": "A"}))


class Sources(unittest.TestCase):
    def test_dealnews_90_day_filler_is_not_an_end_date(self):
        item = ('<item><title>KFC Bowl Combos: Buy one get one free</title><link>http://x</link><description>Nice.</description>'
                '<pubDate>Wed, 23 Dec 2026 09:00:00 -0500</pubDate><d:expires>{}T00:00:00</d:expires></item>')
        for given, want in (("2027-03-23", None), ("2027-01-10", "2027-01-10")):
            xml = f'<rss xmlns:d="urn:d"><channel>{item.format(given)}</channel></rss>'
            self.assertEqual(_dealnews("u", CFG, lambda u: xml)[0]["end"], want)

    def test_changed_layout_is_an_error_not_an_empty_day(self):
        with self.assertRaises(ValueError):
            eatdrinkdeals(CFG, get=lambda u: "<html>Security check</html>")

    def test_weekly_ad_prices(self):
        page = ("<h1>x</h1><h3>Buy Two Get One</h3><p>Barilla Pasta, 12 oz., $2.19<br>(buy (3), makes it $1.46 ea.)</p>"
                "<h3>Buy One Get Ones</h3><p>Publix Salsa, 14 oz, at $5.49 ($2.74)<br>-$1 off Salsa coupon</p><h3>Floral</h3><p>Orchid, $17</p>")
        got = [o["text"] for o in weekly_ad(page, "Publix", "Publix Weekly Ad: 12/26-1/1", "u", POSTED)]
        self.assertEqual(sorted(got), ["Barilla Pasta, 12 oz.: $1.46", "Publix Salsa, 14 oz: $2.74"])


class Refresh(unittest.TestCase):
    def deal(self, **k):
        return {"chain": "KFC", "kind": "fast", "text": "Free thing", "start": None, "end": None, "weekdays": [], "code": None,
                "score": 50, "source": "A", "url": "u", "posted": "2026-12-27", **k}

    def broken(self, cfg):
        raise OSError("403")

    def test_broken_source_keeps_recent_deals_then_lets_go(self):
        keep, gone = self.deal(end="2027-01-05"), self.deal(text="Old", end="2026-12-27")
        state = {"S": {"checked": "2026-12-27", "deals": [keep, gone]}}
        deals, report, _ = collect(CFG, TODAY, state, {"S": (self.broken, "default", False), "T": (lambda c: [self.deal()], "default", False)})
        self.assertEqual([d["text"] for d in deals], ["Free thing", "Free thing"])  # other source still ran, ended deal gone
        self.assertFalse(report[0]["ok"])
        later, _, _ = collect(CFG, D(2027, 1, 1), state, {"S": (self.broken, "default", False)})
        self.assertEqual(later, [])

    def test_undated_deals_age_out(self):
        one = {"S": (lambda c: [self.deal(posted="2026-12-10")], "default", False)}
        self.assertEqual(collect(CFG, TODAY, {}, one)[0], [])

    def test_old_doordash_codes_flagged_and_ranked_last(self):
        old = self.deal(chain="DoorDash", kind="delivery", text="35% off", code="BEEF50", end="2026-12-31", posted="2026-02-11", score=60)
        new = self.deal(chain="DoorDash", kind="delivery", text="40% off", code="NEW40", posted="2026-12-23", score=40)
        offers = group([old, new], CFG, TODAY)[0]["offers"]
        self.assertEqual([(o["code"], o["unconfirmed"]) for o in offers], [("NEW40", False), ("BEEF50", True)])

    def test_every_place_has_a_secure_official_link(self):
        self.assertEqual([c for c in CFG["chains"] if not CFG["links"].get(c, "").startswith("https://")], [])
        cards = group([self.deal(chain="KFC"), self.deal(chain="Some New Place")], CFG, TODAY)
        self.assertEqual({c["chain"]: c["link"] for c in cards}, {"KFC": "https://www.kfc.com/", "Some New Place": None})


if __name__ == "__main__":
    unittest.main()
