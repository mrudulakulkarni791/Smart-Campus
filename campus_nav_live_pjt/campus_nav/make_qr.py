"""Generates QR codes -> qr/*.png.   python make_qr.py https://your-domain.com
 - qr/gate.png            : print LARGE at the main gate (opens the site with you-are-here = Main Gate)
 - qr/F<n>_stairC.png ... : stick next to stairs / lifts / junctions on every floor (re-locates the visitor)"""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # all data/ paths are relative to the project folder, whatever folder you launch from

import sys, os, json, qrcode
from PIL import Image, ImageDraw
BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://smart-campus-rosy-iota.vercel.app/").rstrip("/")
FLOOR = ["Ground floor", "1st floor", "2nd floor", "3rd floor", "4th floor", "5th floor"]
os.makedirs("qr", exist_ok=True)

def make(node_id, title, fname):
    img = qrcode.make(f"{BASE}/?start={node_id}", box_size=12, border=3).convert("RGB")
    out = Image.new("RGB", (img.width, img.height + 90), "white"); out.paste(img, (0, 0))
    ImageDraw.Draw(out).text((20, img.height + 15), f"{title}\nScan for campus navigation", fill="black")
    out.save(f"qr/{fname}.png")

nodes = json.load(open("data/graph.json", encoding="utf-8"))["nodes"]
make("F0_gate", "Main Gate", "gate")
for nid, n in nodes.items():
    if not n["hidden"] and nid.split("_")[1] in ("stairW", "stairE", "stairC", "liftC"):
        make(nid, f"{n['name']} - {FLOOR[n['floor']]}", nid)
print("QR codes written to qr/ ->", BASE)
