"""test_parser.py - run with:  python test_parser.py
Each row: (label text, expected expiry, expected manufacture, expected status).
Use the final score in your project report."""
from expiry_parser import parse_label

CASES = [
    ("MFD 01/2026 EXP 12/2026", "2026-12-31", "2026-01-01", "ok"),
    ("EXP: 15.03.27", "2027-03-15", None, "ok"),
    ("BB 03-27", "2027-03-31", None, "ok"),
    ("USE BEFORE 15 MAR 2027", "2027-03-15", None, "ok"),
    ("Best Before 6 months from date of manufacture. MFD 01/2026", "2026-07-31", "2026-01-01", "ok"),
    ("MFD 15/03/2026 USE WITHIN 3 DAYS", "2026-03-18", "2026-03-15", "ok"),
    ("EXR O3/2O27", "2027-03-31", None, "ok"),
    ("MFG 05/2026 EXP 04/2028", "2028-04-30", "2026-05-01", "ok"),
    ("MFD EXP\n01/26 12/27", "2027-12-31", "2026-01-01", "ok"),
    ("Batch No: A1234  MRP Rs. 45.00 inclusive of all taxes", None, None, "not_found"),
    ("MRP 10.25 EXP 03/2027", "2027-03-31", None, "ok"),
    ("03/2027", "2027-03-31", None, "review"),
    ("01/2026 12/2027", "2027-12-31", "2026-01-01", "review"),
    ("EXP 05/03/2027", "2027-03-05", None, "review"),
    ("EXP 25/12/2026", "2026-12-25", None, "ok"),
    ("Expiry Date: 2027-03-15", "2027-03-15", None, "ok"),
    ("EXP MAR-27", "2027-03-31", None, "ok"),
    ("PKD 12JAN26 BEST BEFORE 12JAN27", "2027-01-12", "2026-01-12", "ok"),
    ("EXP 15/03/2025 MFD 15/03/2026", "2025-03-15", "2026-03-15", "review"),
    ("EXP ೧೫/೦೩/೨೦೨೭", "2027-03-15", None, "ok"),
    ("EXP १५/०३/२०२७", "2027-03-15", None, "ok"),
    ("100% pure cow ghee", None, None, "not_found"),
    ("Use within 24 months of manufacture, MFD 02/2026", "2028-02-29", "2026-02-01", "ok"),
    ("Mfd. Date: 3 Jan 2026 Exp. Date: 2 Jan 2027", "2027-01-02", "2026-01-03", "ok"),
    ("EXP MARCH 15, 2027", "2027-03-15", None, "ok"),
    ("MFD I2/2O25 EXP I2/2O27", "2027-12-31", "2025-12-01", "ok"),
    ("NET WT 500 G MRP Rs 95 BATCH 2301 EXP 08/2027 MFD 02/2026", "2027-08-31", "2026-02-01", "ok"),
    ("Best before: see bottom of pack", None, None, "not_found"),
]

if __name__ == "__main__":
    right = 0
    for text, exp, mfd, status in CASES:
        r = parse_label(text)
        good = (r["exp"], r["mfd"], r["status"]) == (exp, mfd, status)
        right += good
        print("PASS" if good else "FAIL", repr(text))
        if not good:
            print("   expected:", exp, mfd, status)
            print("   got     :", r["exp"], r["mfd"], r["status"], r["notes"])
    print(f"\n{right} / {len(CASES)} correct")
