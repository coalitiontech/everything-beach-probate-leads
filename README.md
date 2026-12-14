# Everything Beach: Probate Lead Desk

A password-protected dashboard of Baldwin County, Alabama estates opened in the last 30 days, matched to Gulf Shores, Orange Beach and Fort Morgan property records and scored as listing leads for [Everything Beach](https://everythingbeach.com/).

Inherited vacation homes are often sold, frequently by heirs who live out of state. Probate filings are public, so each new estate is checked against the beach-town parcel rolls. The dashboard shows who died, the beach property, where the tax bill goes, the personal representative and the estate attorney (with phone and email), plus a drafted condolence letter offering help with selling.

**Live site:** https://coalitiontech.github.io/everything-beach-probate-leads/ (password required)

This is a **fixed 30-day snapshot** (estates opened Nov 14 to Dec 14, 2026). It does not refresh automatically or manually.

**This snapshot:** 23 estates opened (letters dated Nov 16 to 27, 2026), read from 18 newspaper issues. 2 tie to a south Baldwin parcel (one Orange Beach, grade B; one Foley/Elberta, grade C). All 23 name a personal representative and an estate attorney, and 22 of 23 attorneys have a phone and email from the State Bar directory.

## Tabs

- **Leads**: the working list. Filter by grade, area, estate type, where the tax bill mails, opened date and outreach status. Click a row for contacts, the property, the full notice text, the score breakdown and two draft letters: one to the personal representative care of the attorney, one to the attorney. Outreach status, notes and your signature are saved in your own browser.
- **Sources**: every source used, what each one provides, the newspaper issues read, and the sources checked but not used, with the reason.
- **Scoring**: grade bands, every rule with its points and how many estates match it, and a worked example. Generated from the `RULES` table in `scripts/collect.py`, so it always matches the code.

## Where the data comes from

| Source | What it provides |
|---|---|
| Gulf Coast Media weekly e-editions (Baldwin Times, Islander, Onlooker, Courier), legal pages | Every Baldwin County Probate Court notice: case number, decedent, letters type and date, personal representative(s), petitioner and relationship, heirs notified, hearing date, estate attorney and mailing address |
| City of Gulf Shores parcel layer (County Revenue Commission roll, Dec 2026) | Owner, tax mailing address, appraised value, subdivision, flood zone |
| City of Orange Beach parcel layer (County Revenue Commission roll, Dec 2023 export) | Owner, tax mailing address, appraised value, homestead code, legal description |
| Alabama State Bar member directory | Estate attorney phone and email |

Alabama requires a personal representative to publish notice of appointment once a week for three weeks, so the legal pages capture every estate opened in the county. Duplicate notices are merged by case number.

**Checked and not used:** the Baldwin County Probate Court case inquiry (behind a Cloudflare human-verification check), alabamapublicnotices.com (captcha, and its terms forbid automated collection), the County Revenue Commission map service (token required), and Gulf Coast Media obituaries (3 in the window, none tied to a beach parcel owner). The Sources tab links each one for manual cross-checking.

**Phone and email for the family** are not in probate or tax records. The notice names the personal representative and the attorney; the attorney's phone and email come from the State Bar. Write to the family care of the attorney, and check any phone number against the National Do Not Call Registry before calling.

## How a lead is built

1. Parse every probate notice in the issues listed in `config/editions.json`.
2. Keep estates whose letters were granted (or petition filed) in the 30 days before the snapshot date.
3. Match the decedent's first and last name against every owner on every parcel. A conflicting middle initial rules a parcel out; initials-only matches are kept only inside Gulf Shores, Orange Beach and Fort Morgan.
4. Score 0 to 100 (see the Scoring tab). **A** is 70+, **B** 55-69, **C** 40-54, **D** means no beach parcel was found.

## Password protection

`docs/index.html` holds the whole dashboard encrypted with AES-256-GCM, using a key derived from the password (PBKDF2-SHA256, 310,000 rounds). The repository and site are public, but the lead data cannot be read without the password. No plaintext lead data is committed: `data/` and `.cache/` are git-ignored.

## Rebuild locally

Requires Python 3.9+ with `pypdf`, and Node 18+.

```bash
python3 scripts/fetch_parcels.py                      # parcel owner snapshot -> data/parcels.json
python3 scripts/collect.py --as-of 2026-12-14         # notices + matching + scoring -> data/leads.json
SITE_PASSWORD='...' node scripts/build.mjs            # encrypted page -> docs/index.html
```

`config/attorneys.json` holds the State Bar directory lookups (name to phone and email) used to fill in attorney contacts.
