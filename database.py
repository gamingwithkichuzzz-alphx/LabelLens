"""database.py - creates labellens.db (SQLite) and fills it with demo data the first time."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import date, timedelta

DB_PATH = os.environ.get("LABELLENS_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "labellens.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT, shop TEXT, phone TEXT UNIQUE, email TEXT UNIQUE, pw TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY, user_id INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT, cat TEXT, bc TEXT, qty INTEGER, buy REAL, sell REAL,
  minq INTEGER, mfd TEXT, exp TEXT, sup TEXT, ph TEXT);
CREATE TABLE IF NOT EXISTS staff(
  id INTEGER PRIMARY KEY, user_id INTEGER, n TEXT, r TEXT);
CREATE TABLE IF NOT EXISTS log(
  id INTEGER PRIMARY KEY, user_id INTEGER, m TEXT, by TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS sales(
  id INTEGER PRIMARY KEY, user_id INTEGER, n TEXT, amt REAL, cost REAL, at TEXT);
CREATE TABLE IF NOT EXISTS reorders(
  id INTEGER PRIMARY KEY, user_id INTEGER, product_id INTEGER, n TEXT, qty INTEGER,
  status TEXT DEFAULT 'requested', at TEXT);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def pw_hash(password):
    salt = secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def pw_ok(password, stored):
    try:
        salt, digest = stored.split("$")
    except ValueError:
        return False
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return hmac.compare_digest(test, digest)


def seed_products(conn, uid):
    t = date.today()
    d = lambda n: (t + timedelta(days=n)).isoformat()
    rows = [  # name, cat, barcode, qty, buy, sell, min, mfd offset, exp offset, supplier, phone
        ("Amul Milk 500ml", "Dairy", "8901262010012", 24, 24, 28, 10, -3, 2, "Amul Distributor", "919845000001"),
        ("Britannia Bread", "Bakery", "8901063010011", 8, 30, 40, 5, -4, 1, "Britannia Depot", "919845000002"),
        ("Curd 400g", "Dairy", "8901262020013", 15, 22, 30, 8, -10, 6, "Nandini Dairy", "919845000003"),
        ("Parle-G Biscuits", "Snacks", "8901719101010", 60, 8, 10, 20, -90, 40, "City Wholesale", "919845000004"),
        ("Paracetamol 500mg", "Medicine", "8901234500011", 5, 12, 18, 10, -200, 18, "MedPlus Supplier", "919845000005"),
        ("Fresh Paneer 200g", "Dairy", "8901262030014", 6, 62, 80, 6, -8, -1, "Nandini Dairy", "919845000003"),
        ("Maggi Noodles", "Snacks", "8901058851013", 40, 12, 14, 15, -60, 90, "City Wholesale", "919845000004"),
        ("Tata Salt 1kg", "Grocery", "8904043901014", 35, 20, 25, 10, -100, 300, "City Wholesale", "919845000004"),
    ]
    for n, cat, bc, qty, buy, sell, minq, mo, eo, sup, ph in rows:
        conn.execute("INSERT INTO products(user_id,name,cat,bc,qty,buy,sell,minq,mfd,exp,sup,ph) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (uid, n, cat, bc, qty, buy, sell, minq, d(mo), d(eo), sup, ph))
    conn.executemany("INSERT INTO staff(user_id,n,r) VALUES(?,?,?)", [(uid, "Ravi", "Manager"), (uid, "Meena", "Staff")])


def init_db():
    conn = connect()
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM users").fetchone():
        cur = conn.execute("INSERT INTO users(name,shop,phone,email,pw) VALUES(?,?,?,?,?)",
                           ("Demo Owner", "Sri Lakshmi Stores", "9845000000", "demo@labellens.in", pw_hash("demo123")))
        seed_products(conn, cur.lastrowid)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database ready:", DB_PATH)
