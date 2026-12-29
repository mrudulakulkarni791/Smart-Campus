# GCOERC Campus Navigator  (Flask + SQLite, Python only)

Gate QR -> website -> route to any room on 6 floors | voice (EN/HI/MR) | chatbot | AR camera guidance | ratings & feedback | admin console

## Run locally
    pip install -r requirements.txt
    python app.py                    # http://127.0.0.1:5000
On the first run an **admin account is created and its password is printed in the console** (or set `ADMIN_PASSWORD=...` before starting).
Admin console: http://127.0.0.1:5000/admin   -- reset/create admins any time: `python tools/create_admin.py <user>`

## Admin console (/admin)
| Tab | What you can do |
|---|---|
| Dashboard | Average rating, rating distribution, routes per day, top destinations, language usage |
| Feedback | Read / filter / delete feedback, export CSV |
| Chatbot | Add/edit/delete intents (3 languages), teach the bot from "unanswered questions", test the bot live |
| Rooms & map | Rename, move, close/re-open rooms, add new rooms by clicking on the blueprint (graph rebuilds instantly) |
| Settings | College name, timings, contact, fees (used by chatbot); change password; add admins |
| Audit log | Who changed what, and when |
Security: hashed passwords, CSRF tokens, login throttling (5 tries / 10 min), HttpOnly+SameSite cookies, rate-limited public feedback/chat, all user text escaped.

## Deploy (Render / Railway / any VPS)
Build: `pip install -r requirements.txt`   Start: `gunicorn app:app`
Environment variables:  `PRODUCTION=1` (HTTPS-only cookies)  `BEHIND_PROXY=1`  `SECRET_KEY=<random>`  `ADMIN_PASSWORD=<strong>`
Camera, microphone, compass and AR **only work over HTTPS** on phones. Then: `python make_qr.py https://your-site` and print `qr/gate.png` (main gate) and the `F*_stairW/stairE/stairC/liftC` codes for each floor.
Note: free hosting often has a temporary disk - use a persistent disk for `data/` (feedback DB, overrides, FAQ), or back it up.

## AR on a phone
Open the site on the phone -> choose destination -> **Start AR guidance**. The camera opens with a 3D arrow showing which way to walk, with the instruction on top (spoken in your language).
- First time: tap 🧭 while facing the direction of the first step (calibrates the compass).
- 👣 counts your steps and moves to the next instruction automatically; or tap ▶.
- Floor change: shows stairs/lift icon. Scan a wall QR on the new floor to re-locate.
Honest limits: it uses the phone compass + step counting, not true spatial tracking (ARKit/ARCore SLAM needs a native app). Compasses drift near steel/lifts, so keep the map handy.

## Stairs
Every floor has stairs next to the washrooms at the west and east ends, plus the centre stairs and lift. Route type **Auto / Stairs / Lift** is selectable; directions say which staircase ("west wing, near the washrooms").
Fixed: 3rd/4th-floor corridors no longer cut through the Students-Lounge stair voids.
Not yet modelled: the big lounge stairs between the 3rd and 4th floors (add as rooms + a vertical link in build_graph.py if you want them routed).

## Files
build_graph.py (map data & corridors) | pathfinder.py | chatbot.py + data/faq.json | app.py (API + admin) | db.py (SQLite) | lang.py | templates/ | tools/ (debug_overlay, evaluate_bot, create_admin)
Check geometry after any change: `python tools/debug_overlay.py` -> debug/floorN.png.   Check the bot: `python tools/evaluate_bot.py [data/tests_hard.json]`.

## Still to verify with your campus
Main Gate position (blueprints don't show outdoors), ambiguous room labels, `PX_PER_M`, college_info.json values, and walk the real routes once on each floor.
