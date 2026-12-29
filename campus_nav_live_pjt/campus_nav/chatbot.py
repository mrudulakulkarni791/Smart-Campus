"""
Retrieval chatbot (no GPU, no API key). "Training" = fitting TF-IDF on:
  1. data/faq.json            - hand-written Q&A in English / Hindi / Marathi
  2. auto-generated aliases   - every room name (English + Devanagari spellings) from graph.json
  3. room numbers             - "101", "210", "301b" ... matched directly
"""
import json, re, os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from lang import dev_variants, to_dev, FLOOR_AT

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# phrases that carry no information about WHICH place is meant
STOP = [
 "where is the", "where is", "where s", "where are the", "where are", "show me the", "show me", "take me to the", "take me to",
 "navigate to the", "navigate to", "how to reach the", "how to reach", "how do i get to the", "how do i get to", "directions to",
 "route to", "way to the", "way to", "i want to go to", "i want to go", "find the", "find", "please", "the",
 "कहाँ है", "कहां है", "कहाँ पर है", "कहाँ", "कहां", "का रास्ता", "की रास्ता", "रास्ता बताओ", "रास्ता बताइए", "जाना है", "ले चलो",
 "मुझे", "बताइए", "बताओ", "कृपया", "दिखाओ", "को",
 "कुठे आहे", "कुठे", "चा रस्ता", "ची रस्ता", "रस्ता सांगा", "रस्ता दाखवा", "जायचे आहे", "घेऊन चला", "मला", "सांगा", "दाखवा", "कृपया", "ला",
]
STOP.sort(key=len, reverse=True)

# function words: ignored when checking that a low-confidence match shares a real content word with the question
GENERIC = set("""where is are the a an room no number to do does did i my me we you how what when which who can could please get go find show take navigate reach way
 route directions near nearest of in on at for and or it this that there want need like tell about pls will be have has today now kahan hai ka ki ke
 mujhe jana कहाँ कहां है हैं का की के में पर को से मुझे जाना चाहिए बताओ बताइए रास्ता मिलेगा करें कैसे क्या कुठे आहे आहेत चा ची चे मला जायचे सांगा रस्ता
 मिळेल कसे काय कोणत्या कोणता""".split())


def content(n):
    return [t for t in n.split() if t not in GENERIC and len(t) > 1]


def shares_word(qtokens, text):
    tt = text.split()
    return any(a == b or (len(a) >= 4 and len(b) >= 4 and a[:4] == b[:4]) for a in qtokens for b in tt)


def norm(t):
    t = t.lower().translate(DIGITS)
    t = re.sub(r"[.,!?;:\"'()\[\]{}|/\\\-+]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def strip_stop(t):
    t = " " + t + " "
    for s in STOP:
        t = t.replace(" " + s + " ", " ")
    return re.sub(r"\s+", " ", t).strip() or t.strip()


class Bot:
    def __init__(self, campus, faq_path="data/faq.json", info_path="data/college_info.json"):
        self.campus = campus
        self.faq = json.load(open(faq_path, encoding="utf-8"))
        self.info = json.load(open(info_path, encoding="utf-8")) if os.path.exists(info_path) else {}
        # --- FAQ index
        qs, self.faq_idx = [], []
        for i, item in enumerate(self.faq):
            for lg in ("en", "hi", "mr"):
                for q in item["q"].get(lg, []):
                    qs.append(norm(q)); self.faq_idx.append(i)
        self.faq_text = [" ".join(q for q, i in zip(qs, self.faq_idx) if i == k) for k in range(len(self.faq))]
        self.fvec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.fmat = self.fvec.fit_transform(qs)
        # --- room alias index
        al, self.alias_node, self.number = [], [], {}
        for nid, r in campus.rooms.items():
            if any(t in r["tags"] for t in ("gate",)):
                pass
            names = {norm(r["name"]), norm(re.sub(r"\(.*?\)", "", r["name"]))}   # with and without "(112+113)"
            for lg in ("hi", "mr"):
                names.update(norm(v) for v in dev_variants(r["name"], lg))
                names.update(norm(v) for v in dev_variants(re.sub(r"\(.*?\)", "", r["name"]), lg))
            for n in names:
                al.append(n); self.alias_node.append(nid)
            rid = nid.split("_", 1)[1].lower()
            if re.fullmatch(r"\d{3}[a-z]?", rid):
                self.number.setdefault(rid, []).append(nid)
        self.rvec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.rmat = self.rvec.fit_transform(al)
        self.al = al

    # ------------------------------------------------------------------
    def _fill(self, text, lang):
        def sub(m):
            v = self.info.get(m.group(1))
            if v: return v if isinstance(v, str) else v.get(lang, v.get("en", ""))
            return {"en": "not available yet - please ask at the reception (ground floor)",
                    "hi": "अभी उपलब्ध नहीं है - कृपया रिसेप्शन (भूतल) पर पूछें",
                    "mr": "अजून उपलब्ध नाही - कृपया रिसेप्शन (तळमजला) येथे विचारा"}[lang]
        return re.sub(r"\{(\w+)\}", sub, text)

    def _room_match(self, core):
        sims = cosine_similarity(self.rvec.transform([core]), self.rmat)[0]
        best, self._alias_of = {}, {}
        for i, s in enumerate(sims):
            n = self.alias_node[i]
            if s > best.get(n, 0): best[n] = s; self._alias_of[n] = self.al[i]
        ranked = sorted(best.items(), key=lambda kv: -kv[1])[:8]
        return ranked

    def reply(self, text, lang="en"):
        n = norm(text)
        if not n:
            return self._fallback(lang)
        # 1. explicit room number
        for m in re.findall(r"\b\d{3}[a-z]?\b", n):
            if m in self.number:
                return {"intent": "room_number", "score": 1.0, "candidates": self.number[m]}
            pref = [x for k, v in self.number.items() if k.startswith(m[:3]) for x in v]
            if pref and re.fullmatch(r"\d{3}", m):
                return {"intent": "room_number", "score": 0.95, "candidates": pref}
        # 2. FAQ vs room name
        fs_all = cosine_similarity(self.fvec.transform([n]), self.fmat)[0]
        fi = int(fs_all.argmax()); fs = float(fs_all[fi])
        faq = self.faq[self.faq_idx[fi]]
        core = strip_stop(n)
        ranked = self._room_match(core)
        rs = float(ranked[0][1]) if ranked else 0.0
        if fs >= 0.72 and fs >= rs - 0.02:
            return self._faq(faq, lang, fs)
        qt = content(core)
        if rs >= 0.5 and not (rs < 0.75 and ranked and qt and not shares_word(qt, self._alias_of[ranked[0][0]])):
            top_name = self.campus.rooms[ranked[0][0]]["name"].lower()
            base = lambda k: self.campus.rooms[k]["name"].lower().split("(")[0].strip()
            same = [k for k, s in ranked if s >= rs - 0.15 and base(k) == top_name.split("(")[0].strip()]
            others = [(k, s) for k, s in ranked if k not in same and s >= rs - 0.08]
            if others and rs < 0.8:
                sug = [{"id": ranked[0][0]}] + [{"id": k} for k, _ in others[:2]]
                return {"intent": "ambiguous", "score": rs, "candidates": same or [ranked[0][0]], "suggestions": sug}
            return {"intent": "room_name", "score": rs, "candidates": same or [ranked[0][0]]}
        if fs >= 0.4 and shares_word(content(n), self.faq_text[self.faq_idx[fi]]):
            return self._faq(faq, lang, fs)
        return self._fallback(lang, ranked[:3] if rs >= 0.3 else [])

    def _faq(self, item, lang, score):
        return {"intent": "faq:" + item["id"], "score": score, "answer": self._fill(item["a"][lang], lang), "goto": item.get("goto")}

    def _fallback(self, lang, ranked=()):
        msg = {"en": "Sorry, I didn't understand that. Try asking e.g. \"Where is the library?\", \"Take me to room 210\" or \"nearest toilet\".",
               "hi": "क्षमा करें, मैं समझ नहीं पाया। जैसे पूछें: \"लाइब्रेरी कहाँ है?\", \"रूम 210 जाना है\" या \"सबसे पास का टॉयलेट\"।",
               "mr": "क्षमस्व, मला समजले नाही. असे विचारा: \"लायब्ररी कुठे आहे?\", \"रूम 210 ला जायचे आहे\" किंवा \"जवळचे टॉयलेट\"."}[lang]
        return {"intent": "fallback", "score": 0.0, "answer": msg, "goto": None,
                "suggestions": [{"id": k} for k, _ in ranked]}
