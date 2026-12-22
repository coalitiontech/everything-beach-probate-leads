"""Read Baldwin County foreclosure sale notices from newspaper text.

Alabama lenders foreclose by publishing a notice of sale once a week for three
weeks. The papers set those notices in narrow columns, so one printing of a
notice is often cut in the middle and followed by an unrelated advert. Each
printing is therefore read only up to the point where it is cut, and the fields
are combined across the three weeks. A field that no printing shows in one
piece stays empty: nothing is guessed.

Borrower names are used only to recognise repeats. They are not returned.
"""
import datetime as dt
import hashlib
import re

MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
MON = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"

START = re.compile(
    r"default\s+(?:having\s+(?:be(?:en|ing)\s+made|occurred)|has\s+(?:occurred|been\s+made))\s+(?:in|of|under)\s+(?:the\s+)?"
    r"(?:payment|terms|performance|covenants|indebtedness)"
    r"|default\s+made\s+in\s+the\s+payment\s+of\s+the\s+indebtedness\s+owed", re.I)

DUES = re.compile(r"association\s+dues|dues\s+and\s+assessments|assessments\s+or\s+charges", re.I)

# Where another notice, an advert or a page furniture line takes over.
BREAK = re.compile(
    r"<<<PAGE|(?:CONTINUATION OF )?(?:NOTICE OF )?(?:MORTGAGE )?FORECLOSURE SALE\b(?=\.? (?:STATE|BALDWIN|Default|The following))"
    r"|NOTICE OF (?:SALE UNDER|FORECLOSURE|DISSOLUTION|PUBLIC|ADOPTION|HEARING|INTENT|APPOINTMENT|COMPLETION|ORDINANCE)"
    r"|VENDOR.S LIEN(?: FORECLOSURE NOTICE)? (?=Default)|IN THE (?:CIRCUIT|PROBATE|DISTRICT|JUVENILE) COURT"
    r"|In the Probate Court of|INVITATION TO BID|ADVERTISEMENT FOR BIDS|REQUEST FOR (?:PROPOSALS?|QUALIFICATIONS)"
    r"|BALDWIN COUNTY COMMISSION NOTICE|Notice of Adoption|Notice of Appointment|Public Notice|Legal Notice\b"
    r"|LEGAL ?NOTICES|GULFCOASTMEDIA\.COM|Sealed bids|STATE OF ALABAMA\)? (?:PROBATE|COUNTY OF BALDWIN)"
    r"|WATER DAMAGE CLEANUP|SELLING a |ADVERTISE STATEWIDE|Call (?:Now|Today|1-8)|1-8\d\d-\d{3}-\d{4}"
    r"|Extra Space Storage|www\.Life55plus|RV AND BOAT STORAGE|NOTICE TO (?:CREDITORS|CONTRACTORS)|LEGAL NOTICE")
RUN_LINE = re.compile(MON + r"\s+\d{1,2}(?:\s*[-,;]\s*(?:" + MON + r"\s+)?\d{1,2})+\s*[,;]\s*\d{4}")

DATE = (r"(?:(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+day\s+of\s+(" + MON + r"),?\s+(\d{4})"
        r"|(?:the\s+)?(" + MON + r")\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"
        r"|(?:the\s+)?(\d{1,2})/(\d{1,2})/(\d{4}|\d{2}))")
ADDRESS = re.compile(
    r"(?:commonly\s+known\s+as|physical\s+address|\bAddress(?=:)|property\s+(?:street\s+)?address(?:\s+is)?|street\s+address"
    r"|address\s+for\s+information(?:al)?(?:\s+purposes)?(?:\s+only)?|informational\s+purposes(?:\s+only)?"
    r"|property\s+is\s+known\s+as|known\s+as)"
    r"(?:[^:\d]{0,60}:)?\s*(?:is\s+|as\s+)?:?\s*"
    r"(\d{1,6}\s+[A-Za-z0-9 .,#'&/\-]{4,80}?,?\s*(?:AL|Alabama)\.?,?\s*(36\d{3})(?:-\d{4})?)", re.I)
LEGAL = re.compile(
    r"(?:to[- ]?wit|described\s+in\s+the\s+referenced\s+Mortgage)\s*[:;.]?\s*(.{15,900}?)(?=\s*(?:Said\s+property|For\s+informational|Property\s+(?:Street|Address)|Address\s+for"
    r"|This\s+(?:property|sale|conveyance)|THIS\s+PROPERTY|Notice\s+of\s+this|LESS\s+AND\s+EXCEPT|TOGETHER\s+WITH|Subject\s+to|SUBJECT\s+TO|SOURCE|$))", re.S)


# The same line when the column stops before the town and ZIP.
ADDRESS_PART = re.compile(r"(?:commonly\s+known\s+as|property\s+address(?:\s+is)?:?)\s*:?\s*(\d{1,6}\s+[A-Za-z][A-Za-z0-9 .'\-]{3,40}),", re.I)


def flatten(text):
    """One line of text: hyphenated line ends re-joined, spaces collapsed."""
    text = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", text)
    return re.sub(r"\s+", " ", text)


def to_iso(groups):
    d1, m1, y1, m2, d2, y2, m3, d3, y3 = groups
    try:
        if d1:
            return dt.date(int(y1), MONTHS[m1.lower()], int(d1)).isoformat()
        if m2:
            return dt.date(int(y2), MONTHS[m2.lower()], int(d2)).isoformat()
        return dt.date(int(y3) + (2000 if len(y3) == 2 else 0), int(m3), int(d3)).isoformat()
    except ValueError:
        return None


def keys(seg):
    """Everything that identifies this notice whichever week it ran: the mortgage's recording
    number, the borrower wording, the property. Two printings that share one key are one notice."""
    out = set()
    rec = re.search(r"((?:Instrument|\bInst\.?|\bDoc(?:ument)?\.?)\s*(?:Numbers?|No\.?|\#)?\s*\#?:?\s*(?:\d{4}-)?(\d{6,12})|(?:MTG\s+)?Book\s+(\d{4}),?\s+Page\s+(\d{5,8}))", seg, re.I)
    # An owners' association cites its declaration, which is the same number for every unit it forecloses on.
    if rec and not DUES.search(seg[:200]):
        out.add("rec:" + (rec.group(2) or rec.group(4)))
    case = re.search(r"CASE\s+NO\.?:?\s*(CV-\d{4}-\d{5,7})", seg, re.I)
    if case:
        out.add("case:" + case.group(1))
    who = borrower(seg)
    if who:
        k = re.sub(r"[^a-z0-9]", "", who.lower())
        if len(k) >= 10:
            out.add("who:" + k[:24])
    a = ADDRESS.search(seg)
    if a:
        out.add("adr:" + re.sub(r"[^a-z0-9]", "", a.group(1).lower())[:18] + a.group(2))
    return out


def borrower(seg):
    """Used to recognise repeats and to confirm a parcel's owner. Never written to the page."""
    m = (re.search(r"executed\s*(?:on\s+" + MON + r"\s+\d{1,2},\s+\d{4},?\s+)?by\s*(.{5,140})", seg, re.I)
         or re.search(r"executed\s+to\s+.{5,260}?\s+on\s+" + MON + r"\s+\d{1,2},\s+\d{4},?\s+by\s+(.{5,140})", seg, re.I)
         or re.search(r"\bmortgage\s+(?:from|given\s+by)\s+(.{5,140})", seg, re.I)
         or re.search(r"retained\s+in\s+deed\s+from\s+.{4,90}?\s+to\s+(.{5,140})", seg, re.I)
         or re.search(r"as\s+Vendor,\s+in\s+deed\s+to\s+(.{5,140})", seg, re.I)
         or re.search(r"Association,\s+Inc\.,?\s+by\s+(.{5,140})", seg, re.I))
    if not m:
        return None
    who = re.split(r",?\s+(?:to\s+(?=[A-Z])|the\s+owners?\b|originally|in\s+favor|dated|husband|wife|a\s+(?:single|married|unmarried)|an\s+unmarried"
                   r"|married|unmarried|single|as\s+|and\s+recorded|and\s+authorizing|on\s+the|for\s+and\s+during|said\b|whose)", m.group(1), maxsplit=1)[0]
    who = who.strip(" ,.;")
    return None if re.search(r"electronic\s+registration", who, re.I) else who


def sale_dates(seg):
    """(current sale date, was it postponed). The date after a postponement wins."""
    current, moved = None, False
    lead = re.search(r"\bwill,?\s+on\s+" + DATE + r",?\s+sell", seg, re.I)
    m = re.search(r"(?:will\s+(?:be\s+)?s(?:ell|old)|shall\s+sell|proceed\s+to\s+sell|offer\s+for\s+sale|public\s+outcry)(.{0,700})", seg, re.I | re.S)
    if lead:
        current = to_iso(lead.groups())
    elif m:
        d = re.search(r"\bon\s+(?:\w+day,?\s+)?" + DATE, m.group(1), re.I) or re.search(DATE, m.group(1), re.I)
        if d:
            current = to_iso(d.groups())
    for p in re.finditer(r"postponed|continued\s+(?:to|until)|rescheduled", seg, re.I):
        tail = seg[p.start():p.start() + 600]
        before = seg[max(0, p.start() - 110):p.start()]
        olds = {to_iso(d) for d in re.findall(DATE, before, re.I)} if re.search(r"(?:sale\s+of|scheduled\s+for)\s", before, re.I) else set()
        on = re.match(r"postponed\s+(?:on|from)\s+" + DATE, tail, re.I)
        if on:
            olds.add(to_iso(on.groups()))
        if olds and current not in olds:
            continue          # it moves some other sale: the column ran on into the next notice
        n = re.search(r"(?:shall\s+be\s+held\s+on|will\s+be\s+held\s+on|\buntil|\bto(?:\s+be\s+held\s+on)?)\s+" + DATE, tail, re.I)
        if n and to_iso(n.groups()):
            current, moved = to_iso(n.groups()), True
    return current, moved


def fields(seg):
    out = {}
    out["saleDate"], out["postponed"] = sale_dates(seg)
    a = ADDRESS.search(seg)
    if a:
        adr = re.sub(r"(?<=[A-Za-z])-\s(?=[A-Za-z])", "", re.sub(r"\s+", " ", a.group(1)))
        out["address"] = re.sub(r"\s+,", ",", adr).strip(" ,.")
        out["zip"] = a.group(2)
    else:
        part = ADDRESS_PART.search(seg)
        if part:
            out["address"] = part.group(1).strip()
    lg = LEGAL.search(seg)
    if not lg:
        lg = re.search(r"to[- ]?wit\s*[:;.]?\s*(.{15,400})", seg, re.I | re.S)
    if lg:
        out["legal"] = lg.group(1).strip(" ,.;")
    tax = re.search(r"(?:Tax\s+ID|Parcel(?:/Tax)?(?:\s+(?:ID|Number|No\.?))?|PPIN|APN)\s*#?\s*:?\s*([0-9]{2}-[0-9][0-9.\-]{8,}[0-9])", seg, re.I)
    if tax:
        out["taxId"] = tax.group(1)
    pin = re.search(r"\bPIN\s*\#?:?\s*(\d{4,7})\b", seg)
    if pin:
        out["pin"] = pin.group(1)
    u = re.search(r"[Tt]he\s+undersigned,?\s+(.{4,120}?),?\s+(?:\(|under\s+and\s+by|not\s+in\s+its|as\s+(?:Mortgagee|Transferee|holder))", seg)
    v = re.search(r"(?:transferred|assigned)(?:\s+(?:and|or)\s+(?:transferred|assigned))?\s+to\s+(.{4,120}?)\s+(?:by|as\s+reflected|recorded|,?\s*and\s+)", seg)
    w = (re.search(r"assigned\s+to\s+([A-Z][^;]{3,60}?),\s+(?:not\s+in\s+its|its\s+successors)", seg)
         or re.search(r"(?:^|[.,;]\s*)([A-Z][A-Za-z&' ]{2,60}?(?:,\s*(?:LLC|N\.A\.|Inc\.?))?(?:\s+f/k/a\s+[A-Za-z&' ]{3,50})?),?\s+(?:the\s+current\s+holder,?\s+)?under\s+and\s+by\s+virtue", seg))
    if u or v or w:
        who = re.split(r",?\s+(?:notice\s+is|under\s+and|as\s+successor|f/k/a|its\s+successors|not\s+in\s+its|solely)|\.\s+[A-Z]", (u or v or w).group(1), maxsplit=1, flags=re.I)[0]
        who = re.sub(r"(?<=[a-z])(?=(?:Corporation|Company|Bank)\b)", " ", re.sub(r"(?<=[A-Z])-\s(?=[A-Z])", "", who))
        out["lender"] = re.sub(r"\bN\.A$", "N.A.", who.strip(" ,."))
    out["vendorLien"] = bool(re.search(r"vendor.s\s+lien", seg[:700], re.I))
    f = re.search(r"([A-Z][A-Za-z&.,' ]{3,60}?(?:LLP|LLC|P\.?\s?C\.?|PLLC|P\.A\.)),?\s+(?:as\s+counsel|Attorneys?\s+for|\(?attorney)", seg)
    if f:
        out["firm"] = f.group(1).strip(" ,")
    return out


def printings(text, edition, page_of):
    """Every printing of a foreclosure notice in one issue, cut where the column breaks."""
    found = []
    text = flatten(text)
    marks = [m.start() for m in START.finditer(text)]
    for i, s in enumerate(marks):
        stop = marks[i + 1] if i + 1 < len(marks) else len(text)
        seg = text[s:min(stop, s + 9000)]
        b = BREAK.search(seg, 60)
        run = RUN_LINE.search(seg, 200)
        end = min([x for x in (b.start() if b else None, run.end() if run else None) if x is not None] or [len(seg)])
        head = text[max(0, s - 420):s]
        court = head.rfind("Order entered in the Circuit Court")
        body = (head[court:] if court >= 0 else "") + seg[:end]
        k = keys(body)
        if not k or re.search(r"association\s+(?:lien|dues)|dues\s+and\s+assessments|assessments\s+or\s+charges", seg[:200], re.I):
            # An association's lien often has no mortgage number to go by. Its opening words name the parties, so they tie its weeks together.
            k = k | {"txt:" + re.sub(r"[^a-z0-9]", "", seg[:240].lower())}
        if len(body) > 60:
            found.append({"keys": k, "text": body, "whole": bool(run and run.end() == end),
                          "lienHead": bool(re.search(r"VENDOR.S\s+LIEN", head[-90:], re.I)), "association": court >= 0,
                          "paper": edition["paper"], "date": edition["date"], "pdf": edition["url"], "page": page_of(text, s)})
    return found


def same_notice(a, b):
    """Share a key, and do not carry two different recording numbers (those are two mortgages)."""
    if not a & b:
        return False
    ra, rb = ({k for k in x if k.startswith(("rec:", "case:"))} for x in (a, b))
    return not (ra and rb and not ra & rb)


def group(items):
    """Printings of one notice, put together. Those with a recording number go first."""
    groups = []
    for p in sorted(items, key=lambda p: not any(k.startswith(("rec:", "case:")) for k in p["keys"])):
        hit = [g for g in groups if same_notice(g["keys"], p["keys"])]
        if len(hit) > 1:                      # an address or name that fits two mortgages proves nothing
            hit = hit[:1] if any(k.startswith(("rec:", "case:")) for k in p["keys"]) else []
        new = {"keys": set(p["keys"]), "items": [p]}
        for g in hit:
            new["keys"] |= g["keys"]
            new["items"] = g["items"] + new["items"]
            groups.remove(g)
        groups.append(new)
    return groups


def combine(items):
    """One record per notice, fields gathered from all its printings. The latest printing's sale date wins."""
    out = []
    for g in group(items):
        ps = sorted(g["items"], key=lambda p: p["date"])
        rec, seen = {"conflicts": []}, {}
        read = [fields(p["text"]) for p in ps]
        towns = {re.sub(r"[^a-z]", "", (f.get("address") or "").lower())[-22:] for f in read if f.get("zip")}
        if len({f["zip"] for f in read if f.get("zip")}) > 1 or len(towns) > 1:
            # The column jumped into another notice in one week. Keep the property only from printings
            # where the town in the address is also the town in the legal description.
            for f in read:
                town = re.search(r"(?:City|Town)\s+of\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", f.get("legal") or "")
                if not (f.get("address") and town and town.group(1).lower() in f["address"].lower()):
                    for k in ("address", "zip", "legal", "taxId", "pin"):
                        f.pop(k, None)
        for p, f in zip(ps, read):
            for k, v in f.items():
                if v not in (None, "", False):
                    seen.setdefault(k, []).append((p["date"], v))
        for k, vals in seen.items():
            if k == "saleDate":
                rec[k] = vals[-1][1]
            elif k == "legal":
                rec[k] = max((v for _, v in vals), key=len)
            elif k == "vendorLien":
                rec[k] = True
            else:
                same, counts = {}, {}
                for _, v in vals:
                    n = re.sub(r"[^a-z0-9]", "", str(v).lower())
                    same[n] = v
                    counts[n] = counts.get(n, 0) + 1
                if len(same) > 1 and k in ("address", "taxId", "pin"):
                    rec["conflicts"].append(k)
                    rec[k + "Options"] = list(same.values())
                rec[k] = same[max(counts, key=counts.get)]
        last = ps[-1]["date"]
        # Moved when the notice says so, or when a later week prints a later date.
        dates = [f["saleDate"] for f in read if f.get("saleDate")]
        rec["postponed"] = bool(dates) and (dates[-1] > dates[0] or any(f["postponed"] and f["saleDate"] == dates[-1] for f in read))
        # A date already past when the notice was still being printed is a cut-off postponement or a misprint.
        rec["printedSaleDate"] = rec.get("saleDate")
        rec["saleDateUnclear"] = bool(rec.get("saleDate") and rec["saleDate"] < last)
        if rec["saleDateUnclear"]:
            rec["saleDate"] = None
        rec["lienType"] = ("Condo or owners' association lien" if any(p["association"] for p in ps) or DUES.search(ps[0]["text"][:200])
                           else "Vendor's lien" if rec.pop("vendorLien", False) or any(p["lienHead"] for p in ps) else "Mortgage")
        rec.pop("vendorLien", None)
        stable = sorted(k for k in g["keys"] if k.startswith(("rec:", "case:"))) or sorted(g["keys"])
        rec["id"] = "F" + hashlib.sha1(stable[0].encode()).hexdigest()[:10]
        rec["firstSeen"], rec["lastSeen"] = ps[0]["date"], last
        rec["complete"] = any(p["whole"] for p in ps)
        rec["seenIn"] = [{k: p[k] for k in ("paper", "date", "pdf", "page")} for p in ps]
        rec["_who"] = max((borrower(p["text"]) or "" for p in ps), key=len)
        rec["_keys"] = g["keys"]
        out.append(rec)
    return out


# ------------------------------------------------------- postponements cut off in print
def _date_at(s):
    m = re.match(r"\s*" + DATE, s, re.I)
    return to_iso(m.groups()) if m else None


def postponement_edges(text):
    """{old sale date: {new sale dates}} from every postponement sentence in an issue, attached or not."""
    text = flatten(text)
    edges = {}

    def add(old, new):
        if old and new and new > old:
            edges.setdefault(old, set()).add(new)

    for m in re.finditer(r"postponed\s+(until|from|on)\s+", text, re.I):
        word, after = m.group(1).lower(), text[m.end():m.end() + 420]
        before = text[max(0, m.start() - 110):m.start()]
        if word == "until":
            olds = re.findall(DATE, before, re.I)
            if olds and re.search(r"(?:sale\s+of|scheduled\s+for)\s", before, re.I):
                add(to_iso(olds[-1]), _date_at(after))
        elif word == "from":
            u = re.search(r"\buntil\s+", after[:60], re.I)
            if u:
                add(_date_at(after), _date_at(after[u.end():]))
        else:
            h = re.search(r"\bheld\s+on\s+", after, re.I)
            if h:
                for d in re.findall(DATE, after[:h.start()], re.I)[:4]:
                    add(to_iso(d), _date_at(after[h.end():]))
    return edges


def repair_dates(records, issues, as_of):
    """Give a notice its postponed date when exactly one notice and one new date fit. issues: [(date, text)]"""
    edges = {}
    for _, text in issues:
        for old, new in postponement_edges(text).items():
            edges.setdefault(old, set()).update(new)
    unclear = [r for r in records if r["saleDateUnclear"]]
    for r in unclear:
        old = r["printedSaleDate"]
        if sum(x["printedSaleDate"] == old for x in unclear) != 1:
            continue
        seen = {old}
        while old in edges and len(edges[old]) == 1:
            old = next(iter(edges[old]))
            if old in seen:
                break
            seen.add(old)
        if old != r["printedSaleDate"] and old >= r["lastSeen"]:
            r["saleDate"], r["saleDateUnclear"], r["postponed"] = old, False, True
    return records
