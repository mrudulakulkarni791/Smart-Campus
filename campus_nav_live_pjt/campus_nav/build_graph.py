"""
Builds data/graph.json from the room list + corridor layout below.

All coordinates are in the 1310 x 926 pixel space of the blueprint PDFs
(PDF page 1191x842 pt scaled by 1.1). Room positions were read from the text
layer of your PDFs (exact). Corridor lines are my reading of the drawings:
run `python tools/debug_overlay.py` and look at debug/*.png to check/fix them.
"""
import json, math, collections
PX_PER_M = 10.3          # 104.74 m overall building length = ~1080 px on the 4th floor plan
STAIR_COST = 8.0         # metres-equivalent per floor by stairs
LIFT_COST = 10.0         # per floor by lift (includes waiting)

def tags_for(name, extra=""):
    n, t = name.lower(), set(extra.split())
    for key, tag in [("lab", "lab"), ("class", "classroom"), ("toilet", "toilet"), ("office", "office"),
                     ("cabin", "office"), ("seminar", "seminar"), ("library", "library"), ("reading", "library"),
                     ("lounge", "lounge"), ("store", "store"), ("canteen", "canteen"), ("exit", "exit")]:
        if key in n: t.add(tag)
    return sorted(t)

# ---- rooms:  (id, name, x, y [, extra tags]) --------------------------------------------------
R = {0: [
 ("005a","Store (005a)",233,154),("005b","Store 005b",312,154),("004","Store (004)",392,154),("003","Store (003)",456,154),
 ("002B","Pantry (002B)",492,142),("002A","Board Room (002A)",550,153,"hall"),("001","Conference Room (001)",671,154,"hall"),
 ("015","Staff/Guest Gents Toilet (015)",777,190),("016","Staff/Guest Ladies Toilet (016)",799,178),
 ("017","Power Engine Lab (017)",868,152),("018","Strength of Material Lab (018)",1026,154),("019","Central Stores (019)",1106,238),
 ("020","Girls Toilet (East wing) (020)",1163,246),("021","Gents/Staff Toilet (East wing)(021)",1196,250),
 ("007","Girls Toilet (West wing) (007)",173,262),("008","Boys Toilet (West wing)(008)",139,262),
 ("006","Auditorium(006)",388,277,"hall"),("sports","Sports Room",218,291),("green","Green Room",219,341),
 ("kitchen","Kitchen",229,423),("009","Canteen (009)",378,410),
 ("010D","EDP & Purchase (010D)",549,261,"office"),("010C","Admin Dept (010C)",573,328,"office"),
 ("010","Admin Department (010)",551,371,"office"),("010B","A/C Dept (010B)",570,411,"office"),("010A","Cash Counter (010A)",533,447,"office cash"),
 ("011","Entrance Lobby (011)",648,406,"lobby"),("012","Reception (012)",668,313,"office"),("013","House Keeping Room (013)",659,263),
 ("023","HR Office (023)",786,262),("025P","Principal Room (025P)",787,314,"principal"),("025R","Principal Reception (025R)",768,363,"office"),
 ("025C","C.A.O. Office (025C)",785,417),
 ("022","M/C Shop (022)",1090,295,"lab"),("022A","M/C Shop (022A)",1122,330,"lab"),("022B","Carpentry Shop (022B)",979,307,"lab"),
 ("022C","Smithy Shop (022C)",864,277,"lab"),("022D","Fitting Shop (022D)",866,342,"lab"),("022E","Workshop Superintendent Cabin (022E)",974,382,"office"),
 ("022F","Welding Shop (022F)",866,421,"lab"),("022G","Working Space (022G)",987,445),("022H","CNC Shop (022H)",1111,432,"lab"),
 ("PL","Project Lab",1178,408),
 ("stairW","Stairs (West wing, near washrooms)",155,330,"stairs"),("stairE","Stairs (East wing, near washrooms)",1168,323,"stairs"),("stairC","Stairs (Centre)",678,250,"stairs"),
 ("liftC","Lift",705,280,"lift"),
 ("exitW","Emergency Exit (West)",154,396,"exit"),("exitC","Emergency Exit (Entrance)",619,396,"exit"),("exitE","Emergency Exit (East)",1186,298,"exit"),
 ("dropoff","Drop-off Lobby",660,505,"entrance"),("gate","Main Gate",665,575,"gate"),
],
1: [
 ("104","Environmental Engineering Lab (104)",458,175),("102","Fluid Mechanics Lab (102)",538,175),("101","Seminar Hall (101)",657,175),
 ("116","Geotechnical Lab (116)",775,175),("117","Model Lab (117)",855,175),("119","Civil CAD Lab (119)",935,174),("120","Design Lab (120)",1014,174),
 ("106B","MCR-2 (106B)",297,188),("106A","MCR-1 (106A)",377,191),("121C","Server Room (121C)",1092,208),("107","Girls Common Room (107)",223,220),
 ("121A","Faculty Room (121A)",1090,257,"office"),("105","Transportation Engineering Lab (105)",459,297),("103","Store Room (103)",537,287),
 ("115","First Aid & Medical Room (115)",537,341,"firstaid"),("118","Engg. Geology Lab & Survey Lab (118)",853,293),
 ("129","Exam Control Room (129)",774,337,"office exam"),("110"," Civil HOD Cabin & Department Office (110)",222,373),
 ("124","MBA & BBA HOD Cabin & Department Office (East) (124)",1093,374),("111","MCR-3 (111)",301,422),("112","Computer Centre (112+113)",419,422,"lab computer"),
 ("114","Language Lab (114)",546,422),("128","Engg. Mechanics Lab (128)",776,422),("127"," Civil Classroom 3 (127)",857,422),("126"," Civil Classroom 2 (126)",936,422),
 ("125","Civil Classroom 1 (125)",1016,422),
 ("twc","Toilets (West wing)",150,225,"toilet"),("tec","Toilets (East wing)",1165,235,"toilet"),
 ("stairW","Stairs (West wing, near washrooms)",144,347,"stairs"),("stairE","Stairs (East wing, near washrooms)",1154,347,"stairs"),("stairC","Stairs (Centre)",657,274,"stairs"),
 ("liftC","1st Floor Lift",695,303,"lift"),("exitW","Emergency Exit (West)",142,325,"exit"),("exitE","Emergency Exit (East)",1170,315,"exit"),
],
2 : [
#  ("201C","Library Processing (201C)",600,126,"library"),("201B","Librarian (201B)",639,126,"library"),("201A","E-Library (201A)",701,129,"library"),
#  ("LIB","Library (Issuing Counter)",615,179,"library"),("201D","Library Stack Area (201D)",495,176,"library")
 ("202","Computer Centre (202)",495,259,"lab computer"),("203A","Project Lab (203A)",289,136),("203","Language Lab (203)",378,136),
 ("204"," First Year HOD & Dept. Office (204)",208,184),("207","Faculty Room (207)",207,344,"office"),("208","CO Class Room 4 (208)",289,395),
 ("209","First Year Class Room 1 (209)",373,395),("210","Tutorial Room (210)",455,395),("211","First Year Class Room 3 (211)",539,395),("212","Drawing Hall (212)",662,392,"hall"),
 ("213","Reading Room (213)",827,241,"library"),("OUT","Outdoor Reading Area",837,143,"library"),("214","ELX Lab (214)",952,136),
 ("215","Physics Lab (215)",1034,136),("216","Chemistry Lab (216)",1115,180),("219","IQAC Cell (219)",1117,345,"office"),("220","First Year Classroom (220)",1035,395),
 ("221","FE Lab 3 (221)",952,395),("222","First Year Classroom 4 (222)",869,395),("223","First Year Class Room 5 (223)",785,395),
 ("twc","Toilets (West wing)",132,190,"toilet"),("tec","Toilets (East wing)",1190,190,"toilet"),
 ("stairW","Stairs (West wing, near washrooms)",143,316,"stairs"),("stairE","Stairs (East wing, near washrooms)",1180,316,"stairs"),("stairC","Stairs (Centre)",661,241,"stairs"),
 ("liftC","2nd Floor Lift",700,269,"lift"),("exitW","Emergency Exit (West)",122,297,"exit"),("exitE","Emergency Exit (East)",1194,288,"exit"),
],
3: [
 ("305","Digital Electronics Lab (305)",294,147),("304","Software Lab (304)",381,147),("303","Programming Lab (303)",466,199),("302","Network Lab (302)",553,198),
 ("301B","Project Lab (301B)",635,153),("301A","Database Lab (301A)",723,153),("313","Siemens LV Switch Gear Lab (313)",807,198),
 ("314","Siemens Drive Lab (314)",896,198),("315","Siemens Automotive Lab (315)",979,147),("316","Bosch Auto Electrical Lab (316)",1065,147),
 ("317","Siemens Mechatronics Lab (317)",1150,191),("306"," Computer Dept HOD Office (306)",212,191),("309","Computer Class Room 1 (309)",212,356),
 ("310","Computer Class Room 2 (310)",295,406),("311","Computer Class Room 3 (311)",381,406),("312","LCS Seminar Hall (312)",680,410,"seminar"),
 ("320","Training & Placement (320)",1150,356,"office"),("321","Training & Placement (321)",1065,406,"office"),
 ("322","Computer Classroom 4 (322)",979,406),("323","Open Area (323)",477,340),("LNGW","Students Lounge (West)",512,463),("LNGE","Students Lounge (East)",856,463),
 ("twc","Toilets (West wing)",135,205,"toilet"),("tec","Toilets (East wing)",1225,205,"toilet"),
 ("stairW","Stairs (West wing, near washrooms)",126,333,"stairs"),("stairE","Stairs (East wing, near washrooms)",1234,333,"stairs"),("stairC","Stairs (Centre)",680,259,"stairs"),
 ("liftC","3rd Floor Lift",720,286,"lift"),("exitW","Emergency Exit (West)",122,300,"exit"),("exitE","Emergency Exit (East)",1228,305,"exit"),
],
4: [
 ("407","ADE & PE Lab (407)",319,170),("406","FMA & EMI Lab (406)",399,170),("404","C.S. & S.G.P. Lab (404)",478,170),("402","Simulation Lab (402)",560,170),
 ("401","Electrical Machines Lab (401)",699,168),("401B","MST & HVE Lab (401B)",793,188),("416","AIDS Classroom (416)",874,170),("418"," AIDS Classroom (418)",954,170),
 ("419","Machine Learning Lab (419)",1033,170),("408"," Electrical H.O.D. & Dept. Office (408)",243,211),("420","AI & DS HoD Cabin (420)",1113,211),
 ("405","Project Lab (405)",479,286),("403","BEE Lab (403)",558,288),("415","Open Source Lab (415)",796,286),("417","Project Lab (417)",874,286),
 ("411","Electrical Class Room 1 (411)",243,364),("412","Electrical Class Room 2 (412)",320,410),("413","Electrical Class Room 3 (413)",400,411),("414A","AEDC & PLC Lab (414A)",634,415),
 ("414","Student Cell & Faculty Room (414)",714,415,"office"),("425","DS Lab (425)",954,411),("424","A.I. Lab (424)",1034,411),("423","Data Structure Lab (423)",1113,364),
 ("twc","Toilets (West wing)",167,225,"toilet"),("tec","Toilets (East wing)",1185,235,"toilet"),
 ("stairW","Stairs (West wing, near washrooms)",163,342,"stairs"),("stairE","Stairs (East wing, near washrooms)",1190,342,"stairs"),("stairC","Stairs (Centre)",676,274,"stairs"),
 ("liftC","4th Floor Lift",713,298,"lift"),("exitW","Emergency Exit (West)",159,313,"exit"),("exitE","Emergency Exit (East)",1185,317,"exit"),
],
5: [
 ("506","MQC & MET. Lab (506)",269,141),("505","MAP & Mechatronics Lab (505)",353,141),("503","A&R Computer Lab (503)",437,141,"computer"),
 ("501","Design Lab & TOM Lab (501)",599,142),("517","CAD Lab (517)",773,140),("519","HT Lab (519)",856,141),("521","Turbo Machine & RAC Lab (521)",942,141),
 ("522","F.M.-I Lab (522)",1025,141),("507","AR HOD Cabin (507)",187,184,"office"),("523","Academic Dean Cabin (523)",1088,183,"office"),
 ("HODE","Mechanical HOD Cabin & Faculty/Meeting Room",1118,235,"office"),("504","Industrial ELX. Lab (504)",438,264),("502","Tutorial Room (502)",522,257),
 ("515","Tutorial Room (515)",522,311),("518","Makers Space (518)",774,263),("520","Department Library (520)",857,264,"library"),
 ("510","Student Cells & Faculty Room (510)",187,346,"office"),("511","AR Classroom (511)",269,395),("512","AR Classroom (512)",354,396),
 ("513","AR Classroom (513)",438,396),("514","AR Classroom (514)",523,396),("516","Seminar Hall (516)",651,403),("529","Mechanical Class Room 2 (529)",773,398),
 ("528","Mechanical Class Room 1 (528)",856,396),("527","Stacking Room (527)",942,396),("526A","Yoga Room (526A)",1026,395),("526","Boys Common Room (526)",1113,358),
 ("twc","Toilets (West wing)",110,200,"toilet"),("tec","Toilets (East wing)",1185,200,"toilet"),
 ("stairW","Stairs (West wing, near washrooms)",104,323,"stairs"),("stairE","Stairs (East wing, near washrooms)",1192,323,"stairs"),("stairC","Stairs (Centre)",648,247,"stairs"),
 ("liftC","5th Floor Lift",687,275,"lift"),("exitW","Emergency Exit (West)",100,292,"exit"),("exitE","Emergency Exit (East)",1188,296,"exit"),
]}

# ---- corridors: polylines (shared points merge automatically) --------------------------------
def grid(yN, yS, xl, xr, verts, lobL, lobR, lobY_L, lobY_R, s_ranges=None):
    P = [[(xl, yN), (xr, yN)]]
    for a, b in (s_ranges or [(xl, xr)]):
        P.append([(a, yS), (b, yS)])
    for x in sorted(set([xl, xr] + verts)):
        P.append([(x, yN), (x, yS)])
    P.append([lobL, (xl, lobY_L)]); P.append([lobR, (xr, lobY_R)])
    return P

C = {
 0: [[(190,235),(1140,235)], [(598,235),(598,358)], [(742,235),(742,358)], [(598,358),(742,358)],
     [(648,358),(648,455),(660,505),(665,575)], [(190,235),(190,330)], [(1140,235),(1140,440)], [(922,235),(922,450)]],
 1: grid(262,381,279,1045,[406,905],(215,318),(1096,323),318,323,[(279,583),(735,1045)]),
 2: grid(226,353,262,1075,[588,727],(195,286),(1117,290),286,290),
 3: grid(240,384,263,1105,[600,745,945],(204,296),(1158,305),296,305,[(263,425),(600,765),(935,1105)]),
 4: grid(253,376,285,1065,[425,605,745,925],(244,315),(1111,315),315,315,[(285,439),(601,758),(916,1065)]),
 5: grid(230,360,240,1062,[392,578,722,910],(174,292),(1110,296),292,296),
}
# rooms that are reached THROUGH another room (no corridor of their own on the drawing)
VIA = {0: {"sports":"006","green":"006","009":"006","kitchen":"009"}}
# (a, b) rooms joined by an explicit edge instead of snapping to a corridor
LIFT_FLOORS = range(6)

def seg_proj(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx-ax, by-ay
    L2 = dx*dx + dy*dy
    t = 0 if L2 == 0 else max(0, min(1, ((px-ax)*dx + (py-ay)*dy) / L2))
    return (round(ax+t*dx), round(ay+t*dy))

def apply_overrides(ov):
    """ov = {"rooms": {"F1_102": {"name":..,"x":..,"y":..,"tags":"..","disabled":bool}}, "added": [{"floor":1,"id":"X1","name":..,"x":..,"y":..,"tags":".."}]}"""
    rooms = {f: [list(r) for r in R[f]] for f in R}
    for f in rooms:
        out = []
        for r in rooms[f]:
            o = (ov.get("rooms") or {}).get(f"F{f}_{r[0]}")
            if o:
                if o.get("disabled"): continue
                r[1] = o.get("name", r[1]); r[2] = int(o.get("x", r[2])); r[3] = int(o.get("y", r[3]))
                if "tags" in o: r += [""] * (5 - len(r)); r[4] = o["tags"]
            out.append(r)
        rooms[f] = out
    for a in ov.get("added") or []:
        rooms[int(a["floor"])].append([a["id"], a["name"], int(a["x"]), int(a["y"]), a.get("tags", "")])
    return rooms

def build(overrides=None):
    rooms = apply_overrides(overrides or {})
    nodes, edges = {}, []
    def add_edge(a, b, cost, kind="walk"):
        edges.append([a, b, round(cost, 1), kind])
    for f in range(6):
        segs = []
        for pl in C.get(f, []):
            segs += list(zip(pl, pl[1:]))
        # room projections
        proj = {}
        for r in rooms[f]:
            rid, name, x, y = r[:4]
            if rid in VIA.get(f, {}): continue
            best = min(((math.dist((x, y), seg_proj((x, y), a, b)), seg_proj((x, y), a, b)) for a, b in segs))
            proj[rid] = best[1]
        pts = set(p for s in segs for p in s) | set(proj.values())
        # corridor nodes
        key = {}
        def cid(p):
            if p not in key:
                key[p] = f"F{f}_c{len(key)}"
                nodes[key[p]] = {"name": "", "floor": f, "x": p[0], "y": p[1], "tags": [], "hidden": True}
            return key[p]
        for a, b in segs:
            on = [p for p in pts if abs(math.dist(a, p) + math.dist(p, b) - math.dist(a, b)) < 1.0]
            on.sort(key=lambda p: math.dist(a, p))
            for p, q in zip(on, on[1:]):
                if p != q: add_edge(cid(p), cid(q), math.dist(p, q) / PX_PER_M)
        for r in rooms[f]:
            rid, name, x, y = r[:4]
            nid = f"F{f}_{rid}"
            nodes[nid] = {"name": name, "floor": f, "x": x, "y": y, "tags": tags_for(name, r[4] if len(r) > 4 else ""), "hidden": False}
        for r in rooms[f]:
            rid, x, y = r[0], r[2], r[3]
            if rid in VIA.get(f, {}):
                ids = [q[0] for q in rooms[f]]
                if VIA[f][rid] not in ids: continue          # the room it hangs off was closed by an admin
                o = rooms[f][ids.index(VIA[f][rid])]
                add_edge(f"F{f}_{rid}", f"F{f}_{o[0]}", math.dist((x, y), (o[2], o[3])) / PX_PER_M + 1)
            else:
                p = proj[rid]
                add_edge(f"F{f}_{rid}", cid(p), math.dist((x, y), p) / PX_PER_M + 1, "door")
        # auditorium hub on ground floor links the west-wing rooms to the N corridor
    # vertical links
    for f in range(5):
        for nm, kind, c in [("stairW","stairs",STAIR_COST),("stairE","stairs",STAIR_COST),("stairC","stairs",STAIR_COST),("liftC","lift",LIFT_COST)]:
            add_edge(f"F{f}_{nm}", f"F{f+1}_{nm}", c, kind)
    return {"meta": {"px_per_m": PX_PER_M, "floors": 6, "size": [1310, 926], "crop": [70, 95, 1200, 525]},
            "nodes": nodes, "edges": edges}

if __name__ == "__main__":
    import os
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    ov = json.load(open("data/overrides.json", encoding="utf-8")) if os.path.exists("data/overrides.json") else {}
    g = build(ov)
    json.dump(g, open("data/graph.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(g["nodes"]), "nodes,", len(g["edges"]), "edges")
