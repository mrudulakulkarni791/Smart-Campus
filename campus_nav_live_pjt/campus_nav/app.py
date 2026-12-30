from pathlib import Path
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # all data/ paths are relative to the project folder, whatever folder you launch from
import os, json, time, secrets, csv, io, re
from collections import defaultdict
from functools import wraps
from flask import Flask, jsonify, request, render_template, session, redirect, url_for, Response, abort
from werkzeug.security import generate_password_hash, check_password_hash
import db, build_graph
from pathfinder import Campus
from chatbot import Bot
from lang import FLOOR_NAME, FLOOR_AT, to_dev

app = Flask(__name__)
os.makedirs("data", exist_ok=True)

# ---------------- config / security ----------------
def _secret():
    if os.environ.get("SECRET_KEY"): return os.environ["SECRET_KEY"]
    p = "data/secret.key"
    if not os.path.exists(p): open(p, "w").write(secrets.token_hex(32))
    return open(p).read().strip()

app.config.update(SECRET_KEY=_secret(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("PRODUCTION") == "1", PERMANENT_SESSION_LIFETIME=8 * 3600,
                  MAX_CONTENT_LENGTH=256 * 1024)
if os.environ.get("BEHIND_PROXY") == "1":                      # Render / Railway / nginx
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

@app.after_request
def headers(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
    if request.path.startswith("/admin"): r.headers["X-Frame-Options"] = "DENY"; r.headers["Cache-Control"] = "no-store"
    return r

db.init()
OV_PATH, FAQ_PATH, INFO_PATH = "data/overrides.json", "data/faq.json", "data/college_info.json"
# jload = lambda p, d: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d
# def jsave(p, obj): json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Vercel has a read-only application directory.
# Use /tmp for generated files on Vercel.
if os.getenv("VERCEL"):
    DATA_WRITE_DIR = Path("/tmp/campus_navigation_data")
else:
    DATA_WRITE_DIR = BASE_DIR / "data"

DATA_WRITE_DIR.mkdir(parents=True, exist_ok=True)


def jload(p, default):
    source_path = BASE_DIR / p
    runtime_path = DATA_WRITE_DIR / Path(p).name

    # Prefer runtime-generated data if available.
    file_path = runtime_path if runtime_path.exists() else source_path

    if file_path.exists():
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    return default


def jsave(p, obj):
    file_path = DATA_WRITE_DIR / Path(p).name

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(
            obj,
            f,
            ensure_ascii=False,
            indent=1
        )

campus = bot = None
def reload_all():
    """Rebuild graph (applying admin overrides) and retrain the bot. Called at start and after every admin change."""
    global campus, bot
    g = build_graph.build(jload(OV_PATH, {}))
    jsave("data/graph.json", g)
    campus = Campus(graph=g)
    bot = Bot(campus, FAQ_PATH, INFO_PATH)
reload_all()

def first_run_admin():
    if db.q("SELECT 1 FROM admins LIMIT 1"): return
    pw = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(9)
    db.run("INSERT INTO admins VALUES(?,?,?)", ("admin", generate_password_hash(pw), db.now()))
    print("\n" + "=" * 60 + f"\n  FIRST RUN - admin account created\n  username: admin\n  password: {pw}\n  (change it in Admin > Settings; reset with tools/create_admin.py)\n" + "=" * 60 + "\n")
first_run_admin()

# ---------------- tiny rate limiter ----------------
_hits = defaultdict(list)
def limited(key, n, per):
    t = time.time(); _hits[key] = [x for x in _hits[key] if t - x < per]
    if len(_hits[key]) >= n: return True
    _hits[key].append(t); return False
ip = lambda: request.remote_addr or "?"

# ---------------- public pages / API ----------------
ROOM_SAY = {"en": "{name} is on {floor}. Showing you the way.", "hi": "{name} {floor} है। मैं रास्ता दिखा रहा हूँ।", "mr": "{name} {floor} आहे. मी रस्ता दाखवत आहे."}
HERE_SAY = {"en": "You are already at {name}.", "hi": "आप पहले से {name} पर हैं।", "mr": "तुम्ही आधीच {name} येथे आहात."}
NEAR_SAY = {"en": " Nearest: {name}, {floor}.", "hi": " सबसे पास: {name}, {floor}।", "mr": " सर्वात जवळ: {name}, {floor}."}
mode_of = lambda a: a.get("mode") or ("lift" if a.get("accessible") == "1" else "auto")

# def pick_nearest(start, cands):
#     if len(cands) == 1 or start not in campus.nodes: return cands[0]
#     return campus._dijkstra(start, "auto", set(cands))[2] or cands[0]
def pick_nearest(start, cands, lang="en"):
    reachable = []

    for nid in cands:
        if nid not in campus.nodes:
            continue

        route_result = campus.route(start, nid, lang, "auto")

        if route_result:
            reachable.append(route_result)

    if not reachable:
        return None

    return min(reachable, key=lambda r: r["meters"])["to"]

def label(nid, lang):
    n = campus.nodes[nid]; return f"{to_dev(n['name'], lang)} - {FLOOR_NAME[lang][n['floor']]}"

@app.route("/")
def index(): return render_template("index_updated.html")

@app.route("/ar")
def ar(): return render_template("ar.html")

@app.route("/api/meta")
def meta():
    places = [{"id": k, "name": v["name"], "hi": to_dev(v["name"], "hi"), "mr": to_dev(v["name"], "mr"), "floor": v["floor"], "tags": v["tags"]}
              for k, v in campus.rooms.items()]
    info = jload(INFO_PATH, {})
    return jsonify({"meta": campus.meta, "floors": FLOOR_NAME, "places": places, "college": info.get("college_name") or "GCOERC"})

@app.route("/api/route")
def route():
    lang = request.args.get("lang", "en"); lang = lang if lang in FLOOR_NAME else "en"
    r = campus.route(request.args.get("from", "F0_gate"), request.args.get("to", ""), lang, mode_of(request.args))
    if not r: return jsonify({"error": "No route found"}), 404
    # if not request.args.get("nolog"):
    #     db.run("INSERT INTO searches(ts,origin,dest,lang,mode,meters) VALUES(?,?,?,?,?,?)", (db.now(), r["from"], r["to"], lang, mode_of(request.args), r["meters"]))
    # return jsonify(r)
    
if not request.args.get("nolog"):
    try:
        db.run(
            "INSERT INTO searches(ts,origin,dest,lang,mode,meters) VALUES(?,?,?,?,?,?)",
            (db.now(), r["from"], r["to"], lang, mode_of(request.args), r["meters"])
        )
    except Exception as e:
        app.logger.warning("Search history could not be saved: %s", e)

return jsonify(r)


# @app.route("/api/chat", methods=["POST"])
# def chat():
#     if limited("chat" + ip(), 60, 60): return jsonify({"answer": "Too many messages, please wait a moment.", "suggestions": []}), 429
#     d = request.get_json(force=True, silent=True) or {}
#     lang, start = d.get("lang", "en"), d.get("from", "F0_gate")
#     lang = lang if lang in FLOOR_NAME else "en"
#     msg = str(d.get("message", ""))[:300]
#     r = bot.reply(msg, lang)
#     out = {"answer": r.get("answer", ""), "goto": r.get("goto"), "suggestions": [], "intent": r["intent"]}
#     if r.get("candidates"):
#         t = pick_nearest(start, r["candidates"]); n = campus.nodes[t]
#         if t == start: out["answer"], out["goto"] = HERE_SAY[lang].format(name=to_dev(n["name"], lang)), None
#         else: out["answer"], out["goto"] = ROOM_SAY[lang].format(name=to_dev(n["name"], lang), floor=FLOOR_AT[lang][n["floor"]]), t
#         if r["intent"] == "ambiguous": out["suggestions"] = [{"id": s["id"], "label": label(s["id"], lang)} for s in r["suggestions"]]
#     elif isinstance(out["goto"], str) and out["goto"].startswith("nearest:"):
#         rr = campus.route(start, out["goto"], lang)
#         if rr:
#             n = campus.nodes[rr["to"]]; out["answer"] += NEAR_SAY[lang].format(name=to_dev(n["name"], lang), floor=FLOOR_AT[lang][n["floor"]])
#         else: out["goto"] = None
#     elif r.get("suggestions"):
#         out["suggestions"] = [{"id": s["id"], "label": label(s["id"], lang)} for s in r["suggestions"]]
#     if r["intent"] == "fallback" and msg.strip():
#         db.run("INSERT INTO unanswered(ts,lang,text) VALUES(?,?,?)", (db.now(), lang, msg))
#     return jsonify(out)

@app.route("/api/chat", methods=["POST"])
def chat():
    if limited("chat" + ip(), 60, 60):
        return jsonify({
            "answer": "Too many messages. Please wait a moment.",
            "suggestions": []
        }), 429

    d = request.get_json(force=True, silent=True) or {}

    lang = d.get("lang", "en")
    lang = lang if lang in ("en", "hi", "mr") else "en"

    start = str(d.get("from", "F0_gate"))

    # Validate the starting location
    if start not in campus.nodes:
        start = "F0_gate"

    msg = str(d.get("message", "")).strip()[:300]

    if not msg:
        return jsonify({
            "answer": {
                "en": "Please enter your question.",
                "hi": "कृपया अपना प्रश्न लिखें।",
                "mr": "कृपया तुमचा प्रश्न लिहा."
            }[lang],
            "suggestions": []
        })

    try:
        r = bot.reply(msg, lang)

        out = {
            "answer": r.get("answer") or "",
            "goto": None,
            "suggestions": [],
            "intent": r.get("intent", "fallback")
        }

        # Case 1: The chatbot found one or more matching rooms
        candidates = r.get("candidates") or []

        if candidates:
            destination = pick_nearest(start, candidates, lang)

            if destination:
                n = campus.nodes[destination]

                if destination == start:
                    out["answer"] = HERE_SAY[lang].format(
                        name=to_dev(n["name"], lang)
                    )
                else:
                    out["answer"] = ROOM_SAY[lang].format(
                        name=to_dev(n["name"], lang),
                        floor=FLOOR_AT[lang][n["floor"]]
                    )
                    out["goto"] = destination

            else:
                out["answer"] = {
                    "en": "I found a matching place, but no route is available from your current location.",
                    "hi": "मुझे संबंधित स्थान मिला, लेकिन आपकी वर्तमान जगह से रास्ता उपलब्ध नहीं है।",
                    "mr": "मला संबंधित ठिकाण सापडले, पण तुमच्या सध्याच्या ठिकाणाहून मार्ग उपलब्ध नाही."
                }[lang]

            # Show suggestions only if they exist in the graph
            if r.get("intent") == "ambiguous":
                for s in r.get("suggestions", []):
                    sid = s.get("id")

                    if sid in campus.rooms:
                        out["suggestions"].append({
                            "id": sid,
                            "label": label(sid, lang)
                        })

        # Case 2: The FAQ returned a nearest-place destination
        elif isinstance(r.get("goto"), str) and r["goto"].startswith("nearest:"):

            route_result = campus.route(
                start,
                r["goto"],
                lang,
                "auto"
            )

            if route_result:
                destination = route_result["to"]
                n = campus.nodes[destination]

                out["goto"] = destination
                out["answer"] += NEAR_SAY[lang].format(
                    name=to_dev(n["name"], lang),
                    floor=FLOOR_AT[lang][n["floor"]]
                )

            else:
                out["goto"] = None
                out["answer"] += {
                    "en": " Sorry, I could not find a reachable location.",
                    "hi": " क्षमा करें, मुझे पहुँचने योग्य स्थान नहीं मिला।",
                    "mr": " क्षमस्व, मला पोहोचता येईल असे ठिकाण सापडले नाही."
                }[lang]

        # Case 3: The FAQ returned a direct destination ID
        elif isinstance(r.get("goto"), str):

            destination = r["goto"]

            route_result = campus.route(
                start,
                destination,
                lang,
                "auto"
            )

            if route_result:
                out["goto"] = destination

            else:
                out["goto"] = None
                out["answer"] += {
                    "en": " Sorry, navigation to this location is currently unavailable.",
                    "hi": " क्षमा करें, इस स्थान के लिए नेविगेशन अभी उपलब्ध नहीं है।",
                    "mr": " क्षमस्व, या ठिकाणासाठी नेव्हिगेशन सध्या उपलब्ध नाही."
                }[lang]

        # Case 4: Display general chatbot suggestions
        elif r.get("suggestions"):
            for s in r["suggestions"]:
                sid = s.get("id")

                if sid in campus.rooms:
                    out["suggestions"].append({
                        "id": sid,
                        "label": label(sid, lang)
                    })

        # Save unanswered questions for admin review
        if out["intent"] == "fallback":
            db.run(
                "INSERT INTO unanswered(ts,lang,text) VALUES(?,?,?)",
                (db.now(), lang, msg)
            )

        return jsonify(out)

    except Exception:
        app.logger.exception("Chatbot processing failed")

        return jsonify({
            "answer": {
                "en": "Sorry, I could not process your request. Please try asking in another way.",
                "hi": "क्षमा करें, मैं आपका अनुरोध समझ नहीं पाया। कृपया दूसरे तरीके से पूछें।",
                "mr": "क्षमस्व, मला तुमचा प्रश्न समजला नाही. कृपया वेगळ्या पद्धतीने विचारा."
            }[lang],
            "suggestions": []
        }), 200

CATS = {"navigation", "chatbot", "ar", "design", "other"}
@app.route("/api/feedback", methods=["POST"])
def feedback():
    if limited("fb" + ip(), 10, 3600): return jsonify({"error": "rate_limited"}), 429
    d = request.get_json(force=True, silent=True) or {}
    try: rating = int(d.get("rating"))
    except (TypeError, ValueError): return jsonify({"error": "rating required"}), 400
    if not 1 <= rating <= 5: return jsonify({"error": "rating must be 1-5"}), 400
    cat = d.get("category") if d.get("category") in CATS else "other"
    lang = d.get("lang") if d.get("lang") in FLOOR_NAME else "en"
    db.run("INSERT INTO feedback(ts,rating,category,comment,lang,origin,dest) VALUES(?,?,?,?,?,?,?)",
           (db.now(), rating, cat, str(d.get("comment", ""))[:1000].strip(), lang, str(d.get("origin", ""))[:40], str(d.get("dest", ""))[:40]))
    return jsonify({"ok": True})

@app.route("/api/rating_summary")
def rating_summary():
    s = db.q("SELECT COUNT(*) n, ROUND(AVG(rating),1) avg FROM feedback", one=True)
    return jsonify({"count": s["n"], "avg": s["avg"] or 0})

# ---------------- admin ----------------
def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not session.get("admin"):
            return (jsonify({"error": "auth"}), 401) if request.path.startswith("/admin/api") else redirect("/admin/login")
        if request.method not in ("GET", "HEAD") and not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf", "x")):
            return jsonify({"error": "csrf"}), 403
        return f(*a, **k)
    return w

def csrf():
    session.setdefault("csrf", secrets.token_hex(16)); return session["csrf"]

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    err = ""
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")): err = "Session expired, try again."
        elif limited("login" + ip(), 5, 600): err = "Too many attempts. Try again in 10 minutes."
        else:
            u = db.q("SELECT * FROM admins WHERE username=?", (request.form.get("username", "").strip(),), one=True)
            if u and check_password_hash(u["pw_hash"], request.form.get("password", "")):
                session.clear(); session.permanent = True; session["admin"] = u["username"]; csrf()
                db.audit(u["username"], "login"); return redirect("/admin")
            err = "Invalid username or password."
    return render_template("admin_login.html", csrf=csrf(), error=err)

@app.route("/admin/logout")
def admin_logout():
    db.audit(session.get("admin", "?"), "logout"); session.clear(); return redirect("/admin/login")

@app.route("/admin")
@login_required
def admin(): return render_template("admin.html", csrf=csrf(), user=session["admin"])

@app.route("/admin/api/stats")
@login_required
def a_stats(): return jsonify(db.stats())

@app.route("/admin/api/feedback")
@login_required
def a_feedback():
    r = request.args.get("rating", type=int)
    rows = db.q("SELECT * FROM feedback" + (" WHERE rating=?" if r else "") + " ORDER BY id DESC LIMIT 500", (r,) if r else ())
    return jsonify(rows)

@app.route("/admin/api/feedback/<int:i>", methods=["DELETE"])
@login_required
def a_fb_del(i): db.run("DELETE FROM feedback WHERE id=?", (i,)); db.audit(session["admin"], "delete_feedback", str(i)); return jsonify({"ok": True})

@app.route("/admin/feedback.csv")
@login_required
def a_fb_csv():
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(["id", "time", "rating", "category", "comment", "lang", "from", "to"])
    for r in db.q("SELECT * FROM feedback ORDER BY id"):
        w.writerow([r["id"], r["ts"], r["rating"], r["category"], r["comment"], r["lang"], r["origin"], r["dest"]])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=feedback.csv"})

# --- chatbot management
@app.route("/admin/api/faq", methods=["GET", "POST"])
@login_required
def a_faq():
    faq = jload(FAQ_PATH, [])
    if request.method == "GET": return jsonify(faq)
    d = request.get_json(force=True)
    fid = re.sub(r"[^a-z0-9_]", "", str(d.get("id", "")).lower())
    if not fid or any(x["id"] == fid for x in faq): return jsonify({"error": "id missing or already exists"}), 400
    faq.append(clean_faq(fid, d)); jsave(FAQ_PATH, faq); reload_all(); db.audit(session["admin"], "faq_add", fid); return jsonify({"ok": True})

def clean_faq(fid, d):
    lines = lambda v: [s.strip() for s in (v if isinstance(v, list) else str(v).split("\n")) if s.strip()]
    item = {"id": fid, "q": {l: lines(d["q"].get(l, [])) for l in ("en", "hi", "mr")}, "a": {l: str(d["a"].get(l, "")).strip() for l in ("en", "hi", "mr")}}
    if str(d.get("goto", "")).strip(): item["goto"] = str(d["goto"]).strip()
    return item

@app.route("/admin/api/faq/<fid>", methods=["PUT", "DELETE"])
@login_required
def a_faq_one(fid):
    faq = jload(FAQ_PATH, []); idx = next((i for i, x in enumerate(faq) if x["id"] == fid), None)
    if idx is None: abort(404)
    if request.method == "DELETE": faq.pop(idx)
    else: faq[idx] = clean_faq(fid, request.get_json(force=True))
    jsave(FAQ_PATH, faq); reload_all(); db.audit(session["admin"], "faq_" + request.method.lower(), fid); return jsonify({"ok": True})

@app.route("/admin/api/unanswered")
@login_required
def a_un(): return jsonify(db.q("SELECT text, lang, COUNT(*) n, MAX(ts) last, MIN(id) id FROM unanswered WHERE handled=0 GROUP BY lower(text), lang ORDER BY n DESC, last DESC LIMIT 200"))

@app.route("/admin/api/unanswered/<int:i>/<act>", methods=["POST"])
@login_required
def a_un_act(i, act):
    row = db.q("SELECT * FROM unanswered WHERE id=?", (i,), one=True)
    if not row: abort(404)
    if act == "add":
        d = request.get_json(force=True); faq = jload(FAQ_PATH, []); it = next((x for x in faq if x["id"] == d.get("faq_id")), None)
        if not it: return jsonify({"error": "unknown intent"}), 400
        lg = d.get("lang") if d.get("lang") in ("en", "hi", "mr") else row["lang"]
        it["q"].setdefault(lg, []).append(row["text"]); jsave(FAQ_PATH, faq); reload_all(); db.audit(session["admin"], "faq_learn", f"{it['id']}: {row['text']}")
    db.run("UPDATE unanswered SET handled=1 WHERE lower(text)=lower(?) AND lang=?", (row["text"], row["lang"]))
    return jsonify({"ok": True})

@app.route("/admin/api/bot_test", methods=["POST"])
@login_required
def a_bot_test():
    d = request.get_json(force=True); r = bot.reply(str(d.get("text", ""))[:300], d.get("lang", "en"))
    c = r.get("candidates"); return jsonify({"intent": r["intent"], "score": round(float(r["score"]), 2), "answer": r.get("answer"), "goto": r.get("goto"),
                                             "rooms": [label(x, "en") for x in (c or [])[:4]]})

# --- rooms / map
def disabled_rooms():
    ov = jload(OV_PATH, {}); out = []
    for nid, o in (ov.get("rooms") or {}).items():
        if o.get("disabled"):
            f, rid = int(nid[1]), nid.split("_", 1)[1]
            r = next((x for x in build_graph.R[f] if x[0] == rid), None)
            if r: out.append({"id": nid, "name": r[1], "floor": f, "x": r[2], "y": r[3], "tags": [], "disabled": True})
    return out

@app.route("/admin/api/rooms")
@login_required
def a_rooms():
    ov = jload(OV_PATH, {}); added = {f"F{a['floor']}_{a['id']}" for a in ov.get("added", [])}
    rooms = [{"id": k, "name": v["name"], "floor": v["floor"], "x": v["x"], "y": v["y"], "tags": v["tags"], "disabled": False,
              "added": k in added, "edited": k in (ov.get("rooms") or {})} for k, v in campus.rooms.items()]
    return jsonify({"rooms": rooms + disabled_rooms(), "meta": campus.meta, "floors": FLOOR_NAME})

def save_ov(ov): jsave(OV_PATH, ov); reload_all()

@app.route("/admin/api/rooms/<nid>", methods=["POST", "DELETE"])
@login_required
def a_room_one(nid):
    ov = jload(OV_PATH, {}); ov.setdefault("rooms", {}); ov.setdefault("added", [])
    f, rid = int(nid[1]), nid.split("_", 1)[1]; add = next((a for a in ov["added"] if a["floor"] == f and a["id"] == rid), None)
    if request.method == "DELETE":
        if add: ov["added"].remove(add)
        else: ov["rooms"][nid] = {**ov["rooms"].get(nid, {}), "disabled": True}
        db.audit(session["admin"], "room_close", nid)
    else:
        d = request.get_json(force=True); upd = {}
        if "name" in d: upd["name"] = str(d["name"]).strip()[:80] or None
        for k in ("x", "y"):
            if k in d: upd[k] = max(0, min(1310 if k == "x" else 926, int(d[k])))
        if "tags" in d: upd["tags"] = " ".join(re.findall(r"[a-z]+", str(d["tags"]).lower()))
        if "disabled" in d: upd["disabled"] = bool(d["disabled"])
        upd = {k: v for k, v in upd.items() if v is not None}
        if add: add.update({k: v for k, v in upd.items() if k != "disabled"})
        else: ov["rooms"][nid] = {**ov["rooms"].get(nid, {}), **upd}
        db.audit(session["admin"], "room_edit", f"{nid} {upd}")
    save_ov(ov); return jsonify({"ok": True})

@app.route("/admin/api/rooms", methods=["POST"])
@login_required
def a_room_add():
    d = request.get_json(force=True); ov = jload(OV_PATH, {}); ov.setdefault("added", [])
    rid = re.sub(r"[^A-Za-z0-9]", "", str(d.get("id", "")))[:12]; f = int(d.get("floor", 0))
    if not rid or not str(d.get("name", "")).strip() or not 0 <= f <= 5: return jsonify({"error": "id, name and floor required"}), 400
    if f"F{f}_{rid}" in campus.nodes or any(a["floor"] == f and a["id"] == rid for a in ov["added"]): return jsonify({"error": "id already used on that floor"}), 400
    ov["added"].append({"floor": f, "id": rid, "name": str(d["name"]).strip()[:80], "x": int(d["x"]), "y": int(d["y"]), "tags": " ".join(re.findall(r"[a-z]+", str(d.get("tags", "")).lower()))})
    save_ov(ov); db.audit(session["admin"], "room_add", f"F{f}_{rid}"); return jsonify({"ok": True})

@app.route("/admin/api/rooms_reset", methods=["POST"])
@login_required
def a_rooms_reset():
    if os.path.exists(OV_PATH): os.remove(OV_PATH)
    reload_all(); db.audit(session["admin"], "rooms_reset"); return jsonify({"ok": True})

# --- settings
@app.route("/admin/api/info", methods=["GET", "PUT"])
@login_required
def a_info():
    if request.method == "GET": return jsonify(jload(INFO_PATH, {}))
    d = request.get_json(force=True); jsave(INFO_PATH, {k: str(d.get(k, ""))[:300] for k in ("college_name", "timings", "contact", "fees")})
    reload_all(); db.audit(session["admin"], "info_edit"); return jsonify({"ok": True})

@app.route("/admin/api/password", methods=["POST"])
@login_required
def a_pw():
    d = request.get_json(force=True); u = db.q("SELECT * FROM admins WHERE username=?", (session["admin"],), one=True)
    if not check_password_hash(u["pw_hash"], d.get("current", "")): return jsonify({"error": "Current password is wrong"}), 400
    if len(d.get("new", "")) < 8: return jsonify({"error": "New password must be at least 8 characters"}), 400
    db.run("UPDATE admins SET pw_hash=? WHERE username=?", (generate_password_hash(d["new"]), u["username"])); db.audit(u["username"], "password_change")
    return jsonify({"ok": True})

@app.route("/admin/api/admins", methods=["GET", "POST"])
@login_required
def a_admins():
    if request.method == "GET": return jsonify(db.q("SELECT username, created FROM admins"))
    d = request.get_json(force=True); u = re.sub(r"[^A-Za-z0-9_.-]", "", str(d.get("username", "")))[:30]
    if not u or len(d.get("password", "")) < 8: return jsonify({"error": "username and a password of 8+ characters required"}), 400
    if db.q("SELECT 1 FROM admins WHERE username=?", (u,)): return jsonify({"error": "username taken"}), 400
    db.run("INSERT INTO admins VALUES(?,?,?)", (u, generate_password_hash(d["password"]), db.now())); db.audit(session["admin"], "admin_add", u); return jsonify({"ok": True})

@app.route("/admin/api/audit")
@login_required
def a_audit(): return jsonify(db.q("SELECT * FROM audit ORDER BY id DESC LIMIT 100"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
