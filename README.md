# Everything Beach: Listing Lead Desk

A password-protected dashboard of two kinds of public notice in Baldwin County, Alabama, matched to Gulf Shores, Orange Beach and Fort Morgan property records and scored as listing leads for [Everything Beach](https://everythingbeach.com/):

- **Probate estates.** Inherited vacation homes are often sold, frequently by heirs who live out of state. The dashboard shows who died, the beach property, where the tax bill goes, the personal representative and the estate attorney, plus a condolence letter offering help.
- **Foreclosure sales.** Lenders must print a notice of sale before a foreclosure. The dashboard shows the property, the sale date and any postponement, the lender, and a letter to the owner.

**Live site:** https://coalitiontech.github.io/everything-beach-probate-leads/ (password required)

This is a **fixed snapshot** (taken Dec 22, 2026, from 22 newspaper issues dated Nov 11 to Dec 18; estates opened since Nov 14). It does not refresh by itself.

## This snapshot

| | Leads | Matched to a parcel | In the beach towns | A | B | C | D |
|---|---|---|---|---|---|---|---|
| Probate estates | 38 | 5 | 3 | 1 | 3 | 1 | 33 |
| Foreclosure sales | 41 | 11 | 4 | 2 | 1 | 8 | 30 |

Of 38 estates, 37 name a personal representative or petitioner, and 30 have an attorney phone number. Of 81 foreclosure notices found, 28 had a sale date already passed, 3 stopped running at least two weeks ago with no readable date, and 9 are split across newspaper columns so that their property could not be read safely. Those 40 are left out. Three of the 9 are live sales, none in the beach towns, so the paper's legal pages are still worth a look.

**Beach town foreclosures are few.** Most notices are for Fairhope, Daphne, Foley and the rest of the county. They stay on the list at a low grade so the count is honest.

## Tabs

- **Leads**: the working list. Filter by lead type, grade, area, estate or lien type, where the tax bill mails, date and outreach status. Click a row for the record, the score breakdown and a draft letter. Outreach status, notes and your signature are saved in your own browser.
- **Sources**: every source used, what each provides, the issues read, and the sources checked but not used, with the reason.
- **Scoring**: grade bands, the two rule tables with points and match counts, and a worked example of each. Generated from `RULES` and `FC_RULES` in `scripts/collect.py`, so it always matches the code.

## Where the data comes from

| Source | What it provides |
|---|---|
| Gulf Coast Media weekly e-editions (Baldwin Times, Islander, Onlooker, Courier), probate notices | Case number, decedent, letters type and date, personal representatives, petitioner, heirs notified, hearing date, estate attorney and address |
| The same issues, foreclosure sale notices | Sale date, postponements, property address or legal description, lender, type of lien |
| City of Gulf Shores parcel layer (County Revenue Commission roll, 2026) | Owner, tax mailing address, appraised value, subdivision, lot or unit, flood zone |
| City of Orange Beach parcel layer (County Revenue Commission roll, Dec 2023 export) | Owner, tax mailing address, appraised value, homestead code, legal description |
| Alabama State Bar member directory | Estate attorney phone and email |

**Checked and not used**

- **Divorce filings.** Alacourt, the state's court record service, is paid, and its agreement forbids commercial use and bulk retrieval. The 22 newspaper issues contain no divorce notices.
- **Notices of default.** Alabama lenders do not record one before a sale, so the printed sale notice is the earliest public sign these sources give.
- Baldwin County Probate Court case inquiry (human-verification check), alabamapublicnotices.com (captcha, and its terms forbid automated collection), the County Revenue Commission map service (token required), Gulf Coast Media obituaries (too few), and bank-owned or auction listing sites (after the owner has lost the home, or automated reading not allowed).

**Open point on the newspaper source.** Gulf Coast Media's privacy page refers to a User Agreement that we could not find on its site. Its robots.txt allows the pages used. Ask the publisher for the agreement or written permission before turning this into a live, refreshing tool.

## Names and contact details

- **Decedents and personal representatives are named**, because the letter has to reach them care of the attorney.
- **Borrowers in foreclosure are not named** anywhere: not in the list, search, letters, exports or the page data. The collector compares names in memory to confirm a parcel's owner and then discards them. The full notice is linked, not copied.
- A foreclosure's tax bill address is used only when the tax roll still shows the borrower as owner. Otherwise the page says the address is not confirmed, and the lead is left out of the mailing list. So is any sale less than a week away.
- Phone and email for families and owners are not in these records.

The foreclosure letter does not offer to stop or delay a sale, and says so. Federal rules on mortgage relief services (12 CFR 1015) cover that kind of promise. Have the broker review the letter before it is used.

## How a foreclosure lead is built

1. Find the sale notices by their opening wording. Newspaper columns often cut a notice in the middle, so each printing is read up to the next heading or advert the reader recognizes, and the fields are combined across weeks. A field no printing shows in one piece stays blank.
2. Merge repeats by the mortgage's recording number.
3. Take the latest sale date. A date that had already passed while the notice was still running is treated as unreadable, unless a postponement sentence elsewhere in the paper fits that one notice only. A postponement that names some other sale's date is ignored.
4. Match to a parcel by parcel number, then lot or unit with the full subdivision name, then street address. A notice from the north of the county is never matched to a beach town parcel. A condo unit that is not in the layer shows the building only, with no value or address.
5. Score 0 to 100 on location, time before the sale, property match, second home and value. Outside the beach towns, or within a week of the sale, the grade is never above C. The page recounts the days when it is opened, so grades fall as a sale gets close, and a passed date is grade D. The table above is for the snapshot date.

Probate estates are matched by the decedent's first and last name against every owner on every parcel. A conflicting middle initial rules a parcel out. **A** is 70+, **B** 55-69, **C** 40-54, **D** under 40 or no beach parcel.

## Password protection

`docs/index.html` holds the whole dashboard encrypted with AES-256-GCM, using a key derived from the password (PBKDF2-SHA256, 310,000 rounds). The repository and site are public, but the lead data cannot be read without the password. `data/` and `.cache/` are git-ignored.

## Rebuild locally

Requires Python 3.9+ with `pypdf`, and Node 18+.

```bash
python scripts/fetch_parcels.py                       # parcel owner snapshot -> data/parcels.json
python scripts/collect.py --from 2026-11-14           # notices + matching + scoring -> data/leads.json
python -m unittest discover -s test                   # parser, matching and privacy tests
node scripts/build.mjs --preview                      # data/preview.html, not encrypted, for checking
SITE_PASSWORD='...' node scripts/build.mjs            # encrypted page -> docs/index.html
```

To add newer issues, append them to `config/editions.json` (paper, date, PDF link from gulfcoastmedia.com/eeditions). `config/attorneys.json` holds the State Bar directory lookups used to fill in attorney contacts.
