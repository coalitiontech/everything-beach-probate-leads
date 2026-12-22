"""Build data/leads.json: Baldwin County probate estates and foreclosure sale
notices, matched to Gulf Shores / Orange Beach parcels and scored.

Inputs
  config/editions.json  newspaper e-edition PDFs (Gulf Coast Media) to read
  data/parcels.json     parcel owner snapshot (scripts/fetch_parcels.py)

Run:  python scripts/collect.py [--from YYYY-MM-DD] [--as-of YYYY-MM-DD]
Needs: pypdf  (pip install pypdf)
"""
import argparse, datetime as dt, hashlib, json, re, sys, urllib.parse, urllib.request
from pathlib import Path

import foreclosures as fc

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
UA = {"User-Agent": "Mozilla/5.0 (lead-desk snapshot)"}
WINDOW_DAYS = 30

MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


# --------------------------------------------------------------------- PDFs
def pdf_text(url):
    CACHE.mkdir(exist_ok=True)
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    txt = CACHE / f"{key}.txt"
    if txt.exists():
        return txt.read_text(encoding="utf-8")
    pdf = CACHE / f"{key}.pdf"
    if not pdf.exists():
        print("  download", url)
        with urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(url, safe=":/"), headers=UA), timeout=300) as r:
            pdf.write_bytes(r.read())
    import pypdf  # imported late so --help works without it
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = pypdf.PdfReader(str(pdf))
    pages = [(p.extract_text() or "") for p in reader.pages]
    out = "".join(f"\n<<<PAGE {i + 1}>>>\n{t}" for i, t in enumerate(pages))
    txt.write_text(out, encoding="utf-8", newline="\n")
    return out


# --------------------------------------------------------------- parsing
MONTH_RE = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
START = re.compile(r"In the Probate Court of\s+Baldwin County,\s*Alabama"
                   r"|State of Alabama\s*\}?\s*County of Baldwin\s*\}?\s*Probate Court for said County", re.I)
# Publication run line, e.g. "November 27; December 4-11, 2026" (a month followed directly by day numbers)
RUN_ANY = re.compile(MONTH_RE + r"\s+\d{1,2}(?:\s*[-–,;]\s*(?:" + MONTH_RE + r"\s+)?\d{1,2})*\s*,\s*\d{4}")
DAY_OF = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\s+day\s+(?:of\s+)?(" + MONTH_RE + r"),?\s+(\d{4})", re.I)


def clean(s):
    s = re.sub(r"-\n(?=[a-z])", "", s)          # re-join hyphenated words
    s = re.sub(r"\s*\n\s*", " ", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def iso_day(m):
    return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()


def parse_run_dates(run, default_year):
    """'November 27; December 4-11, 2026' -> list of ISO dates."""
    out, month = [], None
    years = re.findall(r"\d{4}", run)
    year = int(years[-1]) if years else default_year
    for tok in re.findall(r"[A-Za-z]+|\d{4}|\d{1,2}", run):
        if tok.lower() in MONTHS:
            month = MONTHS[tok.lower()]
        elif len(tok) <= 2 and month:
            try:
                out.append(dt.date(year, month, int(tok)).isoformat())
            except ValueError:
                pass
    return sorted(set(out))


def page_of(text, pos):
    i = text.rfind("<<<PAGE ", 0, pos)
    return int(text[i + 8:text.index(">>>", i)]) if i >= 0 else None


def split_names(s):
    s = re.sub(r"\s+(?:a/k/a|aka|f/k/a)\s+[^,]+", "", s, flags=re.I)
    s = re.split(r"\s+and\s+any\b|\s+any and all\b", s, flags=re.I)[0]
    parts = re.split(r"\s+(?:and|&)\s+|,\s+(?:or\s+)?(?=[A-Z][a-z])", s, flags=re.I)
    return [p.strip(" ,.") for p in parts if 2 < len(p.strip(" ,.")) < 60 and not re.search(r"unknown|heirs|next of kin", p, re.I)]


BOILER = re.sub(r"\s+", " ", "D'Olive, Jr., Judge of the Probate Court of Baldwin County, notice is hereby given that all "
              "persons having claims against said estate are hereby required to present the same within time "
              "allowed by law or the same will be barred.").lower()


def _is_boiler(line):
    t = re.sub(r"\s+", " ", line.strip()).lower().rstrip("-")
    return len(t) > 2 and t in BOILER


def _seam_ok(head_line, tail_line):
    """The head's last line and the tail's first line must be consecutive pieces of the wording."""
    a = re.sub(r"\s+", " ", head_line.strip()).lower()
    b = re.sub(r"\s+", " ", tail_line.strip()).lower()
    if "harry" in a:
        a = "d'olive"
        return BOILER.startswith(b) or b.startswith("d'olive")
    return (a + " " + b) in BOILER


def stitch_columns(text):
    """Newspaper columns break notices mid-sentence: the head stops somewhere in the fixed
    'Judge of the Probate Court ... will be barred.' wording and the rest (the tail, with the
    personal representative and attorney) appears later. Re-attach each orphan tail to a
    cut-off head: surname match first, then reading order."""
    lines = text.split("\n")
    offs, o = [], 0
    for ln in lines:
        offs.append(o); o += len(ln) + 1
    # orphan tails: a boilerplate run ending in 'will be barred' not preceded by 'Honorable Harry'
    tails = []
    for i, ln in enumerate(lines):
        if "will be barred" not in ln:
            continue
        j = i
        while j - 1 >= 0 and _is_boiler(lines[j - 1]):
            j -= 1
        if j - 1 >= 0 and re.search(r"Honorable\s*(Harry)?\s*$", lines[j - 1]):
            continue
        if j == i and not _is_boiler(ln):
            continue
        seg = clean("\n".join(lines[j:j + 30]))
        nxt = RUN_ANY.search(seg)
        tails.append({"pos": offs[j], "body": seg[:nxt.end()] if nxt else seg[:600], "used": False, "first": lines[j]})
    # cut-off heads: 'Honorable Harry' followed by boilerplate that stops before 'barred'
    heads = []
    for m in re.finditer(r"Honorable\s*\n?\s*Harry", text):
        li = text.count("\n", 0, m.end())
        k = li + 1
        while k < len(lines) and _is_boiler(lines[k]) and "barred" not in lines[k]:
            k += 1
        if k < len(lines) and "barred" in lines[k]:
            continue
        head_start = text.rfind("Estate of", 0, m.start())
        est = re.search(r"Estate of\s+(.+?)\s+Notice", clean(text[head_start:m.start()])) if head_start >= 0 else None
        last = ""
        if est:
            t = [x for x in est.group(1).replace(",", " ").replace(".", " ").split() if x.upper() not in SUFFIX]
            last = t[-1].upper() if t else ""
        heads.append({"pos": offs[k] if k < len(lines) else len(text), "last": last, "seam": lines[k - 1]})
    # drop tails that duplicate an intact notice (same rep/attorney text appears after a full head)
    flat_all = clean(text)
    for t in tails:
        key = t["body"].split("barred.")[-1].strip()[:60]
        if key and flat_all.count(key) > 1:
            t["used"] = True
    pairs = {}
    for h in heads:
        for t in tails:
            if not t["used"] and len(h["last"]) > 2 and h["last"] in t["body"].upper().split("PERSONAL REPRESENTATIVE")[0].split("BARRED")[-1]:
                pairs[h["pos"]] = t; t["used"] = True; break
    surnames = set()
    for m in re.finditer(r"Estate of\s+(.+?)\s+Notice", flat_all):
        t = [x for x in m.group(1).replace(",", " ").replace(".", " ").split() if x.upper() not in SUFFIX]
        if t and len(t[-1]) > 2:
            surnames.add(t[-1].upper())

    def rep_part(t):
        return t["body"].upper().split("PERSONAL REPRESENTATIVE")[0].split("BARRED")[-1]

    for h in heads:
        if h["pos"] in pairs:
            continue
        cand = [t for t in tails if not t["used"] and t["pos"] > h["pos"]
                and not any(sn in rep_part(t).split() and sn != h["last"] for sn in surnames)
                and _seam_ok(h["seam"], t["first"])]
        if cand:
            pairs[h["pos"]] = cand[0]; cand[0]["used"] = True
    return {pos: " " + t["body"] for pos, t in pairs.items()}


def parse_notices(text, edition):
    starts = [m.start() for m in START.finditer(text)]
    joins = stitch_columns(text)
    notices = []
    for i, s in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else s + 4000
        raw = text[s:end]
        if "barred" not in clean(raw)[:1600]:
            for pos, tail in joins.items():
                if s < pos <= end:
                    raw = text[s:pos] + tail
        flat = clean(raw)
        flat = re.sub(r"<<<PAGE \d+>>>", " ", flat)
        case = re.search(r"Case No\.?:?\s*([0-9][0-9\-]*)", flat)
        if not case:
            continue
        # The notice ends at its publication-run line.
        run = None
        for rm in RUN_ANY.finditer(flat):
            if rm.start() > case.end():
                run = rm
                break
        body = flat[:run.end()] if run else flat[:2200]
        n = {"caseNo": case.group(1), "edition": edition["paper"], "editionDate": edition["date"],
             "pdf": edition["url"], "page": page_of(text, s), "text": body[:2000],
             "runDates": parse_run_dates(run.group(0), int(edition["date"][:4])) if run else []}
        low = body.lower()
        letters = re.search(r"((?:Ancillary\s+)?Letters\s+(?:Testamentary|of\s+Administra-?\s*tion)(?:,?\s+with\s+(?:the\s+)?Will\s+Annexed)?(?:,?\s+De\s+Bonis\s+Non)?)", body, re.I)

        if letters:
            est = re.search(r"Estate of:?\s+(.+?)(?:,\s*Deceased|\s+Notice of|\s+Letters)", body, re.I)
            if not est:
                continue
            n["decedent"] = est.group(1).strip(" ,.")
            n["kind"] = re.sub(r"\s+", " ", letters.group(1)).replace("Administra- tion", "Administration").replace("Administration", "Administration")
            g = re.search(r"granted to the\s+undersigned\s+on the\s+" + DAY_OF.pattern, body, re.I)
            if g:
                n["lettersDate"] = iso_day(g)
            pr = re.search(r"will be barred\.?\s+(.+?)\s+(Personal Representatives?|Co-Personal Representatives|Executor|Executrix|Administrat(?:or|rix))\b(.*)$", body, re.I)
            if pr:
                n["personalReps"] = split_names(pr.group(1))
                n["prRole"] = pr.group(2).title()
                tail = pr.group(3)
                n["attorneyBlock"] = tail[:run.start() - (len(body) - len(tail))].strip(" ,.") if run else tail
                n["attorneyBlock"] = RUN_ANY.sub("", n["attorneyBlock"]).strip(" ,.;")
        elif "testament of" in low and ("admit" in low or "probate" in low):
            d = re.search(r"Testament of\s+(.+?),\s*deceased", body, re.I)
            if not d:
                continue
            n["decedent"] = d.group(1).strip(" ,.")
            n["kind"] = "Petition to probate will"
            f = re.search(r"this\s+" + DAY_OF.pattern, body, re.I)
            if f:
                n["filedDate"] = iso_day(f)
            pe = re.search(r"came\s+(.+?)\s+and\s+produced", body, re.I)
            if pe:
                n["petitioners"] = split_names(pe.group(1))
            to = re.search(r"\bTo:\s+(.+?)\s+(?:You will|Please|Take notice)", body)
            if to:
                n["notified"] = [x for x in split_names(re.sub(r"^any\s+(?:and|&)\s+all\b.*", "", to.group(1), flags=re.I)) if x.lower() != "deceased"]
            hd = re.search(r"on the\s+" + DAY_OF.pattern, body[body.lower().find("appear"):] if "appear" in low else "", re.I)
            if hd:
                n["hearing"] = iso_day(hd)
        elif "summary distribution" in low:
            d = re.search(r"In Re:?\s+(.+?),\s*Deceased", body, re.I)
            if not d:
                continue
            n["decedent"] = d.group(1).strip(" ,.")
            n["kind"] = "Summary distribution (small estate)"
            f = re.search(r"on the\s+" + DAY_OF.pattern + r",\s*(.+?),\s*(?:the\s+(\w+(?:[- ]in[- ]law)?)\s+of\s+.+?,?\s*)?filed", body, re.I)
            if f:
                n["filedDate"] = iso_day(f)
                n["petitioners"] = split_names(f.group(4))
                if f.group(5):
                    n["petitionerRelation"] = f.group(5).lower()
        elif "settlement" in low and "deceased" in low:
            d = re.search(r"Estate of\s+(.+?),\s*an incapacitated", body, re.I)
            if not d:
                continue
            n["decedent"] = d.group(1).strip(" ,.")
            n["kind"] = "Conservatorship settlement (ward deceased)"
            to = re.search(r"\bTo:\s+(.+?)(?:,?\s+an incapacitated|\s+This day|\s+Please)", body)
            if to:
                n["notified"] = split_names(to.group(1))
            hd = re.search(r"(?:the\s+)?" + DAY_OF.pattern + r"[^.]{0,40}?at\s+\d", body, re.I)
            if hd:
                n["hearing"] = iso_day(hd)
        else:
            continue  # adoptions, guardianships of living people, name changes...
        if n["kind"] != "Petition to probate will" and "letters" not in n["kind"].lower():
            pass
        if "attorneyBlock" not in n:
            j = re.search(r"Judge of Probate\s+(.*)$", body)
            if j:
                n["attorneyBlock"] = RUN_ANY.sub("", j.group(1)).strip(" ,.;")
        if len(n["decedent"]) > 60:
            continue
        notices.append(n)
    return notices


NAME_FIXES = [
    ("Britten Leslie Britt", "Phelps Dunbar, LLP"),
    ("William Daniel Calhoun", "Duck, Calhoun & Megginson"),
    ("Leah Megginson Daniel", "Duck, Calhoun & Megginson"),
]
CITIES = ["Bay Minette", "Gulf Shores", "Orange Beach", "Spanish Fort", "Magnolia Springs", "Foley", "Fairhope",
          "Daphne", "Mobile", "Robertsdale", "Silverhill", "Stapleton", "Loxley", "Summerdale", "Elberta"]


def parse_attorney(block):
    if not block:
        return {}
    out = {"raw": block[:300]}
    phone = re.search(r"\(?\b(\d{3})\)?[\s.\-]*(\d{3})[\s.\-]*(\d{4})\b", block)
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", block)
    m = re.search(r"((?:Post Office (?:Box|Drawer)|P\.? ?O\.? (?:Box|Drawer)|\d+[\w\-]*\s).*?)\s*,?\s*([A-Z][A-Za-z .']+?),?\s+(AL|Al\.?|Alabama|[A-Z]{2})\.?\s+(\d{5})", block)
    who = block[:m.start()].strip(" ,") if m else block
    if m:
        st = "AL" if m.group(3).lower().startswith("al") else m.group(3)
        street, city = m.group(1).strip(" ,"), m.group(2).strip()
        for c in CITIES:  # the lazy street match can leave part of the street in the city
            if city.endswith(c) and city != c:
                street, city = f"{street} {city[:-len(c)]}".strip(" ,"), c
                break
        street = re.sub(r"^(\d+[\w\-]*),\s+", r"\1 ", street)
        out["address"] = f"{street}, {city}, {st} {m.group(4)}"
        out["city"] = city
    if phone and (not m or phone.start() > m.end() or phone.end() < m.start()):
        out["phone"] = f"({phone.group(1)}) {phone.group(2)}-{phone.group(3)}"
    if email:
        out["email"] = email.group(0)
    who = re.sub(r"\s*Attorneys? (?:at|for) (?:Law|Petitioner|Estate)\s*", " | ", who, flags=re.I).strip(" |")
    toks_ = who.split()
    # person name: initials + words up to and including the first surname-looking word after a given name,
    # plus a trailing suffix (Jr., III)
    name, full = [], 0
    for t in toks_:
        if t == "|":
            break
        name.append(t)
        if len(t.strip(".,")) > 1 and not t.endswith("."):
            full += 1
        if full >= 2 and len(name) >= 2:
            break
    rest = toks_[len(name):]
    while rest and re.fullmatch(r"(Jr|Sr|II|III|IV)\.?,?", rest[0].strip(",")):
        name.append(rest.pop(0))
    out["name"] = " ".join(name).strip(" ,|")
    firm = " ".join(rest).strip(" ,|")
    # notices print three-part names ("Britten Leslie Britt") that the two-word rule cuts short
    for full_name, firm_name in NAME_FIXES:
        if who.startswith(full_name):
            out["name"], firm = full_name, firm_name
    if firm:
        out["firm"] = firm
    return out


# ---------------------------------------------------------------- parcels
SUFFIX = {"JR", "SR", "II", "III", "IV", "V"}
NOISE = {"ETAL", "ET", "AL", "TRUSTEE", "TRUSTEES", "TR", "TRUST", "REVOCABLE", "LIVING", "FAMILY", "ESTATE", "OF",
         "LIFE", "EST", "THE", "AND", "TTEE", "TTEES", "REV", "LIV", "IRREVOCABLE", "JT", "TEN", "JTWROS", "SURV",
         "ROS", "WROS", "H/W", "HW", "C/O", "DECEASED", "DEC", "HEIRS", "INT", "UND", "MRS", "MR", "DR"}


def toks(s):
    return [t for t in re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper()).split() if t]


def split_person(name):
    t = [x for x in toks(name) if x not in SUFFIX]
    if len(t) < 2:
        return None
    return {"first": t[0], "middle": t[1:-1], "last": t[-1], "suffix": [x for x in toks(name) if x in SUFFIX]}


def area_of(lon, lat, community=None):
    if community and community.strip():
        c = community.strip().title()
        if c in ("Gulf Shores", "Orange Beach"):
            return c
    if not lon:
        return "Unknown"
    if lon >= -87.625 and lat <= 30.318:
        return "Orange Beach"
    if lon < -87.76 and lat < 30.275:
        return "Fort Morgan"
    if -87.76 <= lon < -87.625 and lat <= 30.335:
        return "Gulf Shores"
    if lat < 30.36 and lon >= -87.59:
        return "Orange Beach"      # Perdido / Josephine side, north of the canal
    return "Foley / Elberta"


def load_parcels():
    d = json.loads((ROOT / "data" / "parcels.json").read_text(encoding="utf-8"))
    rows = []
    for r in d["gulf_shores"]:
        if not r.get("Name"):
            continue
        rows.append({
            "layer": "Gulf Shores parcels (city GIS, 2026 roll)", "lot": (r.get("SubLot") or "").strip(),
            "pin": r["PIN"], "pid": r["PID"], "owner": r["Name"].strip(),
            "mail": [x.strip() for x in (r["Address1"], r["Address2"], r["Address3"]) if x and x.strip()],
            "mailCity": (r["City"] or "").strip(), "mailState": (r["State"] or "").strip(), "mailZip": (r["Zip1"] or "").strip(),
            "site": (r["FULL_ADDRE"] or "").strip(), "area": area_of(r["_lon"], r["_lat"], r.get("COMMUNITY")),
            "subdivision": (r["SubName"] or "").strip(), "value": r["TotTrueVal"], "acres": r["TotAcres"],
            "homestead": None, "flood": (r["Flood_Zones_Comb"] or "").split(" ")[0] or None,
            "prevOwner": (r["PreviousOw"] or "").strip(), "lon": r["_lon"], "lat": r["_lat"], "legal": re.sub(r"\s+", " ", r.get("LGL0070001") or "").strip()[:600],
        })
    for r in d["orange_beach"]:
        if not r.get("Owner"):
            continue
        site = f"{r['SitusAddNu'] or ''} {r['SitusAddNa'] or ''}".strip()
        site = "" if site.startswith("0 ") or site == "0" else site
        rows.append({
            "layer": "Orange Beach parcels (city GIS, Dec 2023 roll)", "lot": (r.get("SubLot") or "").strip(),
            "pin": r["PIN"], "pid": r["PID"], "owner": r["Owner"].strip(),
            "mail": [x.strip() for x in (r["MailAdd1"], r["MailAdd2"], r["MailAdd3"]) if x and x.strip()],
            "mailCity": (r["MailCity"] or "").strip(), "mailState": (r["MailState"] or "").strip(), "mailZip": (r["MailZip1"] or "").strip(),
            "site": site, "area": area_of(r["_lon"], r["_lat"]),
            "subdivision": (r["Subdivisio"] or "").strip(), "value": r["TTV"], "acres": r["CalcAcres"] or r["DeededAcre"],
            "homestead": (r["exemption"] or "").strip() or None, "flood": None,
            "prevOwner": (r["PreviousOw"] or "").strip(), "lon": r["_lon"], "lat": r["_lat"],
            "legal": re.sub(r"\s+", " ", r["LegalDescr"] or "").strip()[:600],
            "improvements": (r["ImpDescrip"] or "").strip(" ,"),
        })
    # the layers overlap: keep the newer Gulf Shores row when a PIN is in both
    seen, out = set(), []
    for r in rows:
        if r["pin"] in seen:
            continue
        seen.add(r["pin"])
        out.append(r)
    return out


def build_index(parcels):
    idx = {}
    for i, p in enumerate(parcels):
        t = set(toks(p["owner"])) - NOISE
        for w in t:
            idx.setdefault(w, []).append(i)
    return idx


def owner_people(owner):
    """'SMITH, JOHN R & MARY K; DOE, JANE' -> [(first, [middles], last), ...]"""
    s = re.sub(r"\([^)]*\)", " ", (owner or "").upper())
    people = []
    for seg in re.split(r";|\bETAL\b|\bET AL\b|\bETUX\b|\bETVIR\b", s):
        if "," in seg:
            last, rest = seg.split(",", 1)
            last_t = [t for t in toks(last) if t not in NOISE and t not in SUFFIX]
            if not last_t:
                continue
            for given in re.split(r"&|\bAND\b", rest):
                g = [t for t in toks(given) if t not in NOISE and t not in SUFFIX]
                if g:
                    # "SMITH, JOHN & JONES, MARY" style: a second surname inside the segment
                    people.append((g[0], g[1:], last_t[-1]))
        else:
            for part in re.split(r"&|\bAND\b", seg):
                t = [x for x in toks(part) if x not in NOISE and x not in SUFFIX]
                if len(t) >= 2:
                    people.append((t[0], t[1:-1], t[-1]))   # JOHN R SMITH (trust style)
                    people.append((t[1], t[2:], t[0]))      # SMITH JOHN R (Gulf Shores roll style)
    return people


def match(person, parcels, idx):
    """Parcels where one listed owner has the person's last and first name."""
    if not person:
        return []
    hits = []
    pm = [m[0] for m in person["middle"]]
    for i in set(idx.get(person["last"], [])):
        p = parcels[i]
        best = None
        for first, mids, last in owner_people(p["owner"]):
            if last != person["last"]:
                continue
            mi = [m[0] for m in mids]
            if first == person["first"]:
                if pm and mi and mi[0] != pm[0]:
                    continue                       # different middle initial: a different person
                if person["middle"] and mids and len(person["middle"][0]) > 1 and len(mids[0]) > 1 and mids[0] != person["middle"][0]:
                    continue                       # different full middle name
                best = "Exact" if (pm and mi and mi[0] == pm[0]) or (not pm and not mi) else (best or "Name")
            elif len(first) == 1 and first == person["first"][0] and pm and mi and mi[0] == pm[0]:
                best = best or "Initial"
            elif pm and first == person["middle"][0] and len(person["middle"][0]) > 1:
                best = best or "Name"              # goes by middle name
        if best:
            hits.append((best, p))
    return hits


# ---------------------------------------------------------------- foreclosure notice -> parcel
CORE = ("Orange Beach", "Gulf Shores", "Fort Morgan")
PLAIN = {"SUBDIVISION", "SUB", "SUBD", "PHASE", "PH", "UNIT", "THE", "CONDOMINIUM", "CONDO", "CONDOMINIUMS", "OF", "A", "AN", "AND", "RESUB",
         "RESUBDIVISION", "RE", "LOT", "PLAT", "NO", "PAGE", "DEED", "DATE", "BOOK", "DIV", "DIVISION", "AT", "ONE", "TWO", "THREE", "FOUR", "FIVE"}
STREET = {"ROAD": "RD", "DRIVE": "DR", "STREET": "ST", "AVENUE": "AVE", "BOULEVARD": "BLVD", "LANE": "LN", "COURT": "CT", "CIRCLE": "CIR",
          "HIGHWAY": "HWY", "BEACH": "BCH", "EAST": "E", "WEST": "W", "NORTH": "N", "SOUTH": "S", "COVE": "CV", "FORT": "FT"}
WORDNUM = {"ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5", "SIX": "6", "SEVEN": "7", "EIGHT": "8", "NINE": "9", "TEN": "10",
           "I": "1", "II": "2", "III": "3", "IV": "4", "V": "5"}


def norm_lot(x):
    return re.sub(r"[^A-Z0-9]", "", (x or "").upper()).lstrip("0")


def lot_and_name(legal):
    """'Lot 7, Sample Dunes, Phase One, as recorded...' -> ('7', {'SAMPLE','DUNES'}, '1')"""
    t = re.sub(r"(?<=[A-Z])- (?=[A-Z])", "", (legal or "").upper())
    m = re.search(r"\b(LOT|UNIT)\s+(?:NO\.?\s*)?(\d+[A-Z]\d+|[A-Z]?-?\d+(?:-?[A-Z])?|[A-Z](?=\b))\b[,.]?\s*(?:OF\s+)?(.{3,140})", t)
    if not m:
        return None, set(), None
    name = re.split(r",?\s+(?:ACCORDING|AS\s+(?:PER|SHOWN|RECORDED)|A\s+(?:CONDO|SUBDIV|RESUB|MAP)|RECORDED|PER\s+PLAT|TOGETHER|DATED)", m.group(3))[0]
    ph = re.search(r"\b(?:PHASE|PH|UNIT)\s+([A-Z0-9]+)", name)
    phase = WORDNUM.get(ph.group(1), ph.group(1)) if ph else None
    words = {w for w in toks(name.split(" PHASE ")[0].split(", UNIT")[0]) if w not in PLAIN and len(w) > 1}
    return norm_lot(m.group(2)), words, phase


def street_key(s):
    t = [STREET.get(x, x) for x in toks(s)]
    return (t[0], [x for x in t[1:] if x not in ("RD", "DR", "ST", "AVE", "BLVD", "LN", "CT", "CIR", "HWY")][:2]) if len(t) >= 2 and t[0].isdigit() else None


def owner_is(borrower, owner):
    """Every check is on names already in public records, done here so no name reaches the page."""
    b = [x for x in toks(borrower) if x not in NOISE and x not in SUFFIX and len(x) > 2]
    o = set(toks(owner)) - NOISE
    return len([x for x in set(b) if x in o]) >= 2


def match_foreclosure(r, parcels):
    """(basis, parcel). Basis: Parcel number, Lot or unit, Address, or Building (unit not resolved)."""
    if FAR.search(" ".join([r.get("address") or "", r.get("legal") or ""])):
        return None, None      # the parcel layers hold nothing that far north
    if r.get("pin"):
        hit = [p for p in parcels if str(p["pin"]) == r["pin"]]
        if len(hit) == 1:
            return "Parcel number", hit[0]
    if r.get("taxId"):
        # The roll writes the county code 05 in front of the number; the notices leave it off.
        d = re.sub(r"\D", "", r["taxId"])
        hit = [p for p in parcels if re.sub(r"\D", "", str(p["pid"] or "")).startswith((d, "05" + d)) and len(d) >= 14]
        if len(hit) == 1:
            return "Parcel number", hit[0]
    lot, words, phase = lot_and_name(r.get("legal"))
    adr = street_key(r.get("address"))
    unit = re.search(r"(?:UNIT|APT|#|,)\s*#?\s*([A-Z]?-?\d+[A-Z]?|\d+-?[A-Z])\s*,", (r.get("address") or "").upper())
    lot = lot or (norm_lot(unit.group(1)) if unit else None)

    def same_sub(p):
        """Every word of the notice's subdivision. A one-word name ('The Village') has to be the whole name."""
        have = set(toks(p["subdivision"]))
        return words <= have and (len(words) > 1 or not {w for w in have - words if w not in PLAIN and not re.fullmatch(r"\d+[A-Z]?|[A-Z]", w)})

    in_sub = [p for p in parcels if same_sub(p)] if words else []

    def at_lot(ps):
        return [p for p in ps if lot and (norm_lot(p["lot"]) == lot if p["lot"] else re.search(rf"\b(?:LOT|UNIT|UN)\s*(?:NO\.?\s*)?0*{re.escape(lot)}\b", re.sub(r"-", "", p["legal"].upper())))]

    def narrow(ps):
        """Several lots share a number across phases: the street number, then the owner, then the phase decide."""
        for test in (lambda p: adr and street_key(p["site"]) and street_key(p["site"])[0] == adr[0],
                     lambda p: owner_is(r["_who"], p["owner"]),
                     lambda p: phase and re.search(rf"\bPH(?:ASE)?\s*0*{phase}\b", " ".join(WORDNUM.get(w, w) for w in toks(p["subdivision"])))):
            if len(ps) > 1:
                ps = [p for p in ps if test(p)] or ps
        return ps

    def agrees(p):
        """A lot number alone is weak: the street number must not contradict it, unless the owner is the borrower."""
        k = street_key(p["site"])
        return owner_is(r["_who"], p["owner"]) or not (adr and k and k[0] != "0") or k[0] == adr[0]

    hit = [p for p in narrow(at_lot(in_sub)) if agrees(p)]
    if len(hit) == 1:
        return "Lot or unit", hit[0]
    same = []
    if adr:
        same = [p for p in parcels if street_key(p["site"]) and street_key(p["site"])[0] == adr[0] and (set(street_key(p["site"])[1]) & set(adr[1])) - set("NSEW")]
        if len(same) == 1 and "CONDO" not in same[0]["subdivision"].upper():
            return "Address", same[0]
        hit = narrow(at_lot(same)) if same else []
        if len(hit) == 1:
            return "Lot or unit", hit[0]
    in_sub = same or in_sub
    own = [p for p in in_sub if owner_is(r["_who"], p["owner"])]
    if len(own) == 1:
        return "Owner within the building", own[0]
    condo = [p for p in in_sub if "CONDO" in p["subdivision"].upper()]
    if condo:
        return "Building", condo[0]
    return None, None


FAR = re.compile(r"\b(?:Bay Minette|Spanish Fort|Fairhope|Daphne|Loxley|Robertsdale|Silverhill|Stockton|Point Clear),?\s+(?:AL|Alabama)\b", re.I)
TOWN_ZIP = {"36542": "Gulf Shores", "36561": "Orange Beach"}


def foreclosure_lead(r, parcels, as_of):
    basis, p = match_foreclosure(r, parcels)
    text = " ".join([r.get("address") or "", r.get("legal") or ""])
    town = re.search(r",?\s*(Bay Minette|Gulf Shores|Orange Beach|Spanish Fort|Foley|Fairhope|Daphne|Robertsdale|Silverhill|Loxley|Summerdale|Elberta|Lillian|Stockton|Point Clear|Magnolia Springs)\b", text, re.I)
    town = town.group(1).title() if town else None
    # The town printed in the notice wins over the parcel layer's planning area.
    area = TOWN_ZIP.get(r.get("zip")) or (town if town else p["area"] if p else None)
    if area not in CORE:
        area = "Foley / Elberta" if (town in ("Foley", "Elberta", "Lillian") or (p and not town)) else "Rest of Baldwin County"
    building = basis == "Building"
    known = bool(p and not building and owner_is(r["_who"], p["owner"]))
    prop = None
    if p:
        # No owner name leaves this function. The mailing address is kept only when the roll still shows the borrower.
        keep = ("layer", "pin", "pid", "site", "area", "subdivision", "acres", "flood", "lon", "lat", "homestead", "value")
        prop = {k: p.get(k) for k in keep}
        prop["area"] = area
        if building:
            prop.update({"pin": None, "pid": None, "value": None, "acres": None, "homestead": None})
        prop.update({"mail": p["mail"], "mailCity": p["mailCity"], "mailState": p["mailState"], "mailZip": p["mailZip"]} if known
                    else {"mail": [], "mailCity": "", "mailState": "", "mailZip": ""})
    site = (p or {}).get("site") or ""
    same = known and street_key(site) and any(street_key(m) == street_key(site) for m in p["mail"])
    legal = re.sub(r"(?<=[A-Z])- (?=[A-Z])", "", r.get("legal") or "")
    return {
        "leadType": "foreclosure", "id": r["id"], "caseNo": None, "kind": r["lienType"], "opened": r["firstSeen"], "openedBasis": "First seen in print",
        "saleDate": r.get("saleDate"), "printedSaleDate": r.get("printedSaleDate"), "saleDateUnclear": r["saleDateUnclear"], "postponed": r["postponed"],
        "address": r.get("address"), "town": town or (area if area in CORE else None), "area": area, "legalText": legal[:260], "lender": r.get("lender"),
        "seenIn": r["seenIn"], "matchConfidence": basis, "rollMatchesBorrower": known, "property": prop,
        "matches": [prop] if prop else [], "ownerOccupied": bool(same), "ownerOutOfState": bool(known and p["mailState"] in STATES and p["mailState"] != "AL"),
        "propertyType": ("Manufactured home" if re.search(r"MOBILE\s+HOME|MANUFACTURED\s+HOME", legal.upper()) else "Condo" if re.search(r"CONDO", legal.upper()) or (p and ptype(p) == "Condo") else ptype(p) if p and not building else None),
        "daysToSale": (dt.date.fromisoformat(r["saleDate"]) - as_of).days if r.get("saleDate") else None,
    }


# ---------------------------------------------------------------- property type
def ptype(p):
    # Gulf Shores legal text says "UNIT 2" for a subdivision's second section, so it is not a condo signal.
    s = " ".join([p.get("subdivision", ""), "" if p["layer"].startswith("Gulf") else p.get("legal", ""), p.get("site", "")]).upper()
    if re.search(r"CONDO|\bUNIT\s*[0-9A-Z]+\b|#\s*\d|\bAPT\b", s):
        return "Condo"
    if "MANUF" in (p.get("improvements") or "").upper():
        return "Manufactured home"
    if (p.get("value") or 0) > 0 and (p.get("improvements") is None or p.get("improvements")):
        return "House"
    return "Land"


# ---------------------------------------------------------------- scoring
# One table drives both the score and the dashboard's Scoring tab.
# Within a factor, the first matching rule applies.
RULES = [
    {"factor": "Beach property", "why": "The lead only matters if the estate holds property in the client's market.", "rules": [
        {"id": "match_exact", "pts": 30, "label": "Parcel owner matches the decedent's full name", "detail": "First, middle initial and last name agree"},
        {"id": "match_name", "pts": 24, "label": "Parcel owner matches first and last name", "detail": "No middle initial on one side"},
        {"id": "match_initial", "pts": 10, "label": "Parcel owner matches initials and last name", "detail": "Kept only when the parcel is in Gulf Shores, Orange Beach or Fort Morgan"},
        {"id": "match_none", "pts": 0, "label": "No parcel found under the decedent's name", "detail": "Shown for completeness; title may sit in a trust or a spouse's name"}]},
    {"factor": "Location", "why": "Gulf-front towns are the client's core listings.", "rules": [
        {"id": "area_core", "pts": 15, "label": "Gulf Shores, Orange Beach or Fort Morgan", "detail": "From the parcel's location"},
        {"id": "area_other", "pts": 5, "label": "Elsewhere in south Baldwin", "detail": "Foley, Elberta and unincorporated areas inside the city parcel layers"}]},
    {"factor": "Second home", "why": "Out-of-town heirs rarely keep an inherited vacation home.", "rules": [
        {"id": "mail_oos", "pts": 12, "label": "Tax bill mails out of state", "detail": "Owner's mailing state is not Alabama"},
        {"id": "mail_other", "pts": 6, "label": "Tax bill mails to a different Alabama address", "detail": "Not the owner's residence"}]},
    {"factor": "Homestead", "why": "A homestead exemption means it was the primary residence; a family member may move in.", "rules": [
        {"id": "homestead", "pts": -6, "label": "Homestead exemption on file", "detail": "Orange Beach roll only (codes H1-H4)"}]},
    {"factor": "Value", "why": "Commission size, and higher-value homes are more often sold to split among heirs.", "rules": [
        {"id": "val_750", "pts": 10, "label": "Appraised $750K or more"},
        {"id": "val_400", "pts": 8, "label": "Appraised $400K-750K"},
        {"id": "val_200", "pts": 5, "label": "Appraised $200K-400K"},
        {"id": "val_low", "pts": 2, "label": "Appraised under $200K"}]},
    {"factor": "Property type", "why": "Condo HOA dues and rental management push heirs to sell.", "rules": [
        {"id": "condo", "pts": 4, "label": "Condo unit"}]},
    {"factor": "Several parcels", "why": "More than one parcel usually means an investment or rental holding.", "rules": [
        {"id": "multi", "pts": 3, "label": "Two or more matched parcels"}]},
    {"factor": "Estate type", "why": "How the estate was opened says who controls a sale and how soon.", "rules": [
        {"id": "kind_admin", "pts": 8, "label": "Letters of Administration", "detail": "No will: property passes to several heirs, a sale is common"},
        {"id": "kind_will_petition", "pts": 6, "label": "Petition to probate a will", "detail": "Earliest stage, before letters are issued"},
        {"id": "kind_testamentary", "pts": 5, "label": "Letters Testamentary", "detail": "Will admitted; the executor can sell"},
        {"id": "kind_other", "pts": 2, "label": "Small estate or settlement notice"}]},
    {"factor": "Out-of-state decedent", "why": "An ancillary estate means the owner lived elsewhere: the Alabama home was a second home.", "rules": [
        {"id": "ancillary", "pts": 6, "label": "Ancillary letters"}]},
    {"factor": "Co-heirs", "why": "Two or more representatives often have to agree to sell rather than keep.", "rules": [
        {"id": "co_pr", "pts": 4, "label": "Two or more personal representatives or petitioners"}]},
    {"factor": "Recency", "why": "Reach the family before other agents and investors do.", "rules": [
        {"id": "age_10", "pts": 10, "label": "Opened in the last 10 days"},
        {"id": "age_20", "pts": 7, "label": "Opened 11-20 days ago"},
        {"id": "age_30", "pts": 4, "label": "Opened 21-30 days ago"}]},
    {"factor": "Reachable", "why": "A named estate attorney with an address is a reliable first contact.", "rules": [
        {"id": "attorney", "pts": 3, "label": "Estate attorney named with an address"}]},
]
GRADES = [
    {"grade": "A", "min": 70, "meaning": "Beach property with strong sell signals and time to act. Contact this week."},
    {"grade": "B", "min": 55, "meaning": "Beach property with fewer signals. Send the letter."},
    {"grade": "C", "min": 40, "meaning": "Weak property match, a foreclosure outside the beach towns, or a sale within a week. Verify first."},
    {"grade": "D", "min": 0, "meaning": "No beach property found, a foreclosure too far away, or a sale date already passed. Kept for reference."},
]
# Foreclosure notices are scored on their own table: the questions are different.
FC_RULES = [
    {"factor": "Location", "why": "The client lists in the beach towns.", "rules": [
        {"id": "f_core", "pts": 35, "label": "Gulf Shores, Orange Beach or Fort Morgan", "detail": "From the notice's address or the matched parcel"},
        {"id": "f_south", "pts": 15, "label": "Foley, Elberta or Lillian", "detail": "Next to the beach towns"},
        {"id": "f_rest", "pts": 5, "label": "Rest of Baldwin County", "detail": "Shown for completeness, never above grade C"}]},
    {"factor": "Time before the sale", "why": "A home needs time to be listed and sold before the auction, so more time scores higher. Counted on the day you open the page.", "rules": [
        {"id": "f_t30", "pts": 25, "label": "30 or more days to the sale"},
        {"id": "f_t14", "pts": 18, "label": "14 to 29 days to the sale"},
        {"id": "f_t7", "pts": 8, "label": "7 to 13 days to the sale"},
        {"id": "f_t0", "pts": 0, "label": "Under 7 days to the sale", "detail": "Usually too late to list"},
        {"id": "f_tq", "pts": 4, "label": "Sale date not readable in print", "detail": "Check the notice before writing"}]},
    {"factor": "Property found", "why": "A confirmed parcel means a mailing address and a value to work from.", "rules": [
        {"id": "f_parcel", "pts": 10, "label": "Matched to one parcel", "detail": "By parcel number, lot or unit, or street address"},
        {"id": "f_building", "pts": 4, "label": "Building found, unit not resolved"},
        {"id": "f_noparcel", "pts": 0, "label": "Not in the two city parcel layers"}]},
    {"factor": "Owner on the roll", "why": "Shows the tax roll is current, so its mailing address can be used.", "rules": [
        {"id": "f_owner", "pts": 6, "label": "Tax roll owner is the borrower in the notice"}]},
    {"factor": "Second home", "why": "An out-of-town owner is more likely to sell than to move back in.", "rules": [
        {"id": "f_oos", "pts": 10, "label": "Tax bill mails out of state"},
        {"id": "f_other", "pts": 5, "label": "Tax bill mails to a different Alabama address"}]},
    {"factor": "Value", "why": "More value leaves more room for a sale to pay off the loan.", "rules": [
        {"id": "f_v750", "pts": 10, "label": "Appraised $750K or more"},
        {"id": "f_v400", "pts": 8, "label": "Appraised $400K-750K"},
        {"id": "f_v200", "pts": 5, "label": "Appraised $200K-400K"},
        {"id": "f_vlow", "pts": 1, "label": "Appraised under $200K"}]},
]
RULE_BY_ID = {r["id"]: (f["factor"], r) for f in RULES + FC_RULES for r in f["rules"]}


def score_foreclosure(l):
    p, d = l["property"], l["daysToSale"]
    ids = ["f_core" if l["area"] in CORE else "f_south" if l["area"] == "Foley / Elberta" else "f_rest",
           "f_tq" if d is None else "f_t30" if d >= 30 else "f_t14" if d >= 14 else "f_t7" if d >= 7 else "f_t0",
           "f_noparcel" if not p else "f_building" if l["matchConfidence"] == "Building" else "f_parcel"]
    if l["rollMatchesBorrower"]:
        ids.append("f_owner")
        ids += ["f_oos"] if l["ownerOutOfState"] else [] if l["ownerOccupied"] else ["f_other"]
    v = (p or {}).get("value") or 0
    if v:
        ids.append("f_v750" if v >= 750000 else "f_v400" if v >= 400000 else "f_v200" if v >= 200000 else "f_vlow")
    total = max(0, min(100, sum(RULE_BY_ID[i][1]["pts"] for i in ids)))
    grade = next(g["grade"] for g in GRADES if total >= g["min"])
    if (l["area"] not in CORE or (d is not None and d < 7)) and grade in "AB":
        grade = "C"      # outside the client's market, or no time left to list it
    return total, grade, ids


def score(lead):
    ids = []
    best = lead["property"]
    if best:
        ids.append({"Exact": "match_exact", "Name": "match_name", "Initial": "match_initial"}[lead["matchConfidence"]])
        ids.append("area_core" if best["area"] in ("Orange Beach", "Gulf Shores", "Fort Morgan") else "area_other")
        if lead["ownerOutOfState"]:
            ids.append("mail_oos")
        elif not lead["ownerOccupied"]:
            ids.append("mail_other")
        if best.get("homestead"):
            ids.append("homestead")
        v = best.get("value") or 0
        if v >= 750000:
            ids.append("val_750")
        elif v >= 400000:
            ids.append("val_400")
        elif v >= 200000:
            ids.append("val_200")
        elif v > 0:
            ids.append("val_low")
        if lead["propertyType"] == "Condo":
            ids.append("condo")
        if len(lead["matches"]) > 1:
            ids.append("multi")
    else:
        ids.append("match_none")
    k = (lead.get("kind") or "").lower()
    ids.append("kind_admin" if "administration" in k else "kind_will_petition" if "petition" in k
               else "kind_testamentary" if "testamentary" in k else "kind_other")
    if "ancillary" in k:
        ids.append("ancillary")
    if len(lead.get("personalReps") or lead.get("petitioners") or []) >= 2:
        ids.append("co_pr")
    age = lead.get("daysSince")
    if age is not None:
        ids.append("age_10" if age <= 10 else "age_20" if age <= 20 else "age_30")
    if lead.get("attorney", {}).get("address"):
        ids.append("attorney")
    total = max(0, min(100, sum(RULE_BY_ID[i][1]["pts"] for i in ids)))
    grade = next(g["grade"] for g in GRADES if total >= g["min"])
    if not best and grade != "D":
        grade = "D"
    return total, grade, ids


# ---------------------------------------------------------------- attorney directory
ATT_FILE = ROOT / "config" / "attorneys.json"
ATTORNEYS = json.loads(ATT_FILE.read_text(encoding="utf-8")) if ATT_FILE.exists() else {}


def att_key(name):
    t = [x for x in toks(name) if x not in SUFFIX and len(x) > 1]
    return f"{t[0]} {t[-1]}" if len(t) >= 2 else ""


def enrich_attorney(a):
    hit = ATTORNEYS.get(att_key(a.get("name", "")))
    if hit:
        for k in ("phone", "email"):
            if hit.get(k) and not a.get(k):
                a[k] = hit[k]
        a["barListing"] = hit.get("listing")
    return a


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    # today on the Alabama coast, not on this computer
    ap.add_argument("--as-of", default=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).date().isoformat())
    ap.add_argument("--from", dest="start", help=f"first day of the window (default: {WINDOW_DAYS} days before --as-of)")
    a = ap.parse_args()
    as_of = dt.date.fromisoformat(a.as_of)
    start = dt.date.fromisoformat(a.start) if a.start else as_of - dt.timedelta(days=WINDOW_DAYS)

    editions = json.loads((ROOT / "config" / "editions.json").read_text(encoding="utf-8"))
    notices = {}
    ed_stats = []
    printed, texts, divorces = [], [], 0
    for ed in editions:
        text = pdf_text(ed["url"])
        found = parse_notices(text, ed)
        sales = fc.printings(text, ed, page_of)
        printed += sales
        texts.append((ed["date"], text))
        divorces += len(re.findall(r"(?:complaint|petition|action|suit)\s+for\s+(?:a\s+)?divorce|\bDR-\d{4}-\d{4,}", text, re.I))
        ed_stats.append({**ed, "estateNotices": len(found), "saleNotices": len(sales)})
        print(f"{ed['date']} {ed['paper']}: {len(found)} estate, {len(sales)} foreclosure notices")
        for n in found:
            prev = notices.get(n["caseNo"])
            if prev:
                def completeness(x):
                    return (bool(x.get("personalReps") or x.get("petitioners")), bool(x.get("attorneyBlock")), len(x.get("runDates", [])))
                if completeness(n) > completeness(prev):
                    keep_seen, keep_runs = prev["seenIn"], prev.get("runDates", [])
                    prev.clear(); prev.update(n); prev["seenIn"] = keep_seen; prev["runDates"] = keep_runs
                prev["runDates"] = sorted(set(prev.get("runDates", []) + n.get("runDates", [])))
                prev.setdefault("seenIn", []).append({"paper": n["edition"], "date": n["editionDate"], "pdf": n["pdf"], "page": n["page"]})
                for k, v in n.items():
                    prev.setdefault(k, v)
            else:
                n["seenIn"] = [{"paper": n["edition"], "date": n["editionDate"], "pdf": n["pdf"], "page": n["page"]}]
                notices[n["caseNo"]] = n

    parcels = load_parcels()
    idx = build_index(parcels)
    leads = []
    for n in notices.values():
        opened = n.get("lettersDate") or n.get("filedDate") or (n.get("runDates") or [n["editionDate"]])[0]
        if not (start.isoformat() <= opened <= as_of.isoformat()):
            continue
        person = split_person(n["decedent"])
        hits = match(person, parcels, idx)
        order = {"Exact": 0, "Name": 1, "Initial": 2}
        hits.sort(key=lambda h: (order[h[0]], h[1]["area"] not in ("Orange Beach", "Gulf Shores", "Fort Morgan"), -(h[1]["value"] or 0)))
        best_conf, best = (hits[0] if hits else (None, None))
        # When the best hit is only an initial match, keep it only if it is in the beach market
        if best_conf == "Initial" and best["area"] not in ("Orange Beach", "Gulf Shores", "Fort Morgan"):
            hits, best, best_conf = [], None, None
        lead = {
            "leadType": "probate", "id": n["caseNo"], "caseNo": n["caseNo"], "decedent": n["decedent"], "kind": n.get("kind"),
            "opened": opened, "openedBasis": "Letters granted" if n.get("lettersDate") else "Petition filed" if n.get("filedDate") else "First published",
            "filedDate": n.get("filedDate"), "petitioners": n.get("petitioners", []), "petitionerRelation": n.get("petitionerRelation"),
            "lettersDate": n.get("lettersDate"), "runDates": n.get("runDates", []), "hearing": n.get("hearing"),
            "personalReps": n.get("personalReps", []), "prRole": n.get("prRole"), "notified": n.get("notified", []),
            "attorney": enrich_attorney(parse_attorney(n.get("attorneyBlock"))), "noticeText": n["text"], "seenIn": n["seenIn"],
            "daysSince": (as_of - dt.date.fromisoformat(opened)).days,
            "matchConfidence": best_conf, "property": best,
            "matches": [{"confidence": c, **p} for c, p in hits[:6] if c == best_conf or c != "Initial"],
        }
        if best:
            same = street_key(best["site"]) and any(street_key(m) == street_key(best["site"]) for m in best["mail"])
            lead["ownerOccupied"] = bool(same)
            lead["ownerOutOfState"] = bool(best["mailState"] and best["mailState"] in STATES and best["mailState"] != "AL")
            lead["propertyType"] = ptype(best)
        else:
            lead["ownerOccupied"] = lead["ownerOutOfState"] = False
            lead["propertyType"] = None
        lead["score"], lead["grade"], lead["ruleIds"] = score(lead)
        leads.append(lead)

    # Foreclosure sales still ahead, or whose date the print cut off
    sales = fc.repair_dates(fc.combine(printed), texts, as_of.isoformat())
    dropped = {"passed": 0, "passedBeach": 0, "noProperty": 0, "stale": 0}
    for r in sales:
        if not (r.get("address") or r.get("legal")):
            dropped["noProperty"] += 1
            continue
        lead = foreclosure_lead(r, parcels, as_of)
        if lead["daysToSale"] is not None and lead["daysToSale"] < 0:
            dropped["passed"] += 1
            dropped["passedBeach"] += lead["area"] in CORE
            continue
        if lead["saleDate"] is None and (as_of - dt.date.fromisoformat(r["lastSeen"])).days >= 14:
            dropped["stale"] += 1       # no readable date, and the paper stopped running it weeks ago
            continue
        lead["score"], lead["grade"], lead["ruleIds"] = score_foreclosure(lead)
        leads.append(lead)

    leads.sort(key=lambda l: (-l["score"], l["opened"]))
    meta = {
        "sources": [
            {"name": "Probate notices of appointment", "role": "Who died, case number, letters date, personal representative, attorney",
             "publisher": "Gulf Coast Media (Baldwin Times, Islander, Onlooker, Courier)", "home": "https://gulfcoastmedia.com/eeditions/",
             "endpoint": "beta.creativecirclecdn.com/gulfcoast/files/*.pdf (weekly e-edition legal pages)",
             "coverage": "All Baldwin County Probate Court estate notices published in the four papers",
             "asOf": f"Issues {min(e['date'] for e in editions)} to {max(e['date'] for e in editions)}", "count": f"{len(notices)} notices"},
            {"name": "Foreclosure sale notices", "role": "Sale date and postponements, property address or legal description, lender",
             "publisher": "Gulf Coast Media (same four papers)", "home": "https://gulfcoastmedia.com/eeditions/",
             "endpoint": "beta.creativecirclecdn.com/gulfcoast/files/*.pdf (weekly e-edition legal pages)",
             "coverage": "Mortgage, vendor's lien and owners' association foreclosure sales printed in the four papers",
             "asOf": f"Issues {min(e['date'] for e in editions)} to {max(e['date'] for e in editions)}", "count": f"{len(sales)} notices"},
            {"name": "Gulf Shores parcels", "role": "Owner name, tax mailing address, appraised value, subdivision, flood zone",
             "publisher": "City of Gulf Shores GIS (Baldwin County Revenue Commission roll)", "home": "https://gulfshoresal.gov/",
             "endpoint": "services2.arcgis.com/d53H8HWVL7iicQLS/arcgis/rest/services/Parcels_GS/FeatureServer/0",
             "coverage": "Gulf Shores, Fort Morgan and the Gulf Shores planning area", "asOf": "2026 roll, layer last edited May 2026",
             "count": f"{sum(1 for p in parcels if p['layer'].startswith('Gulf')):,} parcels"},
            {"name": "Orange Beach parcels", "role": "Owner name, tax mailing address, appraised value, homestead code, legal description",
             "publisher": "City of Orange Beach GIS (Baldwin County Revenue Commission roll)", "home": "https://www.orangebeachal.gov/",
             "endpoint": "services6.arcgis.com/Nx0Kxzo2nhFhIbCV/arcgis/rest/services/Parcel_export_2023_Dec/FeatureServer/0",
             "coverage": "Orange Beach and south Baldwin outside the Gulf Shores layer", "asOf": "Roll exported Dec 2023",
             "count": f"{sum(1 for p in parcels if p['layer'].startswith('Orange')):,} parcels"},
            {"name": "Alabama State Bar member directory", "role": "Estate attorney phone and email",
             "publisher": "Alabama State Bar", "home": "https://members.alabar.org/Member_Portal/Member_Portal/Member-Search.aspx",
             "endpoint": "", "coverage": "Attorneys named in the notices", "asOf": as_of.isoformat(),
             "count": f"{len(ATTORNEYS)} attorneys"},
        ],
        "notUsed": [
            {"name": "Divorce filings: Alacourt", "home": "https://v2.alacourt.com/",
             "why": f"Alabama's court record service is paid, and its agreement forbids commercial use and pulling cases in bulk. The newspapers were searched too: {divorces or 'no'} divorce notices in the {len(editions)} issues read.",
             "use": "The Circuit Clerk in Bay Minette can answer a question about one case. A family law attorney referral is the practical route to these sellers."},
            {"name": "Bank-owned and auction listings (HUD Homestore, HomePath, Auction.com, Xome)", "home": "https://www.hudhomestore.gov/",
             "why": "These list homes after the owner has lost them, or their rules do not allow automated reading.",
             "use": "Worth a manual look for buyers, not for listing leads."},
            {"name": "Baldwin County Probate Court case inquiry (DuProcess)", "home": "https://probatecourt.baldwincountyal.gov/DuProcessCourtInquiry",
             "why": "Behind a Cloudflare human-verification check, so it cannot be read automatically.",
             "use": "Look up a case number from this dashboard to see the docket and filings."},
            {"name": "Alabama Public Notices (Alabama Press Association)", "home": "https://www.alabamapublicnotices.com/",
             "why": "Full notice text sits behind a captcha, and the terms of use forbid automated collection or putting notices in a database.",
             "use": "Search it by hand for Baldwin County 'estate' notices to cross-check."},
            {"name": "Baldwin County Revenue Commission parcel service", "home": "https://isv.kcsgis.com/al.baldwin_revenue/",
             "why": "The county's map service requires a token, so the city parcel layers are used instead.",
             "use": "Open the parcel viewer to confirm owner, deed and sale history before writing."},
            {"name": "Gulf Coast Media obituaries", "home": "https://gulfcoastmedia.com/obituaries/",
             "why": "Checked as an early, pre-probate signal: 3 obituaries ran in the first window and none named an owner of a beach-area parcel.",
             "use": "Worth a weekly glance; an obituary often comes weeks before the estate notice."},
        ],
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "asOf": as_of.isoformat(), "windowStart": start.isoformat(), "windowDays": (as_of - start).days, "dropped": dropped, "salesParsed": len(sales),
        "editions": ed_stats, "noticesParsed": len(notices), "rules": RULES, "fcRules": FC_RULES, "grades": GRADES,
        "parcels": {"gulfShores": sum(1 for p in parcels if p["layer"].startswith("Gulf")),
                    "orangeBeach": sum(1 for p in parcels if p["layer"].startswith("Orange"))},
    }
    (ROOT / "data" / "leads.json").write_text(json.dumps({"meta": meta, "leads": leads}, indent=1), encoding="utf-8")
    for t in ("probate", "foreclosure"):
        ls = [l for l in leads if l["leadType"] == t]
        print(f"{t}: {len(ls)} leads, {sum(1 for l in ls if l['property'])} matched, grades " + " ".join(f"{g}{sum(l['grade'] == g for l in ls)}" for g in "ABCD"))
    print("left out:", dropped, "| divorce notices found:", divorces)


if __name__ == "__main__":
    main()
