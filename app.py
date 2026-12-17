import hashlib, io, json, os, secrets, uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

st.set_page_config(page_title="LabelLens", page_icon="🏷️", layout="wide")
DB = Path(__file__).with_name("labellens_db.json")
ss = st.session_state

LANGS = {"en": "English", "kn": "ಕನ್ನಡ", "hi": "हिन्दी"}
KEYS = "dash add inv alerts disc low staff rep out total safe soon urg lowt exp".split()
TEXT = {
 "en": "Dashboard|Add Product|Inventory|Expiry Alerts|Smart Discount|Low Stock|Staff|Reports|Log out|Total Products|Safe Products|Expiring Soon|Urgent Products|Low Stock|Expired Products",
 "kn": "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್|ಉತ್ಪನ್ನ ಸೇರಿಸಿ|ದಾಸ್ತಾನು|ಮುಕ್ತಾಯ ಎಚ್ಚರಿಕೆ|ರಿಯಾಯಿತಿ|ಕಡಿಮೆ ಸ್ಟಾಕ್|ಸಿಬ್ಬಂದಿ|ವರದಿಗಳು|ಲಾಗ್ ಔಟ್|ಒಟ್ಟು ಉತ್ಪನ್ನಗಳು|ಸುರಕ್ಷಿತ ಉತ್ಪನ್ನಗಳು|ಶೀಘ್ರ ಮುಕ್ತಾಯ|ತುರ್ತು ಉತ್ಪನ್ನಗಳು|ಕಡಿಮೆ ಸ್ಟಾಕ್|ಅವಧಿ ಮುಗಿದಿದೆ",
 "hi": "डैशबोर्ड|उत्पाद जोड़ें|इन्वेंटरी|एक्सपायरी अलर्ट|स्मार्ट छूट|कम स्टॉक|स्टाफ|रिपोर्ट|लॉग आउट|कुल उत्पाद|सुरक्षित उत्पाद|जल्द समाप्त|जरूरी उत्पाद|कम स्टॉक|समाप्त उत्पाद"}
CATS = ["Dairy", "Bakery", "Snacks", "Beverages", "Grocery", "Medicine", "Personal Care", "Other"]
LB = {"green": "Safe", "yellow": "Expiring soon", "red": "Urgent", "expired": "Expired"}
COL = {"green": "green", "yellow": "orange", "red": "red", "expired": "gray"}

def t(k): return dict(zip(KEYS, TEXT[ss.get("lang", "en")].split("|")))[k]
def days(p): return (date.fromisoformat(p["exp"]) - date.today()).days
def status(p):
    d = days(p)
    return "expired" if d < 0 else "red" if d < 7 else "yellow" if d <= 30 else "green"
def badge(p):
    d, s = days(p), status(p)
    return f":{COL[s]}[**{LB[s]} · {f'{-d}d ago' if d < 0 else f'{d}d left'}**]"
def inr(n): return f"₹{n:,.0f}"
def wa(text, phone=""): return f"https://wa.me/{phone}?text={quote(text)}"

# ---------- storage ----------
def pw_hash(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
def pw_ok(pw, stored): return secrets.compare_digest(pw_hash(pw, stored.split(":")[0]), stored)

def seed():
    rows = [("Milk 1L","Dairy","8901262010019",24,28,3,10,3,"Nandini Dairy","9845012345"),
     ("Bread Loaf","Bakery","8901063010011",30,40,8,6,2,"Modern Bakery","9845022222"),
     ("Biscuits","Snacks","8901725010312",40,50,25,10,23,"Britannia Agency","9845033333"),
     ("Orange Juice","Beverages","8901491101011",55,70,15,8,18,"Real Distributors","9845044444"),
     ("Rice 5kg","Grocery","8906001230015",280,330,5,15,240,"Sri Traders","9845055555"),
     ("Sugar 1kg","Grocery","8906001230022",38,45,2,10,300,"Sri Traders","9845055555"),
     ("Paracetamol 500mg","Medicine","8904001230011",18,25,40,15,60,"MedPlus Wholesale","9845066666"),
     ("Cough Syrup","Medicine","8904001230028",70,95,12,5,9,"MedPlus Wholesale","9845066666")]
    iso = lambda n: (date.today() + timedelta(n)).isoformat()
    ps = [dict(id=uuid.uuid4().hex, name=n, cat=c, bc=b, buy=by, sell=s, qty=q, min=m,
               mfd=iso(e-180), exp=iso(e), sup=su, ph=ph) for n,c,b,by,s,q,m,e,su,ph in rows]
    return {"products": ps, "staff": [{"n":"Ravi","r":"Manager"},{"n":"Anita","r":"Staff"}], "log": [], "sales": []}

def save():
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, DB)

if DB.exists():
    db = json.loads(DB.read_text(encoding="utf-8"))
else:
    demo = "demo@labellens.in"
    db = {"users": [{"name":"Demo Owner","shop":"Sri Lakshmi Stores","phone":"9845000000","email":demo,"pass":pw_hash("demo123")}],
          "data": {demo: seed()}}
    save()

def log(m):
    D["log"].insert(0, {"m": m, "by": f"{who} ({role})", "at": datetime.now().strftime("%d/%m/%Y %H:%M")})
    del D["log"][40:]
    save()
def done(msg, view=None):
    ss.msg = msg
    if view: ss.next_view = view
    st.rerun()
def go(v):
    ss.view = v
    ss.edit = None

if "msg" in ss: st.toast(ss.pop("msg"))

# ---------- auth ----------
if "user" not in ss:
    st.title("LabelLens")
    st.subheader("Know what expires before your customers do.")
    st.selectbox("Language", LANGS, format_func=LANGS.get, key="lang")
    a, b = st.tabs(["Log in", "Create account"])
    with a, st.form("login"):
        i = st.text_input("Mobile number or email", "demo@labellens.in").strip().lower()
        pw = st.text_input("Password", "demo123", type="password")
        if st.form_submit_button("Log in"):
            u = next((u for u in db["users"] if i in (u["email"], u["phone"]) and pw_ok(pw, u["pass"])), None)
            if u:
                ss.user = u["email"]
                st.rerun()
            st.error("Wrong mobile/email or password")
        st.caption("Demo account is pre-filled with sample products. Forgot your password? Contact the app administrator.")
    with b, st.form("register"):
        name, shop = st.text_input("Your name"), st.text_input("Shop name")
        phone, email = st.text_input("Mobile number", max_chars=10), st.text_input("Email").strip().lower()
        pw = st.text_input("New password (min 6 characters)", type="password")
        if st.form_submit_button("Create account"):
            if not (name and shop and len(phone) == 10 and phone.isdigit() and "@" in email and len(pw) >= 6):
                st.error("Fill all fields: 10-digit mobile, valid email, 6+ character password.")
            elif any(u["email"] == email or u["phone"] == phone for u in db["users"]):
                st.error("Account already exists. Please log in.")
            else:
                db["users"].append({"name": name, "shop": shop, "phone": phone, "email": email, "pass": pw_hash(pw)})
                db["data"][email] = {"products": [], "staff": [], "log": [], "sales": []}
                save()
                ss.user, ss.next_view = email, "add"
                done("Account created. Add your first product.")
    st.stop()

U = next(u for u in db["users"] if u["email"] == ss.user)
D = db["data"][ss.user]
P = D["products"]

# ---------- sidebar ----------
with st.sidebar:
    st.header("🏷️ LabelLens")
    st.selectbox("Language", LANGS, format_func=LANGS.get, key="lang2",
                 index=list(LANGS).index(ss.get("lang", "en")),
                 on_change=lambda: ss.update(lang=ss.lang2))
    ss.lang = ss.get("lang", "en")
    people = [None] + list(range(len(D["staff"])))
    w = st.selectbox("Working as", people,
                     format_func=lambda i: "Owner" if i is None else f"{D['staff'][i]['n']} ({D['staff'][i]['r']})")
    who, role = ("Owner", "Owner") if w is None else (D["staff"][w]["n"], D["staff"][w]["r"])
    allowed = {"Owner": KEYS[:8], "Manager": ["dash","add","inv","alerts","disc","low","rep"],
               "Staff": ["dash","add","inv","alerts","low"]}[role]
    if "next_view" in ss: ss.view = ss.pop("next_view")
    if ss.get("view") not in allowed: ss.view = "dash"
    view = st.radio("Menu", allowed, format_func=t, key="view", on_change=lambda: ss.update(edit=None))
    if st.button(t("out")):
        ss.clear()
        st.rerun()

st.title(t(view))
counts = {s: sum(status(p) == s for p in P) for s in LB}
low = [p for p in P if p["qty"] < p["min"]]
by_days = sorted(P, key=days)

def show(items):
    for p in items:
        with st.container(border=True):
            st.markdown(f"**{p['name']}** · {badge(p)}")
            st.caption(f"{p['qty']} in stock · expires {p['exp']}")

if view == "dash":
    st.subheader(f"Welcome back, {U['name'].split()[0]}")
    st.caption(f"{U['shop']} · {date.today():%a %d %b %Y}")
    if counts["expired"]:
        st.error(f"{counts['expired']} expired product(s) must be removed from sale.")
    tiles = [("total",len(P),"inv"),("safe",counts["green"],"alerts"),("soon",counts["yellow"],"alerts"),
             ("urg",counts["red"],"alerts"),("lowt",len(low),"low"),("exp",counts["expired"],"alerts")]
    cols = st.columns(3)
    for n, (k, v, to) in enumerate(tiles):
        cols[n % 3].button(f"**{v}** · {t(k)}", key=k, on_click=go, args=(to if to in allowed else "dash",), use_container_width=True)
    st.subheader("Needs attention")
    near = [p for p in by_days if status(p) != "green"][:6]
    show(near) if near else st.success("All products are safe.")

elif view == "add":
    cur = next((p for p in P if p["id"] == ss.get("edit")), None)
    scanned = ""
    if st.toggle("📷 Scan barcode"):
        shot = st.camera_input("Take a clear photo of the barcode")
        if shot:
            scanned = cv2.barcode.BarcodeDetector().detectAndDecode(np.array(Image.open(shot).convert("RGB")))[0]
            if not scanned: st.warning("No barcode detected. Retake the photo or type it below.")
    bc = st.text_input("Barcode", scanned or (cur or {}).get("bc", ""), key=f"bc{ss.get('edit')}{scanned}")
    match = next((p for p in P if bc and p["bc"] == bc), None)
    base = cur or ({k: match[k] for k in ("name","cat","buy","sell","sup","ph","min")} if match else {"min": 10})
    if match and not cur: st.info("Product found – details filled in.")
    with st.form(f"product{ss.get('edit')}{bc}{ss.get('n', 0)}"):
        a, b = st.columns(2)
        name = a.text_input("Product name", base.get("name", ""))
        cat = b.selectbox("Category", CATS, CATS.index(base.get("cat", "Grocery")))
        qty = a.number_input("Quantity", 0, value=base.get("qty"), step=1)
        buy = b.number_input("Purchase price (₹)", 0.0, value=float(base["buy"]) if "buy" in base else None)
        sell = a.number_input("Selling price (₹)", 0.0, value=float(base["sell"]) if "sell" in base else None)
        d = lambda k: date.fromisoformat(base[k]) if base.get(k) else None
        lim = dict(min_value=date(2000,1,1), max_value=date(2100,1,1))
        mfd = b.date_input("Manufacturing date", d("mfd"), **lim)
        exp = a.date_input("Expiry date", d("exp"), **lim)
        mn = b.number_input("Minimum stock level", 0, value=base.get("min"), step=1)
        sup = a.text_input("Supplier name", base.get("sup", ""))
        ph = b.text_input("Supplier phone", base.get("ph", ""))
        dup_ok = st.checkbox("Add as a separate entry if same name and expiry exist") if not cur else True
        if st.form_submit_button("Save changes" if cur else "Add product"):
            if not name or exp is None or None in (qty, buy, sell, mn):
                st.error("Name, quantity, prices, expiry date and minimum stock are required.")
            elif mfd and mfd > exp:
                st.error("Expiry date must be after manufacturing date")
            elif not dup_ok and any(p["name"].lower() == name.lower() and p["exp"] == exp.isoformat() for p in P):
                st.warning("Same product and expiry already exists. Tick the box to add it anyway.")
            else:
                o = dict(bc=bc, name=name, cat=cat, qty=int(qty), buy=buy, sell=sell, min=int(mn), sup=sup, ph=ph,
                         mfd=mfd.isoformat() if mfd else "", exp=exp.isoformat())
                if cur: cur.update(o)
                else: P.append(dict(id=uuid.uuid4().hex, **o))
                log(("Edited " if cur else "Added ") + name)
                ss.edit, ss.n = None, ss.get("n", 0) + 1
                done("Saved", "inv")
    if cur: st.button("Cancel", on_click=go, args=("inv",))

elif view == "inv":
    a, b, c = st.columns(3)
    q = a.text_input("Search by name or barcode").lower()
    cf = b.selectbox("Category", ["All categories"] + CATS)
    sf = c.selectbox("Sort", ["Expiry date", "Name", "Quantity"])
    rows = [p for p in P if cf in ("All categories", p["cat"]) and q in (p["name"] + p["bc"]).lower()]
    rows.sort(key=lambda p: p[{"Expiry date":"exp","Name":"name","Quantity":"qty"}[sf]])
    if not rows: st.info("No products found. Use Add Product to create one.")
    for p in rows:
        i = p["id"]
        with st.container(border=True):
            st.markdown(f"**{p['name']}** · {p['cat']} · {inr(p['sell'])} · Qty **{p['qty']}**  \n{p['exp']} · {badge(p)}  \n{p['bc']}")
            k = st.columns(5)
            if k[0].button("−", key="m"+i) and p["qty"] > 0:
                p["qty"] -= 1; log("Removed 1 from " + p["name"]); st.rerun()
            if k[1].button("+", key="p"+i):
                p["qty"] += 1; log("Added 1 to " + p["name"]); st.rerun()
            if k[2].button("Sell 1", key="s"+i):
                if status(p) == "expired": st.error("Expired product – cannot be sold")
                elif p["qty"] < 1: st.error("Out of stock")
                else:
                    p["qty"] -= 1
                    D["sales"].append(dict(n=p["name"], amt=p["sell"], cost=p["buy"], at=date.today().isoformat()))
                    log("Sold 1 " + p["name"]); done("Sold 1 " + p["name"])
            k[3].button("Edit", key="e"+i, on_click=lambda i=i: ss.update(edit=i, view="add"))
            if role != "Staff":
                with k[4].popover("Delete"):
                    if st.button("Confirm delete", key="d"+i):
                        P.remove(p); log("Deleted " + p["name"]); st.rerun()

elif view == "alerts":
    st.caption("Categories update automatically every day from today's date.")
    for s, h in [("expired","Expired · Remove from sale"),("red","Urgent · Less than 7 days"),
                 ("yellow","Expiring soon · 7–30 days"),("green","Safe · More than 30 days")]:
        items = [p for p in by_days if status(p) == s]
        if items:
            st.subheader(f":{COL[s]}[{h}]")
            show(items)

def poster(p, pc):
    img = Image.new("RGB", (600, 600), "#fde047")
    g = ImageDraw.Draw(img)
    g.rectangle((12, 12, 588, 588), fill="#12263A")
    def line(text, y, size, color="white"):
        f = ImageFont.load_default(size=size)
        while g.textlength(text, font=f) > 540 and size > 16:
            size -= 4; f = ImageFont.load_default(size=size)
        g.text((300, y), text, font=f, fill=color, anchor="mm")
    line("SPECIAL OFFER", 100, 36, "#fde047")
    line(p["name"], 200, 58)
    line(f"{pc}% OFF", 320, 130, "#fde047")
    line(f"Now Rs. {p['sell']*(1-pc/100):,.0f}", 430, 44)
    line(f"Was Rs. {p['sell']:,.0f} · Best before {p['exp']}", 480, 24, "#9fb6c3")
    line(U["shop"], 540, 28)
    out = io.BytesIO(); img.save(out, "PNG")
    return out.getvalue()

if view == "disc":
    st.caption("Only products still within date are listed. Expired products can never be promoted.")
    items = [p for p in by_days if status(p) in ("red", "yellow")]
    if not items: st.info("No products need a discount right now.")
    for p in items:
        with st.container(border=True):
            st.markdown(f"**{p['name']}** · {badge(p)}")
            pc = st.number_input("Discount %", 5, 70, 30 if days(p) < 7 else 20 if days(p) < 15 else 15, key="pc"+p["id"])
            new = inr(p["sell"] * (1 - pc / 100))
            st.write(f"Price {inr(p['sell'])} → **{new}**")
            msg = f"🏷️ {pc}% OFF at {U['shop']}!\n{p['name']}: now {new} (was {inr(p['sell'])}).\nBest before {p['exp']}. Limited stock!"
            st.link_button("Share on WhatsApp", wa(msg))
            with st.expander("Promotional poster"):
                png = poster(p, pc)
                st.image(png, width=360)
                st.download_button("Download image", png, "offer.png", "image/png", key="dl"+p["id"])

elif view == "low":
    if not low: st.success("Every product is above its minimum level.")
    for p in low:
        with st.container(border=True):
            st.markdown(f"**{p['name']}** · :red[{p['qty']} left] (min {p['min']})  \n{p['sup'] or '—'} {p['ph']}")
            phone = "".join(filter(str.isdigit, p["ph"]))[-10:]
            st.link_button("Reorder on WhatsApp", wa(
                f"Hello {p['sup']}, please send {max(p['min']*2-p['qty'], 1)} units of {p['name']}. – {U['shop']}",
                "91" + phone if phone else ""))
    if low:
        summary = f"Low stock summary – {U['shop']}\n" + "\n".join(f"{p['name']}: {p['qty']} left (min {p['min']})" for p in low)
        st.subheader("Daily stock summary")
        st.code(summary, language=None)
        st.link_button("Send summary on WhatsApp", wa(summary))

elif view == "staff":
    with st.form("staff", clear_on_submit=True):
        n = st.text_input("Name")
        r = st.selectbox("Role", ["Manager", "Staff"], 1)
        if st.form_submit_button("Add staff") and n:
            D["staff"].append({"n": n, "r": r}); log("Added staff " + n); st.rerun()
    st.caption("Owner: full access · Manager: inventory and reports · Staff: add products and update quantities.")
    for i, s in enumerate(D["staff"]):
        a, b = st.columns([4, 1])
        a.write(f"**{s['n']}** · {s['r']}")
        if b.button("Remove", key=f"rm{i}"):
            D["staff"].pop(i); save(); st.rerun()
    st.subheader("Activity log")
    if D["log"]: st.dataframe(pd.DataFrame(D["log"]).rename(columns={"m":"Action","by":"By","at":"When"}), hide_index=True)
    else: st.caption("No activity yet.")

elif view == "rep":
    near = [p for p in P if status(p) in ("red", "yellow")]
    month = [s for s in D["sales"] if s["at"][:7] == date.today().isoformat()[:7]]
    stats = [("Total products", len(P)), ("Units in stock", sum(p["qty"] for p in P)),
             ("Stock value at cost", inr(sum(p["qty"]*p["buy"] for p in P))), ("Products sold", len(D["sales"])),
             ("Expired units", sum(p["qty"] for p in P if status(p) == "expired")),
             ("Units near expiry", sum(p["qty"] for p in near)),
             ("Near-expiry value", inr(sum(p["qty"]*p["buy"] for p in near))), ("Low-stock products", len(low))]
    cols = st.columns(4)
    for i, (l, v) in enumerate(stats): cols[i % 4].metric(l, v)
    st.subheader("Units by expiry status")
    st.bar_chart(pd.Series({LB[s]: sum(p["qty"] for p in P if status(p) == s) for s in LB}), horizontal=True)
    st.subheader("Monthly inventory summary")
    rev = sum(s["amt"] for s in month)
    st.write(f"{date.today():%B %Y}: {len(month)} units sold, revenue {inr(rev)}, estimated profit {inr(rev - sum(s['cost'] for s in month))}.")
    df = pd.DataFrame([{"Name":p["name"],"Category":p["cat"],"Barcode":p["bc"],"Qty":p["qty"],"Min":p["min"],"Buy":p["buy"],
                        "Sell":p["sell"],"Expiry":p["exp"],"Status":LB[status(p)],"Supplier":p["sup"]} for p in P])
    st.download_button("Download inventory (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "inventory.csv", "text/csv")
