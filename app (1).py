import hashlib, html, io, json, os, secrets, uuid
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

st.markdown("""<style>
[data-testid="stSidebar"]{background:#17264a}
[data-testid="stSidebar"] :is(h2,p,label p){color:#dbe4f3}
[data-testid="stSidebar"] [role=radiogroup] label{width:100%;padding:8px 12px;border-radius:8px;margin:0}
[data-testid="stSidebar"] [role=radiogroup] label>div:first-child{display:none}
[data-testid="stSidebar"] [role=radiogroup] label:has(input:checked){background:#0f7c7b}
[data-testid="stSidebar"] .stButton p{color:#17264a}
[class*="st-key-card"],[data-testid="stForm"]{background:#fff;border:1px solid #dbe3ee;border-radius:14px;padding:18px}
.stButton button,.stFormSubmitButton button{background:#17264a;border:0;border-radius:8px}
.stButton button p,.stFormSubmitButton button p{color:#fff;font-weight:700}
[data-testid="stSidebar"] .stButton button{background:#dbe4f3}
[data-testid="stSidebar"] .stButton button p{color:#17264a}
.stLinkButton a{background:#16a34a;border:0;border-radius:8px}.stLinkButton a p{color:#fff;font-weight:700}
.tile{background:#fff;border:2px solid;border-radius:12px;text-align:center;padding:12px;margin-bottom:12px}
.tile b{font-size:32px;display:block}.tile span,.sub{color:#64748b;font-size:13px}
.item{background:#fff;border:1px solid #dbe3ee;border-left:6px solid;border-radius:10px;padding:10px 14px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.pill{border-radius:99px;padding:3px 14px;font-size:12px;font-weight:700;white-space:nowrap}
.green{background:#dcfce7;color:#15803d}.yellow{background:#fef08a;color:#92600a}.red{background:#fee2e2;color:#c81e1e}.expired{background:#e2e8f0;color:#334155}
.track{background:#e8edf4;border-radius:9px;height:9px;margin:4px 0 14px}.track i{display:block;height:9px;border-radius:9px}
</style>""", unsafe_allow_html=True)

HEX = {"green": "#22c55e", "yellow": "#eab308", "red": "#dc2626", "expired": "#475569"}
e = lambda x: html.escape(str(x))
def md(x): st.markdown(x, unsafe_allow_html=True)
def card(k): return st.container(key="card_" + k)
def pill(cls, text): return f'<span class="pill {cls}">{e(text)}</span>'
def left(p): d = days(p); return f"{-d} days ago" if d < 0 else f"{d} days"
def item(title, sub, cls, right):
    md(f'<div class="item" style="border-left-color:{HEX[cls]}"><div><b>{e(title)}</b><div class="sub">{e(sub)}</div></div>{pill(cls, right)}</div>')
def tiles(data):
    for c, (v, label, color) in zip(st.columns(len(data)), data):
        c.markdown(f'<div class="tile" style="border-color:{color}"><b>{e(v)}</b><span>{e(label)}</span></div>', unsafe_allow_html=True)

# ---------- auth ----------
if "user" not in ss:
    h, l = st.columns([4, 1])
    h.title("Welcome to LabelLens")
    h.caption("Secure shopkeeper accounts")
    l.selectbox("Language", LANGS, format_func=LANGS.get, key="lang")
    a, b = st.columns(2)
    with a, st.form("login"):
        md("**LOGIN**")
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
        md("**NEW SHOP REGISTRATION**")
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
head, top = st.columns([3, 1])
people = [None] + list(range(len(D["staff"])))
w = top.selectbox("Working as", people, format_func=lambda i: "Shopkeeper (Owner)" if i is None else f"{D['staff'][i]['n']} ({D['staff'][i]['r']})")
who, role = ("Owner", "Owner") if w is None else (D["staff"][w]["n"], D["staff"][w]["r"])

with st.sidebar:
    st.header("LABELLENS")
    st.caption("SMART STOCK ASSISTANT")
    st.selectbox("Language", LANGS, format_func=LANGS.get, key="lang2",
                 index=list(LANGS).index(ss.get("lang", "en")),
                 on_change=lambda: ss.update(lang=ss.lang2))
    ss.lang = ss.get("lang", "en")
    allowed = {"Owner": KEYS[:8], "Manager": ["dash","add","inv","alerts","disc","low","rep"],
               "Staff": ["dash","add","inv","alerts","low"]}[role]
    if "next_view" in ss: ss.view = ss.pop("next_view")
    if ss.get("view") not in allowed: ss.view = "dash"
    view = st.radio("Menu", allowed, format_func=t, key="view", on_change=lambda: ss.update(edit=None))
    if st.button(t("out")):
        ss.clear()
        st.rerun()

TITLES = {"dash": ("Shop Dashboard", "Expiry status, low stock and alerts at a glance"),
    "add": ("Add Product", "Scan a barcode or enter product details"),
    "inv": ("Product Inventory", "Manage products, quantities and expiry dates"),
    "alerts": ("Expiry Alert Dashboard", "Products grouped by remaining shelf life"),
    "disc": ("Smart Discount", "Sell near-expiry stock before it expires"),
    "low": ("Low-Stock Alerts", "Products that need restocking"),
    "staff": ("Staff Management", "Roles, permissions and activity records"),
    "rep": ("Reports and Analytics", "Inventory performance and stock value")}
head.header(TITLES[view][0] if ss.get("lang", "en") == "en" else t(view))
head.caption(TITLES[view][1])
counts = {s: sum(status(p) == s for p in P) for s in LB}
low = [p for p in P if p["qty"] < p["min"]]
by_days = sorted(P, key=days)

if view == "dash":
    tiles([(len(P), t("total"), "#0f7c7b"), (counts["red"], t("urg"), "#dc2626"),
           (counts["yellow"], t("soon"), "#d97706"), (len(low), t("lowt"), "#2563eb")])
    if counts["expired"]:
        st.error(f"{counts['expired']} expired product(s) must be removed from sale.")
    a, b = st.columns([3, 2])
    with a, card("status"):
        md("**EXPIRY STATUS BY PRODUCT**")
        for p in by_days[:6]:
            width = max(8, min(100, days(p) / 2.4))
            md(f'<b>{e(p["name"])}</b><span class="sub" style="float:right">{left(p)}</span><div class="track"><i style="width:{width}%;background:{HEX[status(p)]}"></i></div>')
    with b, card("recent"):
        md("**RECENT ALERTS**")
        for p in [p for p in by_days if status(p) in ("expired", "red")][:3]:
            md(f":red[◆] {p['name']} " + ("has expired" if days(p) < 0 else f"expires in {days(p)} days"))
        for p in low[:3]:
            md(f":blue[◆] {p['name']} is below minimum stock")
        for x in [x for x in D["log"] if x["m"].startswith("Offer")][:2]:
            md(f":green[◆] {e(x['m'])}")

elif view == "add":
    cur = next((p for p in P if p["id"] == ss.get("edit")), None)
    main, side = st.columns([2, 1])
    main.markdown("**SCAN OR ENTER PRODUCT**")
    scanned = ""
    with main:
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
    info = match or cur
    with side, card("found"):
        md("**PRODUCT DETAILS FOUND**")
        if info:
            for k, v in [("Barcode", info["bc"]), ("Product", info["name"]), ("Category", info["cat"]), ("Supplier", info["sup"]),
                         ("Expiry", info["exp"]), ("Status", "Remove from sale" if days(info) < 0 else "Safe for sale")]:
                md(f'<span class="sub">{k}</span><br><b>{e(v or "—")}</b>')
        else:
            st.caption("Scan or type a known barcode to see its details.")

elif view == "inv":
    a, b, c = st.columns(3)
    q = a.text_input("Search by name or barcode").lower()
    cf = b.selectbox("Category", ["All categories"] + CATS)
    sf = c.selectbox("Sort", ["Expiry date", "Name", "Quantity"])
    rows = [p for p in P if cf in ("All categories", p["cat"]) and q in (p["name"] + p["bc"]).lower()]
    rows.sort(key=lambda p: p[{"Expiry date":"exp","Name":"name","Quantity":"qty"}[sf]])
    if not rows: st.info("No products found. Use Add Product to create one.")
    W = [3, 1.2, 1.8, 2, 1, 1]
    with card("table"):
        for c, h in zip(st.columns(W), ["Product", "Quantity", "Expiry date", "Status", "", ""]): c.caption(h)
        for p in rows:
            i, k = p["id"], st.columns(W, vertical_alignment="center")
            k[0].markdown(f"**{p['name']}**")
            k[1].write(str(p["qty"]))
            k[2].write(p["exp"])
            k[3].markdown(pill(status(p), LB[status(p)]), unsafe_allow_html=True)
            k[4].button("Edit", key="e"+i, on_click=lambda i=i: ss.update(edit=i, view="add"))
            with k[5].popover("⋯"):
                if st.button("Sell 1", key="s"+i):
                    if status(p) == "expired": st.error("Expired product – cannot be sold")
                    elif p["qty"] < 1: st.error("Out of stock")
                    else:
                        p["qty"] -= 1
                        D["sales"].append(dict(n=p["name"], amt=p["sell"], cost=p["buy"], at=date.today().isoformat()))
                        log("Sold 1 " + p["name"]); done("Sold 1 " + p["name"])
                if st.button("Add 1", key="p"+i):
                    p["qty"] += 1; log("Added 1 to " + p["name"]); st.rerun()
                if st.button("Remove 1", key="m"+i) and p["qty"] > 0:
                    p["qty"] -= 1; log("Removed 1 from " + p["name"]); st.rerun()
                if role != "Staff" and st.button("Delete", key="d"+i):
                    P.remove(p); log("Deleted " + p["name"]); st.rerun()

elif view == "alerts":
    for c, (cls, text) in zip(st.columns(3), [("green", "GREEN >30 days"), ("yellow", "YELLOW 7–30 days"), ("red", "RED <7 days")]):
        c.markdown(f'<div class="pill {cls}" style="text-align:center">{e(text)}</div>', unsafe_allow_html=True)
    a, b = st.columns([2, 1])
    with a, card("colour"):
        md("**ALERTS BY COLOUR**")
        for p in by_days:
            if status(p) != "expired": item(p["name"], f"{p['qty']} in stock", status(p), left(p))
    with b:
        with card("old"):
            md("**EXPIRED**")
            for p in by_days:
                if status(p) == "expired": item(p["name"], "Remove from sale", "expired", "Expired")
            st.caption("Expired items are never promoted for sale.")
        with card("auto"):
            md("**AUTOMATIC UPDATE**")
            st.caption("Colours refresh every day from the expiry date, so no manual checking is needed.")

def poster(p, pc):
    img = Image.new("RGB", (600, 600), "#17264a")
    g = ImageDraw.Draw(img)
    g.rounded_rectangle((24, 24, 576, 576), 18, outline="#facc15", width=4)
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
    items = [p for p in by_days if status(p) in ("red", "yellow")]
    if not items: st.info("No products need a discount right now.")
    else:
        a, b = st.columns([3, 2])
        chosen = next((p for p in items if p["id"] == ss.get("poster")), items[0])
        with a, card("near"):
            md("**NEAR-EXPIRY PRODUCTS**")
            for p in items:
                item(p["name"], "Suggested by days left to expiry", status(p), left(p))
                x, y = st.columns(2)
                pc = x.number_input("Discount %", 5, 70, 30 if days(p) < 7 else 20 if days(p) < 15 else 15, key="pc"+p["id"])
                y.markdown(f"{inr(p['sell'])} → **{inr(p['sell']*(1-pc/100))}**")
                if y.button("Create poster", key="cp"+p["id"]):
                    ss.poster = p["id"]; log(f"Offer poster created: {p['name']} {pc}%"); st.rerun()
        with b, card("preview"):
            md("**POSTER PREVIEW**")
            pc = ss["pc"+chosen["id"]]
            png = poster(chosen, pc)
            st.image(png, use_container_width=True)
            msg = f"🏷️ {pc}% OFF at {U['shop']}!\n{chosen['name']}: now {inr(chosen['sell']*(1-pc/100))} (was {inr(chosen['sell'])}).\nBest before {chosen['exp']}. Limited stock!"
            st.link_button("Share on WhatsApp", wa(msg), use_container_width=True)
            st.download_button("Download image", png, "offer.png", "image/png")
            st.caption("Expired products can never be promoted.")

elif view == "low":
    a, b = st.columns([2, 1])
    with a, card("low"):
        md("**PRODUCTS BELOW MINIMUM STOCK**")
        W = [3, 1.2, 1.2, 2]
        for c, h in zip(st.columns(W), ["Product", "Available", "Minimum", "Action"]): c.caption(h)
        for p in low:
            k = st.columns(W, vertical_alignment="center")
            k[0].markdown(f"**{p['name']}**"); k[0].caption(p["sup"] or "No supplier saved")
            k[1].markdown(f":red[**{p['qty']}**]"); k[2].write(str(p["min"]))
            phone = "".join(filter(str.isdigit, p["ph"]))[-10:]
            k[3].link_button("Reorder", wa(f"Hello {p['sup']}, please send {max(p['min']*2-p['qty'], 1)} units of {p['name']}. – {U['shop']}", "91"+phone if phone else ""))
        if not low: st.success("Every product is above its minimum level.")
    with b, card("summary"):
        md("**DAILY STOCK SUMMARY**")
        if low:
            lines = "\n".join(f"- {p['name']} – {p['qty']} left" for p in low)
            md(f"**{len(low)} products need restocking today.**")
            st.markdown(lines)
            st.link_button("Send on WhatsApp", wa(f"Low stock summary – {U['shop']}\n{lines}"), use_container_width=True)
        st.caption("Shows products below the minimum level.")

elif view == "staff":
    a, b = st.columns([3, 2])
    with a, card("roles"):
        md("**STAFF AND ROLES**")
        item("Owner", "Full application access", "green", "Full")
        item("Manager", "Manage inventory and reports", "yellow", "Manage")
        item("Staff", "Add products, update quantities", "expired", "Limited")
        for i, m in enumerate(D["staff"]):
            x, y = st.columns([4, 1], vertical_alignment="center")
            x.markdown(f"**{m['n']}** · {m['r']}")
            if y.button("Remove", key=f"rm{i}"):
                D["staff"].pop(i); save(); st.rerun()
        with st.form("staff", clear_on_submit=True):
            n = st.text_input("Name")
            r = st.selectbox("Role", ["Manager", "Staff"], 1)
            if st.form_submit_button("Add staff member") and n:
                D["staff"].append({"n": n, "r": r}); log("Added staff " + n); st.rerun()
    with b, card("log"):
        md("**ACTIVITY LOG**")
        for x in D["log"][:10]:
            st.markdown(f"**{x['m']}**")
            st.caption(f"{x['by']} · {x['at']}")
        if not D["log"]: st.caption("No activity yet.")

elif view == "rep":
    near = [p for p in P if status(p) in ("red", "yellow")]
    month = [s for s in D["sales"] if s["at"][:7] == date.today().isoformat()[:7]]
    units = {k: sum(p["qty"] for p in P if status(p) == k) for k in LB}
    value = sum(p["qty"]*p["buy"] for p in near)
    tiles([(len(D["sales"]), "Products sold", "#0f7c7b"), (units["expired"], "Expired quantity", "#dc2626"),
           (sum(p["qty"] for p in near), "Near expiry", "#d97706"), (inr(value), "Near-expiry value", "#2563eb")])
    with card("chart"):
        md("**UNITS BY EXPIRY STATUS**")
        for k, n in units.items():
            md(f'{LB[k]} · <b>{n}</b><div class="track"><i style="width:{n / max(1, *units.values()) * 100}%;background:{HEX[k]}"></i></div>')
    md("**MONTHLY INVENTORY SUMMARY**")
    st.write(f"Total products: {len(P)} · Low-stock products: {len(low)} · Stock value at cost: {inr(sum(p['qty']*p['buy'] for p in P))}")
    rev = sum(s["amt"] for s in month)
    st.write(f"{date.today():%B %Y}: {len(month)} units sold, revenue {inr(rev)}, estimated profit {inr(rev - sum(s['cost'] for s in month))}.")
    df = pd.DataFrame([{"Name":p["name"],"Category":p["cat"],"Barcode":p["bc"],"Qty":p["qty"],"Min":p["min"],"Buy":p["buy"],
                        "Sell":p["sell"],"Expiry":p["exp"],"Status":LB[status(p)],"Supplier":p["sup"]} for p in P])
    st.download_button("Download inventory (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "inventory.csv", "text/csv")
