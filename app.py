"""app.py - LabelLens backend (Flask). Run with:  python app.py   then open http://127.0.0.1:5000"""
import functools
import re
import secrets
from datetime import date, datetime
from urllib.parse import unquote

from flask import Flask, g, jsonify, request

import database as dbm
import ocr_engine
from expiry_parser import parse_label

app = Flask(__name__, static_folder="static", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # photos up to 8 MB
dbm.init_db()

CATS = ["Dairy", "Bakery", "Snacks", "Beverages", "Grocery", "Medicine", "Personal Care", "Other"]


# ---------- small helpers ----------
def db():
    if "db" not in g:
        g.db = dbm.connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def err(msg, code=400):
    return jsonify(error=msg), code


def login_required(f):
    @functools.wraps(f)
    def wrapper(*a, **k):
        tok = request.headers.get("Authorization", "").replace("Bearer ", "")
        user = db().execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?",
                            (tok,)).fetchone()
        if not user:
            return err("Please log in again.", 401)
        g.user = user
        return f(*a, **k)
    return wrapper


def role():
    r = request.headers.get("X-Role", "Owner")
    return r if r in ("Owner", "Manager", "Staff") else "Staff"


def log(msg):
    who = unquote(request.headers.get("X-Actor", "")) or "Owner (Owner)"
    db().execute("INSERT INTO log(user_id,m,by,at) VALUES(?,?,?,?)",
                 (g.user["id"], msg, who, datetime.now().strftime("%d %b %H:%M")))


def prod(r):
    d = dict(r)
    d["min"] = d.pop("minq")
    d.pop("user_id", None)
    return d


def get_product(pid):
    return db().execute("SELECT * FROM products WHERE id=? AND user_id=?", (pid, g.user["id"])).fetchone()


def check_product(d):
    """Validate product data from the browser. Returns (clean dict, error text)."""
    try:
        name = str(d.get("name", "")).strip()
        if not name:
            return None, "Product name is required."
        qty, minq = int(float(d.get("qty") or 0)), int(float(d.get("min") or 0))
        buy, sell = float(d.get("buy") or 0), float(d.get("sell") or 0)
        if min(qty, minq, buy, sell) < 0:
            return None, "Quantity and prices cannot be negative."
        exp = str(d.get("exp", ""))
        mfd = str(d.get("mfd", "") or "")
        date.fromisoformat(exp)
        if mfd:
            date.fromisoformat(mfd)
            if mfd > exp:
                return None, "Manufacture date cannot be after the expiry date."
    except (ValueError, TypeError):
        return None, "Please check the numbers and dates (expiry date is required)."
    cat = d.get("cat") if d.get("cat") in CATS else "Other"
    ph = re.sub(r"\D", "", str(d.get("ph", "")))
    return dict(name=name, cat=cat, bc=str(d.get("bc", "")).strip(), qty=qty, buy=buy, sell=sell, minq=minq,
                mfd=mfd, exp=exp, sup=str(d.get("sup", "")).strip(), ph=ph), None


def public_user(u):
    return {"name": u["name"], "shop": u["shop"], "phone": u["phone"], "email": u["email"]}


def new_session(uid):
    tok = secrets.token_hex(24)
    db().execute("INSERT INTO sessions(token,user_id) VALUES(?,?)", (tok, uid))
    db().commit()
    return tok


# ---------- pages ----------
@app.route("/")
def home():
    return app.send_static_file("index.html")


# ---------- account ----------
@app.post("/api/register")
def register():
    d = request.get_json(silent=True) or {}
    name, shop = str(d.get("name", "")).strip(), str(d.get("shop", "")).strip()
    phone, email = re.sub(r"\D", "", str(d.get("phone", ""))), str(d.get("email", "")).strip().lower()
    pw = str(d.get("password", ""))
    if not (name and shop and len(phone) == 10 and "@" in email and len(pw) >= 6):
        return err("Fill every field: 10-digit mobile, valid email, password of 6+ characters.")
    if db().execute("SELECT 1 FROM users WHERE phone=? OR email=?", (phone, email)).fetchone():
        return err("An account with this mobile or email already exists.", 409)
    cur = db().execute("INSERT INTO users(name,shop,phone,email,pw) VALUES(?,?,?,?,?)",
                       (name, shop, phone, email, dbm.pw_hash(pw)))
    db().commit()
    u = db().execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(token=new_session(u["id"]), user=public_user(u))


@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    ident = str(d.get("id", "")).strip().lower()
    u = db().execute("SELECT * FROM users WHERE email=? OR phone=?", (ident, ident)).fetchone()
    if not u or not dbm.pw_ok(str(d.get("password", "")), u["pw"]):
        return err("Wrong mobile/email or password.", 401)
    return jsonify(token=new_session(u["id"]), user=public_user(u))


@app.post("/api/logout")
@login_required
def logout():
    tok = request.headers.get("Authorization", "").replace("Bearer ", "")
    db().execute("DELETE FROM sessions WHERE token=?", (tok,))
    db().commit()
    return jsonify(ok=True)


# ---------- everything the screens need ----------
@app.get("/api/state")
@login_required
def state():
    uid = g.user["id"]
    q = lambda sql: [dict(r) for r in db().execute(sql, (uid,))]
    products = [prod(r) for r in db().execute("SELECT * FROM products WHERE user_id=? ORDER BY exp", (uid,))]
    return jsonify(
        user=public_user(g.user), products=products,
        staff=q("SELECT id,n,r FROM staff WHERE user_id=? ORDER BY id"),
        log=q("SELECT m,by,at FROM log WHERE user_id=? ORDER BY id DESC LIMIT 40"),
        sales=q("SELECT n,amt,cost,at FROM sales WHERE user_id=? ORDER BY id DESC LIMIT 2000"),
        reorders=q("SELECT id,product_id,n,qty,status,at FROM reorders WHERE user_id=? ORDER BY id DESC LIMIT 100"))


# ---------- products ----------
@app.post("/api/products")
@login_required
def add_product():
    d = request.get_json(silent=True) or {}
    p, e = check_product(d)
    if e:
        return err(e)
    same = db().execute("SELECT 1 FROM products WHERE user_id=? AND lower(name)=lower(?) AND exp=?",
                        (g.user["id"], p["name"], p["exp"])).fetchone()
    if same and not d.get("dup_ok"):
        return err("This product with the same expiry date already exists. Tick 'allow duplicate' to add it anyway.", 409)
    cur = db().execute("INSERT INTO products(user_id,name,cat,bc,qty,buy,sell,minq,mfd,exp,sup,ph) "
                       "VALUES(:u,:name,:cat,:bc,:qty,:buy,:sell,:minq,:mfd,:exp,:sup,:ph)", dict(p, u=g.user["id"]))
    log(f"Added product: {p['name']} (qty {p['qty']})")
    db().commit()
    return jsonify(id=cur.lastrowid)


@app.put("/api/products/<int:pid>")
@login_required
def edit_product(pid):
    if not get_product(pid):
        return err("Product not found.", 404)
    p, e = check_product(request.get_json(silent=True) or {})
    if e:
        return err(e)
    db().execute("UPDATE products SET name=:name,cat=:cat,bc=:bc,qty=:qty,buy=:buy,sell=:sell,minq=:minq,mfd=:mfd,"
                 "exp=:exp,sup=:sup,ph=:ph WHERE id=:id", dict(p, id=pid))
    log(f"Edited product: {p['name']}")
    db().commit()
    return jsonify(ok=True)


@app.delete("/api/products/<int:pid>")
@login_required
def delete_product(pid):
    p = get_product(pid)
    if not p:
        return err("Product not found.", 404)
    if role() == "Staff":
        return err("Staff members cannot delete products.", 403)
    db().execute("DELETE FROM products WHERE id=?", (pid,))
    log(f"Deleted product: {p['name']}")
    db().commit()
    return jsonify(ok=True)


@app.post("/api/products/<int:pid>/adjust")
@login_required
def adjust(pid):
    p = get_product(pid)
    if not p:
        return err("Product not found.", 404)
    delta = int((request.get_json(silent=True) or {}).get("delta", 0))
    new = max(0, p["qty"] + delta)
    db().execute("UPDATE products SET qty=? WHERE id=?", (new, pid))
    log(f"Stock of {p['name']}: {p['qty']} -> {new}")
    db().commit()
    return jsonify(qty=new)


@app.post("/api/products/<int:pid>/sell")
@login_required
def sell(pid):
    p = get_product(pid)
    if not p:
        return err("Product not found.", 404)
    if p["exp"] < date.today().isoformat():
        return err("This product has expired and cannot be sold.", 409)
    if p["qty"] < 1:
        return err("Out of stock.", 409)
    db().execute("UPDATE products SET qty=qty-1 WHERE id=?", (pid,))
    db().execute("INSERT INTO sales(user_id,n,amt,cost,at) VALUES(?,?,?,?,?)",
                 (g.user["id"], p["name"], p["sell"], p["buy"], date.today().isoformat()))
    log(f"Sold 1 x {p['name']}")
    db().commit()
    return jsonify(ok=True)


# ---------- staff + activity ----------
@app.post("/api/staff")
@login_required
def add_staff():
    if role() != "Owner":
        return err("Only the owner can manage staff.", 403)
    d = request.get_json(silent=True) or {}
    n = str(d.get("n", "")).strip()
    r = d.get("r") if d.get("r") in ("Manager", "Staff") else "Staff"
    if not n:
        return err("Enter the staff member's name.")
    db().execute("INSERT INTO staff(user_id,n,r) VALUES(?,?,?)", (g.user["id"], n, r))
    log(f"Added staff: {n} ({r})")
    db().commit()
    return jsonify(ok=True)


@app.delete("/api/staff/<int:sid>")
@login_required
def del_staff(sid):
    if role() != "Owner":
        return err("Only the owner can manage staff.", 403)
    db().execute("DELETE FROM staff WHERE id=? AND user_id=?", (sid, g.user["id"]))
    log("Removed a staff member")
    db().commit()
    return jsonify(ok=True)


@app.post("/api/log")
@login_required
def add_log():
    msg = str((request.get_json(silent=True) or {}).get("m", "")).strip()[:200]
    if msg:
        log(msg)
        db().commit()
    return jsonify(ok=True)


# ---------- reorders: requested -> ordered -> received ----------
@app.post("/api/reorder")
@login_required
def reorder():
    d = request.get_json(silent=True) or {}
    p = get_product(int(d.get("product_id", 0)))
    if not p:
        return err("Product not found.", 404)
    qty = max(1, int(d.get("qty") or max(p["minq"] * 2 - p["qty"], 1)))
    db().execute("INSERT INTO reorders(user_id,product_id,n,qty,status,at) VALUES(?,?,?,?,?,?)",
                 (g.user["id"], p["id"], p["name"], qty, "requested", date.today().isoformat()))
    log(f"Reorder requested: {qty} x {p['name']}")
    db().commit()
    return jsonify(ok=True)


@app.patch("/api/reorders/<int:rid>")
@login_required
def reorder_status(rid):
    r = db().execute("SELECT * FROM reorders WHERE id=? AND user_id=?", (rid, g.user["id"])).fetchone()
    status = (request.get_json(silent=True) or {}).get("status")
    nxt = {"requested": "ordered", "ordered": "received"}
    if not r or nxt.get(r["status"]) != status:
        return err("That status change is not allowed.", 409)
    db().execute("UPDATE reorders SET status=? WHERE id=?", (status, rid))
    if status == "received":
        db().execute("UPDATE products SET qty=qty+? WHERE id=? AND user_id=?", (r["qty"], r["product_id"], g.user["id"]))
    log(f"Reorder of {r['n']} marked {status}")
    db().commit()
    return jsonify(ok=True)


# ---------- label reading (the NLP + OCR part) ----------
@app.post("/api/parse-label")
@login_required
def api_parse():
    return jsonify(parse_label(str((request.get_json(silent=True) or {}).get("text", ""))))


@app.post("/api/ocr")
@login_required
def api_ocr():
    f = request.files.get("image")
    if not f:
        return err("No photo received.")
    try:
        text = ocr_engine.image_to_text(f.read())
    except ocr_engine.OCRUnavailable as e:
        return err(str(e), 501)
    except ValueError as e:
        return err(str(e))
    return jsonify(text=text, result=parse_label(text))


@app.post("/api/barcode")
@login_required
def api_barcode():
    f = request.files.get("image")
    if not f:
        return err("No photo received.")
    try:
        code = ocr_engine.read_barcode(f.read())
    except ocr_engine.OCRUnavailable as e:
        return err(str(e), 501)
    except ValueError as e:
        return err(str(e))
    if not code:
        return err("No barcode found in that photo. Get closer, keep it sharp and flat.", 404)
    return jsonify(code=code)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
