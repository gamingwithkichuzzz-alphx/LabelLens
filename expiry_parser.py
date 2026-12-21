"""expiry_parser.py - finds the manufacture (MFD) and expiry (EXP) dates in label text.

parse_label(text) returns:
  {"exp": "2027-03-31" or None, "mfd": "2026-01-01" or None,
   "status": "ok" | "review" | "not_found",
   "notes": [...], "found": [...], "expired": True/False}

"ok"        -> labelled EXP date read cleanly
"review"    -> something was guessed or ambiguous: the shopkeeper MUST confirm
"not_found" -> no date at all: type it by hand
"""
import calendar
import re
import unicodedata
from datetime import date, timedelta

MONTHS = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
          "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
MON = (r"(JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUN(?:E)?|JUL(?:Y)?|"
       r"AUG(?:UST)?|SEP(?:T(?:EMBER)?)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)")

# Kannada / Hindi words -> English keywords
NATIVE = {"ಮುಕ್ತಾಯ": "EXP", "ತಯಾರಿಕೆ": "MFD", "समाप्ति": "EXP", "एक्सपायरी": "EXP", "निर्माण": "MFD"}

# Every way a label may say "manufactured" or "expires" -> one standard word
KEYWORDS = [
    (r"\bDATE\s+OF\s+(?:MANUFACTUR\w*|MFG|MFD|PACKING|PACKAGING)\b", "MFD"),
    (r"\b(?:MANUFACTUR\w*|MFG|MFD|MPD|MFO|PKD|PACKED|PACKING|PACKAGING)\b\.?(?:\s*(?:DATE|ON|IN))?", "MFD"),
    (r"\b(?:BEST\s*BEFORE|USE\s*BEFORE|USE\s*BY|USE\s*WITHIN|CONSUME\s*BEFORE|SHELF\s*LIFE|"
     r"EXPIR\w*|EXP|EXR|EXF|EKP|BB)\b\.?(?:\s*(?:DATE|ON))?", "EXP"),
]

# Letters that OCR often confuses with digits (only fixed inside number-like words)
OCR_FIX = str.maketrans("OIL|SBZ", "0111582")

REL = re.compile(r"\bEXP\b\D{0,20}?(\d{1,3})\s*(MONTHS?|MTHS?|YEARS?|YRS?|DAYS?|WEEKS?)\b")
PRICE_BEFORE = re.compile(r"(MRP|RS|INR|PRICE|₹)\W{0,6}$")


def _digit(c):
    """Turn Kannada / Hindi digits into 0-9."""
    if c.isdigit() and not c.isascii():
        try:
            return str(unicodedata.digit(c))
        except ValueError:
            return c
    return c


def _fix_token(m):
    tok = m.group(0)
    alnum = [c for c in tok if c.isalnum()]
    digits = sum(c.isdigit() for c in alnum)
    if digits and digits * 2 >= len(alnum):
        return tok.translate(OCR_FIX)
    return tok


def _clean(text):
    s = "".join(_digit(c) for c in text)
    for word, eng in NATIVE.items():
        s = s.replace(word, f" {eng} ")
    s = s.upper().replace(":", " ").replace("–", "-").replace("—", "-")
    for pattern, tag in KEYWORDS:
        s = re.sub(pattern, f" {tag} ", s)
    return re.sub(r"(?<![A-Z])[0-9OILSBZ|][0-9OILSBZ|./\-]*(?![A-Z])", _fix_token, s)


def _year(s):
    y = int(s)
    return y + 2000 if len(s) <= 2 else y


def _valid(y, m, d=None):
    if not (2000 <= y <= 2100 and 1 <= m <= 12):
        return False
    return d is None or 1 <= d <= calendar.monthrange(y, m)[1]


def _find_dates(t):
    """Return every date-looking piece of text as dicts (sorted by position)."""
    taken = [False] * len(t)
    found = []

    def claim(m, y, mo, d=None, note=None):
        if any(taken[m.start():m.end()]) or not _valid(y, mo, d):
            return
        if PRICE_BEFORE.search(t[max(0, m.start() - 8):m.start()]):
            return  # looks like a price such as "MRP 10.25"
        for i in range(m.start(), m.end()):
            taken[i] = True
        found.append(dict(start=m.start(), end=m.end(), y=y, m=mo, d=d, note=note,
                          text=t[m.start():m.end()].strip()))

    # 2027-03-15
    for m in re.finditer(r"(?<!\d)(\d{4})[./\-](\d{1,2})[./\-](\d{1,2})(?!\d)", t):
        claim(m, int(m[1]), int(m[2]), int(m[3]))
    # MARCH 15, 2027
    for m in re.finditer(r"(?<![A-Z])" + MON + r"(?![A-Z])\.?\s*(\d{1,2}),?\s+(\d{4})(?!\d)", t):
        claim(m, int(m[3]), MONTHS[m[1][:3]], int(m[2]))
    # 15 MAR 2027 / 15MAR27 / MAR-27 / MAR 2027
    for m in re.finditer(r"(?:(?<!\d)(\d{1,2})\s*[.\-/ ]?\s*)?(?<![A-Z])" + MON + r"(?![A-Z])\.?[\s.,\-/]*(\d{4}|\d{2})(?!\d)", t):
        claim(m, _year(m[3]), MONTHS[m[2][:3]], int(m[1]) if m[1] else None)
    # 15/03/2027  15.03.27  (same separator twice)
    for m in re.finditer(r"(?<!\d)(\d{1,2})([./\-])(\d{1,2})\2(\d{4}|\d{2})(?!\d)", t):
        a, b, y = int(m[1]), int(m[3]), _year(m[4])
        if a > 12 and b <= 12:
            claim(m, y, b, a)
        elif a <= 12 and b > 12:
            claim(m, y, a, b, "read as month/day")
        elif a <= 12 and b <= 12:
            claim(m, y, b, a, "day/month order is ambiguous (assumed day first)" if a != b else None)
    # 15 03 2027
    for m in re.finditer(r"(?<!\d)(\d{1,2}) (\d{1,2}) (\d{4})(?!\d)", t):
        a, b = int(m[1]), int(m[2])
        if a > 12 and b <= 12:
            claim(m, int(m[3]), b, a)
        elif a <= 12 and b <= 12:
            claim(m, int(m[3]), b, a, "day/month order is ambiguous (assumed day first)" if a != b else None)
    # 03/2027  03-27  (month + year only)
    for m in re.finditer(r"(?<!\d)(\d{1,2})([./\-])(\d{4}|\d{2})(?!\d)", t):
        note = "could also be day/month" if len(m[3]) == 2 and int(m[3]) <= 12 else None
        claim(m, _year(m[3]), int(m[1]), None, note)
    for m in re.finditer(r"(?<!\d)(\d{1,2}) (\d{4})(?!\d)", t):
        claim(m, int(m[2]), int(m[1]))
    return sorted(found, key=lambda x: x["start"])


def _label_dates(t, dates):
    """Decide which date follows which keyword (EXP / MFD)."""
    kws = [(m.start(), m.end(), m.group(1)) for m in re.finditer(r"\b(MFD|EXP)\b", t)]
    pending, prev_end = [], 0
    for d in dates:
        gap = [k for k in kws if prev_end <= k[0] and k[1] <= d["start"]]
        if gap and d["start"] - gap[-1][1] <= 30:
            pending.extend(k[2] for k in gap)
        elif gap:
            pending = []
        d["role"] = pending.pop(0) if pending else None
        prev_end = d["end"]


def _to_date(d, role):
    day = d["d"]
    if day is None:
        day = calendar.monthrange(d["y"], d["m"])[1] if role == "EXP" else 1
    return date(d["y"], d["m"], day)


def _add_months(d, n, month_only):
    idx = d.year * 12 + d.month - 1 + n
    y, m = divmod(idx, 12)
    m += 1
    last = calendar.monthrange(y, m)[1]
    return date(y, m, last if month_only else min(d.day, last))


def parse_label(text):
    t = _clean(text or "")
    notes = []

    # "BEST BEFORE 6 MONTHS FROM MANUFACTURE" -> remember it, then hide it from the date search
    rel = REL.search(t)
    if rel:
        t = t[:rel.start()] + " " * (rel.end() - rel.start()) + t[rel.end():]

    dates = _find_dates(t)
    _label_dates(t, dates)
    exp_d = next((d for d in dates if d["role"] == "EXP"), None)
    mfd_d = next((d for d in dates if d["role"] == "MFD"), None)
    unl = [d for d in dates if d["role"] is None]
    exp = _to_date(exp_d, "EXP") if exp_d else None
    mfd = _to_date(mfd_d, "MFD") if mfd_d else None
    guessed = False
    used = [d for d in (exp_d, mfd_d) if d]

    if rel:
        n, unit = int(rel[1]), rel[2]
        if not mfd_d and len(unl) == 1:
            mfd_d = unl.pop()
            mfd = _to_date(mfd_d, "MFD")
            used.append(mfd_d)
            notes.append("Assumed the only date on the label is the manufacture date.")
            guessed = True
        if exp is None and mfd:
            month_only = mfd_d["d"] is None
            if unit.startswith("D"):
                exp = mfd + timedelta(days=n)
            elif unit.startswith("W"):
                exp = mfd + timedelta(weeks=n)
            else:
                exp = _add_months(mfd, n * (12 if unit.startswith("Y") else 1), month_only)
            notes.append(f"Expiry calculated from the manufacture date plus {n} {unit.lower()}.")
        elif exp is None:
            notes.append(f"Label says {n} {unit.lower()} shelf life but no manufacture date was found.")

    if exp is None and unl:
        if len(unl) == 1:
            exp = _to_date(unl[0], "EXP")
            used.append(unl[0])
            notes.append("Only one date found and no EXP/MFD word next to it - please confirm it is the expiry date.")
        else:
            ordered = sorted(unl, key=lambda d: (d["y"], d["m"], d["d"] or 0))
            if mfd is None:
                mfd = _to_date(ordered[0], "MFD")
                used.append(ordered[0])
            exp = _to_date(ordered[-1], "EXP")
            used.append(ordered[-1])
            notes.append("Dates had no EXP/MFD words - assumed the earlier is manufacture and the later is expiry.")
        guessed = True

    for d in used:
        if d["note"]:
            notes.append(f"{d['text'].title()}: {d['note']}.")
            guessed = True
    if exp and mfd and exp <= mfd:
        notes.append("Expiry date is not after the manufacture date - one of them was misread.")
        guessed = True

    if exp is None:
        status = "not_found"
        notes.append("No expiry date could be read. Type it in by hand.")
    else:
        status = "review" if guessed else "ok"
    expired = bool(exp and exp < date.today())
    if expired:
        notes.append("This date is already in the past - the product has expired.")
    return {"exp": exp.isoformat() if exp else None, "mfd": mfd.isoformat() if mfd else None,
            "status": status, "notes": notes, "expired": expired,
            "found": [{"text": d["text"], "role": d["role"]} for d in dates]}


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(parse_label(" ".join(sys.argv[1:]) or "MFD 01/2026 EXP 12/2026"), indent=2, ensure_ascii=False))
