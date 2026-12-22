"""Parser and matching tests. Every notice, name and address here is invented.

Run:  python -m unittest discover -s test
"""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import collect
import foreclosures as fc

HEAD = """MORTGAGE FORECLOSURE SALE
Default having been made in the pay-
ment of the indebtedness secured by that certain mortgage executed by {who}, originally in favor
of Example Bank, on May 2, 2021, recorded in the Office of the Judge of Probate of Baldwin County, Alabama,
in Instrument Number {rec}; the undersigned Example Bank, as Mortgagee, under and by virtue of the power of
sale contained in said mortgage, will sell at public outcry to the highest bidder for cash, in front of the
main entrance of the Courthouse at Bay Minette, Alabama, on {sale}, during the legal hours of sale, """
PROP = """the following described real estate, to-wit: {legal}, according to the plat thereof. Property street address for
informational purposes: {adr}. This property will be sold as is. """
RUN = "December 2-9-16, 2026\n"


def notice(who="Quentin Zebulon Marsh and Odalys Marsh, husband and wife", rec="9000001", sale="January 14, 2027",
           legal="Lot 7, Sample Dunes, Phase One", adr="100 Sample Dunes Dr, Gulf Shores, AL 36542", prop=True, end=RUN):
    return HEAD.format(who=who, rec=rec, sale=sale) + (PROP.format(legal=legal, adr=adr) if prop else "") + end


def read(*issues):
    items = []
    for date, text in issues:
        items += fc.printings(text, {"paper": "Test Paper", "date": date, "url": "https://example.test/a.pdf"}, lambda t, p: 1)
    return fc.repair_dates(fc.combine(items), issues, "2026-12-23")


def parcel(**k):
    p = {"layer": "Gulf Shores parcels", "pin": "1", "pid": "66-01", "owner": "MARSH, QUENTIN ZEBULON & ODALYS", "mail": ["9 FAR AWAY RD"],
         "mailCity": "TULSA", "mailState": "OK", "mailZip": "74103", "site": "100 SAMPLE DUNES DR", "area": "Gulf Shores",
         "subdivision": "SAMPLE DUNES SUB PH 1", "value": 500000, "acres": 0.2, "homestead": None, "flood": "AE", "prevOwner": "",
         "lon": -87.7, "lat": 30.25, "legal": "LOT 7 SAMPLE DUNES PH 1", "lot": "7"}
    p.update(k)
    return p


AS_OF = dt.date(2026, 12, 23)


class Parsing(unittest.TestCase):
    def test_fields(self):
        r, = read(("2026-12-02", notice()))
        self.assertEqual((r["saleDate"], r["zip"], r["lienType"]), ("2027-01-14", "36542", "Mortgage"))
        self.assertEqual(r["address"], "100 Sample Dunes Dr, Gulf Shores, AL 36542")
        self.assertIn("Lot 7, Sample Dunes", r["legal"])

    def test_same_notice_across_weeks_is_one_record(self):
        self.assertEqual(len(read(("2026-12-02", notice()), ("2026-12-09", notice()), ("2026-12-16", notice()))), 1)

    def test_other_openings_are_found(self):
        for opening in ("Default having being made in the payment", "Default having been made in payment"):
            t = notice().replace("Default having been made in the pay-\nment", opening)
            self.assertIn(opening, t)
            self.assertEqual(len(read(("2026-12-02", t))), 1, opening)

    def test_two_units_foreclosed_by_one_association_stay_apart(self):
        def lien(unit, owner):
            return ("Default having been made in payment of association dues, charges and assessments of the Sample Towers Condominium "
                    f"Association, Inc., by {owner}, the owner of the property described herein, under its Declaration in Instrument #700001, "
                    "will sell at public outcry for cash at the Courthouse in Bay Minette on January 14, 2027, the following described real "
                    f"property to wit: Unit {unit}, Sample Towers, a condominium. The property address is {unit} Beach Blvd, Gulf Shores, AL 36542. " + RUN)
        r = read(("2026-12-02", lien(16, "Philippa Oakhurst") + lien(17, "Thaddeus Quillfeather")))
        self.assertEqual(len(r), 2)
        self.assertEqual({x["lienType"] for x in r}, {"Condo or owners' association lien"})

    def test_a_notice_that_nothing_names_is_still_counted(self):
        t = ("Default having been made of the terms of the assessments or charges due by the lien of Sample Woods Owners, Inc., public notice is given to all persons "
             "that the lots will be sold at public outcry at the Courthouse in Bay Minette on January 14, 2027, to wit: Lots 3 and 4, Sample Woods. " + RUN)
        cut = t[:t.index("to wit")] + "INVITATION TO BID "
        self.assertEqual(len(read(("2026-12-02", cut), ("2026-12-09", t))), 1)

    def test_a_later_printing_with_a_later_date_means_postponed(self):
        r, = read(("2026-12-02", notice(sale="December 21, 2026")), ("2026-12-16", notice(sale="January 21, 2027")))
        self.assertEqual((r["saleDate"], r["postponed"]), ("2027-01-21", True))

    def test_postponement_of_another_sale_is_ignored(self):
        """The column runs on into the tail of a different notice, with no heading between them."""
        t = notice(sale="January 12, 2027", end="") + "The public sale was postponed on 12/28/2026, by public announcement. The foreclosure sale shall be held on the 01/21/2027 at the Courthouse. "
        r, = read(("2026-12-02", t))
        self.assertEqual((r["saleDate"], r["postponed"]), ("2027-01-12", False))

    def test_two_mortgages_naming_the_same_registry_stay_apart(self):
        mers = "Mortgage Electronic Registration Systems, Inc., as mortgagee, as nominee for Example Lending"
        a = notice(rec="9000001").replace("executed by", f"executed to {mers} on May 2, 2021, by")
        b = notice(rec="9000002", who="Philippa Oakhurst, a single woman", adr="200 Other Ln, Foley, AL 36535").replace(
            "executed by", f"executed to {mers} on May 2, 2021, by")
        self.assertEqual(len(read(("2026-12-02", a + b))), 2)

    def test_one_borrower_with_two_mortgages_is_two_records(self):
        self.assertEqual(len(read(("2026-12-02", notice(rec="9000001") + notice(rec="9000002", legal="Lot 9, Sample Dunes", adr="104 Sample Dunes Dr, Gulf Shores, AL 36542")))), 2)

    def test_property_cut_off_one_week_is_filled_from_another(self):
        cut = notice(prop=False, end="\nINVITATION TO BID\nSealed bids will be received at 55 Wrong St, Daphne, AL 36526\n")
        r, = read(("2026-12-02", cut), ("2026-12-09", notice()))
        self.assertIn("36542", r["address"])

    def test_text_after_the_column_break_is_not_used(self):
        cut = notice(prop=False, end="\nNOTICE OF PUBLIC HEARING commonly known as 55 Wrong St, Daphne, AL 36526\n")
        r, = read(("2026-12-02", cut))
        self.assertIsNone(r.get("address"))

    def test_misprinted_past_sale_date_is_not_shown(self):
        r, = read(("2026-12-02", notice(sale="January 14, 2026")))
        self.assertIsNone(r["saleDate"])
        self.assertTrue(r["saleDateUnclear"])

    def test_postponement_in_the_notice(self):
        t = notice(end="The sale provided for hereinabove was postponed on 01/14/2027, by public announcement. Said foreclosure sale shall be held on the 18th day of February, 2027, at the courthouse. ")
        r, = read(("2026-12-02", t))
        self.assertEqual((r["saleDate"], r["postponed"]), ("2027-02-18", True))

    def test_cut_off_postponement_is_joined_by_its_old_date(self):
        loose = "\nHELP WANTED\nThe mortgage foreclosure sale of November 30, 2026, has been postponed until January 7, 2027, during the legal hours of sale.\n"
        r, = read(("2026-12-02", notice(sale="November 30, 2026", end="\nINVITATION TO BID\n") + loose))
        self.assertEqual((r["saleDate"], r["postponed"]), ("2027-01-07", True))

    def test_two_possible_new_dates_leave_the_date_unclear(self):
        loose = ("The foreclosure sale of November 30, 2026, has been postponed until January 7, 2027, during the legal hours. "
                 "The foreclosure sale of November 30, 2026, has been postponed until January 21, 2027, during the legal hours. ")
        r, = read(("2026-12-02", notice(sale="November 30, 2026", end="\nINVITATION TO BID\n") + loose))
        self.assertIsNone(r["saleDate"])


class Matching(unittest.TestCase):
    def lead(self, parcels, **k):
        r, = read(("2026-12-02", notice(**k)))
        return collect.foreclosure_lead(r, parcels, AS_OF)

    def test_lot_match_keeps_mail_when_owner_is_the_borrower(self):
        l = self.lead([parcel(), parcel(pin="2", lot="8", legal="LOT 8 SAMPLE DUNES PH 1", site="102 SAMPLE DUNES DR", owner="SOMEONE ELSE")])
        self.assertEqual((l["matchConfidence"], l["property"]["pin"], l["ownerOutOfState"]), ("Lot or unit", "1", True))
        self.assertEqual(l["property"]["mailZip"], "74103")

    def test_new_owner_on_the_roll_means_no_mailing_address(self):
        l = self.lead([parcel(owner="NEWCOMER, TESS")])
        self.assertFalse(l["rollMatchesBorrower"])
        self.assertEqual((l["property"]["mail"], l["property"]["mailZip"], l["ownerOutOfState"]), ([], "", False))

    def test_condo_unit_not_on_the_roll_gives_the_building_only(self):
        units = [parcel(pin=str(i), lot=str(i), legal=f"UNIT {i} SAMPLE TOWERS CONDO", site="900 BEACH BLVD", subdivision="SAMPLE TOWERS CONDO", owner="A B C") for i in (1, 2)]
        l = self.lead(units, legal="Unit 44, Sample Towers, a condominium", adr="900 Beach Blvd, 44, Gulf Shores, AL 36542")
        self.assertEqual(l["matchConfidence"], "Building")
        self.assertIsNone(l["property"]["value"])
        self.assertIsNone(l["property"]["pin"])

    def test_lot_number_with_another_street_number_is_not_a_match(self):
        l = self.lead([parcel(site="555 ELSEWHERE AVE", owner="NEWCOMER, TESS")])
        self.assertIsNone(l["matchConfidence"])

    def test_printed_parcel_number_without_the_county_code(self):
        t = notice(legal="Commencing at the Northwest corner of Section 9, thence East", adr="").replace("Property street address for\ninformational purposes: .", "Parcel ID: 55-07-36-0-000-999.001 .")
        r, = read(("2026-12-02", t))
        self.assertEqual(r["taxId"], "55-07-36-0-000-999.001")
        l = collect.foreclosure_lead(r, [parcel(pid="05-55-07-36-0-000-999.001"), parcel(pin="2", pid="05-55-07-36-0-000-999.002")], AS_OF)
        self.assertEqual((l["matchConfidence"], l["property"]["pin"]), ("Parcel number", "1"))

    def test_a_compass_letter_is_not_a_shared_street_name(self):
        l = self.lead([parcel(site="301 SAMPLE AVE E", owner="NEWCOMER, TESS", subdivision="", legal="", lot="")], adr="301 E Invented St, Foley, AL 36535", legal="Lot 3, Other Place")
        self.assertIsNone(l["matchConfidence"])

    def test_condo_unit_with_letters_inside(self):
        self.assertEqual(collect.lot_and_name("Unit 6F5, Sample Towers, a condominium")[0], "6F5")

    def test_one_word_subdivision_does_not_match_a_longer_name(self):
        l = self.lead([parcel(site="0 INVENTED WAY", owner="VILLAGE OWNERS ASSN", subdivision="VILLAGE OF SAMPLE", legal="LOT 7 VILLAGE OF SAMPLE")], legal="Lot 7, The Village, Unit 2", adr="4 Sample Way, Elberta, AL 36530")
        self.assertIsNone(l["matchConfidence"])

    def test_a_notice_from_the_north_of_the_county_never_gets_a_beach_parcel(self):
        l = self.lead([parcel(site="0 SAMPLE DUNES DR")], adr="100 Sample Dunes Dr, Daphne, AL 36526")
        self.assertIsNone(l["matchConfidence"])

    def test_owner_occupied_when_the_street_is_spelled_differently(self):
        self.assertTrue(self.lead([parcel(site="100 SAMPLE DUNES CT", mail=["100 SAMPLE DUNES COURT"], mailState="AL")])["ownerOccupied"])

    def test_no_borrower_or_owner_name_in_the_lead(self):
        for owner in ("MARSH, QUENTIN ZEBULON & ODALYS", "NEWCOMER, TESS"):
            text = json.dumps(self.lead([parcel(owner=owner)])).upper()
            for name in ("QUENTIN", "ZEBULON", "ODALYS", "MARSH", "NEWCOMER", "TESS"):
                self.assertNotIn(name, text)

    def test_grades(self):
        near = self.lead([parcel()])
        self.assertIn(collect.score_foreclosure(near)[1], "AB")
        far = self.lead([], adr="1 Inland Rd, Daphne, AL 36526", legal="Lot 1, Inland Oaks")
        self.assertIn(collect.score_foreclosure(far)[1], "CD")

    def test_a_sale_within_a_week_is_never_a_or_b(self):
        self.assertIn(collect.score_foreclosure(self.lead([parcel(value=900000)], sale="December 28, 2026"))[1], "CD")

    def test_more_time_before_the_sale_scores_higher(self):
        a = collect.score_foreclosure(self.lead([parcel()], sale="December 28, 2026"))[0]
        b = collect.score_foreclosure(self.lead([parcel()], sale="January 28, 2027"))[0]
        self.assertGreater(b, a)


class Page(unittest.TestCase):
    def test_grade_follows_the_calendar_and_agrees_with_the_collector(self):
        """Runs rescore() from the page in node, for one lead on a range of days."""
        import re
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        src = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        fn = re.search(r"const rescore = .*?\n  \};", src, re.S).group(0)
        r, = read(("2026-12-02", notice()))
        leads = [collect.foreclosure_lead(r, [parcel()], dt.date.fromisoformat(r["saleDate"]) - dt.timedelta(days=n)) for n in (40, 29, 13, 6, 0)]
        want = [list(collect.score_foreclosure(l)[:2]) for l in leads]
        start = [dict(l, score=0, grade="?", ruleIds=collect.score_foreclosure(leads[0])[2]) for l in leads]
        js = ("const CORE=new Set(['Orange Beach','Gulf Shores','Fort Morgan']);const RULE={};"
              f"{json.dumps(collect.FC_RULES)}.forEach(f=>f.rules.forEach(r=>RULE[r.id]=r));const META={{grades:{json.dumps(collect.GRADES)}}};let day;const daysTo=()=>day;{fn}"
              f"const L={json.dumps(start)};const out=L.map(l=>{{day=l.daysToSale;rescore(l);return [l.score,l.grade]}});day=-1;rescore(L[0]);console.log(JSON.stringify([out,L[0].grade]))")
        got = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got, [want, "D"])


class Built(unittest.TestCase):
    """Checks on the real pull. Skipped on a fresh clone, where data/ does not exist."""

    def setUp(self):
        f = ROOT / "data" / "leads.json"
        if not f.exists():
            self.skipTest("no data/leads.json")
        self.d = json.loads(f.read_text(encoding="utf-8"))

    def test_shape(self):
        known = {r["id"] for t in ("rules", "fcRules") for f in self.d["meta"][t] for r in f["rules"]}
        ids = [l["id"] for l in self.d["leads"]]
        self.assertEqual(len(ids), len(set(ids)))
        for l in self.d["leads"]:
            self.assertTrue(set(l["ruleIds"]) <= known)
            if l["leadType"] == "foreclosure":
                self.assertFalse({"owner", "prevOwner"} & set(l["property"] or {}))
                self.assertFalse([k for k in l if k.startswith("_")])
                self.assertNotRegex(json.dumps(l["property"] or {}), r"(?i)owner\"")
                self.assertTrue(l["saleDate"] is None or l["saleDate"] >= self.d["meta"]["asOf"])

    def test_no_real_borrower_name_in_foreclosure_leads(self):
        """Reads the names back out of the cached issues and looks for each one in the leads."""
        import hashlib
        text = json.dumps([l for l in self.d["leads"] if l["leadType"] == "foreclosure"]).upper()
        tried = 0
        for e in self.d["meta"]["editions"]:
            f = ROOT / ".cache" / (hashlib.sha1(e["url"].encode()).hexdigest()[:16] + ".txt")
            if not f.exists():
                self.skipTest("no cached issues")
            for p in fc.printings(f.read_text(encoding="utf-8"), e, lambda t, i: 1):
                who = " ".join((fc.borrower(p["text"]) or "").upper().split()[:3])
                if len(who) > 9:
                    tried += 1
                    self.assertFalse(who in text, "a borrower name is in the leads")
        self.assertGreater(tried, 50)


if __name__ == "__main__":
    unittest.main()
