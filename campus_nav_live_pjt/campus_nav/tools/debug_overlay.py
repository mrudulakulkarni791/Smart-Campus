"""Draws the walking graph on top of each blueprint -> debug/floorN.png, and checks connectivity.
Run:  python tools/debug_overlay.py"""
import os as _os
_ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_os.chdir(_ROOT)

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json
from PIL import Image, ImageDraw
from pathfinder import Campus

c = Campus()
S = 1.5
os.makedirs("debug", exist_ok=True)
for f in range(6):
    im = Image.open(f"static/floors/floor{f}.png").convert("RGB")
    d = ImageDraw.Draw(im)
    seen = set()
    for a, nb in c.adj.items():
        for b, cost, kind in nb:
            if (b, a) in seen: continue
            seen.add((a, b))
            A, B = c.nodes[a], c.nodes[b]
            if A["floor"] == f and B["floor"] == f:
                col = (0, 120, 255) if (A["hidden"] and B["hidden"]) else (255, 140, 0)
                d.line([A["x"]*S, A["y"]*S, B["x"]*S, B["y"]*S], fill=col, width=3)
    for k, n in c.nodes.items():
        if n["floor"] == f:
            r = 3 if n["hidden"] else 6
            d.ellipse([n["x"]*S-r, n["y"]*S-r, n["x"]*S+r, n["y"]*S+r], fill=(0, 120, 255) if n["hidden"] else (220, 0, 0))
    im.crop((70*S, 95*S, 1270*S, 620*S)).save(f"debug/floor{f}.png")

# connectivity: every room must be reachable from the gate
dist, _, _ = c._dijkstra("F0_gate")
bad = [k for k in c.rooms if k not in dist]
print("unreachable rooms:", bad or "none")
dist, _, _ = c._dijkstra("F0_gate", accessible=True)
print("unreachable with lift only:", [k for k in c.rooms if k not in dist] or "none")
