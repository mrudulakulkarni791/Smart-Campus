"""SQLite storage: feedback/ratings, search log, unanswered chatbot questions, admin users, audit log."""
import sqlite3, time, os
PATH = os.environ.get("CAMPUS_DB", "data/campus.db")

def conn():
    c = sqlite3.connect(PATH)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, ts TEXT, rating INTEGER, category TEXT, comment TEXT, lang TEXT, origin TEXT, dest TEXT);
        CREATE TABLE IF NOT EXISTS searches(id INTEGER PRIMARY KEY, ts TEXT, origin TEXT, dest TEXT, lang TEXT, mode TEXT, meters INTEGER);
        CREATE TABLE IF NOT EXISTS unanswered(id INTEGER PRIMARY KEY, ts TEXT, lang TEXT, text TEXT, handled INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY, pw_hash TEXT NOT NULL, created TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts TEXT, admin TEXT, action TEXT, detail TEXT);
        """)

now = lambda: time.strftime("%Y-%m-%d %H:%M:%S")

def q(sql, args=(), one=False):
    with conn() as c:
        cur = c.execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
    return (rows[0] if rows else None) if one else rows

def run(sql, args=()):
    with conn() as c:
        return c.execute(sql, args).lastrowid

def audit(admin, action, detail=""):
    run("INSERT INTO audit(ts,admin,action,detail) VALUES(?,?,?,?)", (now(), admin, action, detail[:500]))

def stats():
    fb = q("SELECT COUNT(*) n, ROUND(AVG(rating),2) avg FROM feedback", one=True)
    dist = {r["rating"]: r["n"] for r in q("SELECT rating, COUNT(*) n FROM feedback GROUP BY rating")}
    return {
        "feedback_count": fb["n"], "avg_rating": fb["avg"] or 0,
        "distribution": [dist.get(i, 0) for i in range(1, 6)],
        "searches_total": q("SELECT COUNT(*) n FROM searches", one=True)["n"],
        "searches_7d": q("SELECT COUNT(*) n FROM searches WHERE ts >= datetime('now','-7 day','localtime')", one=True)["n"],
        "unanswered_open": q("SELECT COUNT(*) n FROM unanswered WHERE handled=0", one=True)["n"],
        "top_destinations": q("SELECT dest, COUNT(*) n FROM searches GROUP BY dest ORDER BY n DESC LIMIT 8"),
        "per_day": q("SELECT substr(ts,1,10) d, COUNT(*) n FROM searches WHERE ts >= datetime('now','-14 day','localtime') GROUP BY d ORDER BY d"),
        "languages": q("SELECT lang, COUNT(*) n FROM searches GROUP BY lang"),
    }
