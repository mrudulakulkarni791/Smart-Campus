"""Measures chatbot accuracy on data/tests.json.   python tools/evaluate_bot.py
Add every query that fails in real use to data/tests.json (and data/faq.json) - that IS the training loop."""
import os as _os
_ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_os.chdir(_ROOT)

import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pathfinder import Campus
from chatbot import Bot

bot = Bot(Campus())
files = sys.argv[1:] or ["data/tests.json"]
tests = [t for f in files for t in json.load(open(f, encoding="utf-8"))]
faq_goto = {"faq:" + x["id"]: x.get("goto") for x in bot.faq}
ok = 0
for t in tests:
    r = bot.reply(t["q"], "en")
    got = r["intent"] if r["intent"].startswith("faq:") else r.get("candidates", [])
    hit = (t["expect"] == got) if isinstance(got, str) else t["expect"] in got
    if not hit and not isinstance(got, str) and faq_goto.get(t["expect"]) in got:
        hit = True            # asked a FAQ question but the room index found the same place: fine
    ok += hit
    if not hit:
        print(f"FAIL  {t['q']!r:55} expected {t['expect']:12} got {got}  (score {r['score']:.2f})")
print(f"\naccuracy: {ok}/{len(tests)} = {100*ok/len(tests):.0f}%")
