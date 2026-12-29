import json, heapq, math
from lang import STEP_T, FLOOR_AT, WHERE, to_dev


class Campus:
    def __init__(self, path="data/graph.json", graph=None):
        if graph is None:
            with open(path, encoding="utf-8") as f:
                graph = json.load(f)
        g = graph
        self.meta, self.nodes = g["meta"], g["nodes"]
        self.ppm = self.meta["px_per_m"]
        self.adj = {n: [] for n in self.nodes}
        for a, b, cost, kind in g["edges"]:
            self.adj[a].append((b, cost, kind))
            self.adj[b].append((a, cost, kind))
        self.rooms = {k: v for k, v in self.nodes.items() if not v["hidden"]}

    # ---------- search ----------
    @staticmethod
    def _banned(mode):
        """mode: auto = stairs or lift | stairs = never lift | lift = never stairs (wheelchair / luggage)"""
        if mode is True: mode = "lift"
        return {"stairs": {"lift"}, "lift": {"stairs"}}.get(mode or "auto", set())

    def _dijkstra(self, start, accessible=False, goals=None):
        ban = self._banned(accessible)
        dist, prev, pq = {start: 0.0}, {}, [(0.0, start)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e18):
                continue
            if goals and u in goals:
                return dist, prev, u
            for v, c, kind in self.adj[u]:
                if kind in ban:
                    continue
                nd = d + c
                if nd < dist.get(v, 1e18):
                    dist[v], prev[v] = nd, u
                    heapq.heappush(pq, (nd, v))
        return dist, prev, None

    def nearest(self, start, tag, accessible="auto"):
        goals = {k for k, v in self.rooms.items() if tag in v["tags"]}
        goals.discard(start)
        return self._dijkstra(start, accessible, goals)[2]

    def route(self, start, goal, lang="en", accessible="auto"):
        if start not in self.nodes:
            return None
        if goal.startswith("nearest:"):
            goal = self.nearest(start, goal.split(":", 1)[1], accessible)
            if not goal:
                return None
        if goal not in self.nodes:
            return None
        dist, prev, hit = self._dijkstra(start, accessible, {goal})
        if hit is None:
            return None
        path = [goal]
        while path[-1] != start:
            path.append(prev[path[-1]])
        path.reverse()
        walk = sum(c for a, b in zip(path, path[1:]) for v, c, k in self.adj[a] if v == b and k in ("walk", "door"))
        floors = sum(1 for a, b in zip(path, path[1:]) if self.nodes[a]["floor"] != self.nodes[b]["floor"])
        pts = [{"id": n, "floor": self.nodes[n]["floor"], "x": self.nodes[n]["x"], "y": self.nodes[n]["y"]} for n in path]
        return {"from": start, "to": goal, "to_name": self.nodes[goal]["name"], "to_floor": self.nodes[goal]["floor"],
                "meters": round(walk), "minutes": max(1, round(walk / 60 + 0.5 * floors)),   # ~60 m/min + 30 s per floor
                "points": pts, "steps": self.steps(path, lang)}

    # ---------- turn-by-turn ----------
    def _near(self, node, lang):
        n = self.nodes[node]
        best, bd = None, 70
        for k, r in self.rooms.items():
            if r["floor"] != n["floor"] or "toilet" in r["tags"] or "exit" in r["tags"] or "stairs" in r["tags"]:
                continue
            d = math.dist((n["x"], n["y"]), (r["x"], r["y"]))
            if d < bd:
                best, bd = r, d
        return to_dev(best["name"], lang) if best else None

    def steps(self, path, lang="en"):
        T, out, i = STEP_T[lang], [], 0
        runs, cur = [], [path[0]]
        for a, b in zip(path, path[1:]):
            if self.nodes[a]["floor"] != self.nodes[b]["floor"]:
                runs.append(cur); cur = [b]
            else:
                cur.append(b)
        runs.append(cur)
        for ri, run in enumerate(runs):
            P = [(self.nodes[n]["x"], self.nodes[n]["y"]) for n in run]
            keep = [0]                       # drop nearly-straight intermediate points
            for k in range(1, len(P) - 1):
                a, b, c = P[keep[-1]], P[k], P[k + 1]
                if abs(self._turn(a, b, c)) > 35:
                    keep.append(k)
            keep.append(len(P) - 1)
            last = None                       # start point of the last emitted leg
            for j in range(len(keep) - 1):
                a, b = keep[j], keep[j + 1]
                d = sum(math.dist(P[m], P[m + 1]) for m in range(a, b)) / self.ppm
                if d < 1.5:
                    continue
                turn = "walk"
                if last is not None:
                    ang = self._turn(last, P[a], P[b])
                    turn = "left" if ang < -35 else "right" if ang > 35 else "walk"
                last = P[a]
                near = self._near(run[b], lang) if b != len(P) - 1 or ri < len(runs) - 1 else None
                txt = T[turn].format(d=max(1, round(d)), near=T["near"].format(name=near) if near else "")
                out.append({"type": turn, "text": txt, "floor": self.nodes[run[a]]["floor"], "node": run[a], "d": max(1, round(d))})
            if ri < len(runs) - 1:
                a, b = run[-1], runs[ri + 1][0]
                kind = next(k for v, c, k in self.adj[a] if v == b)
                f1, f2 = self.nodes[a]["floor"], self.nodes[b]["floor"]
                where = WHERE.get(a.split("_", 1)[1], {}).get(lang, "")
                txt = T[kind].format(dir=T["up"] if f2 > f1 else T["down"], floor=FLOOR_AT[lang][f2], where=where)
                out.append({"type": kind, "text": txt, "floor": f1, "node": a, "to_floor": f2})
        merged = []                       # lift 0->1, 1->2, 2->3 ... becomes one "lift to floor 3"
        for st in out:
            if merged and st["type"] in ("stairs", "lift") and merged[-1]["type"] == st["type"] and st["node"] != merged[-1]["node"] \
               and merged[-1]["to_floor"] == st["floor"]:
                p = merged[-1]; p["to_floor"] = st["to_floor"]
                p["text"] = T[p["type"]].format(dir=T["up"] if p["to_floor"] > p["floor"] else T["down"], floor=FLOOR_AT[lang][p["to_floor"]],
                                                where=WHERE.get(p["node"].split("_", 1)[1], {}).get(lang, ""))
            else:
                merged.append(st)
        out = merged
        g = self.nodes[path[-1]]
        out.append({"type": "arrive", "text": T["arrive"].format(name=to_dev(g["name"], lang)), "floor": g["floor"], "node": path[-1]})
        return out

    @staticmethod
    def _turn(a, b, c):
        """signed turn angle at b in degrees; + = right turn (screen coords, y down)"""
        h1 = math.atan2(b[1] - a[1], b[0] - a[0]); h2 = math.atan2(c[1] - b[1], c[0] - b[0])
        return (math.degrees(h2 - h1) + 180) % 360 - 180
