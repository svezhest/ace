"""DD1: как выглядела бы склейка на узле графа — три случайных драфтера (прогона) из 15, TF-IDF только по их находкам.
python3 triples.py OUT_DIR PREFIX GROUPS.json"""
import json, sys, re, math, collections, glob, random, statistics as st
OUT, PRE, GR = sys.argv[1:4]
groups = json.load(open(GR))["groups"]; lab = {}
for g, ts in groups.items():
    for t in ts: lab[t.rstrip('?')] = g.split(' ')[0]
BY = {}
for f in glob.glob(f"{OUT}/{PRE}*.findings.json"):
    d = json.load(open(f)); BY[d['run']] = [(f"{d['run']}#{i}", x["description"]) for i, x in enumerate(d["findings"], 1)]
tok = lambda s: re.findall(r'[a-z_]{3,}', s.lower())
def clusters(T, th, dfg=None, Ng=None):
    docs = [collections.Counter(tok(t)) for t in T]; df = dfg or collections.Counter(w for d in docs for w in d); N = Ng or len(docs); V = []
    for d in docs:
        v = {w: (1 + math.log(c)) * math.log(N / df[w]) for w, c in d.items() if 0 < df[w] < N}
        n = math.sqrt(sum(x * x for x in v.values())) or 1; V.append({w: x / n for w, x in v.items()})
    sim = [[sum(x * V[b].get(w, 0) for w, x in V[a].items()) for b in range(len(T))] for a in range(len(T))]
    C = [[i] for i in range(len(T))]
    while True:
        best = (th, None)
        for a in range(len(C)):
            for b in range(a + 1, len(C)):
                s = sum(sim[i][j] for i in C[a] for j in C[b]) / (len(C[a]) * len(C[b]))
                if s >= best[0]: best = (s, (a, b))
        if best[1] is None: return C
        a, b = best[1]; C[a] += C[b]; del C[b]
allT = [t for r in BY for _, t in BY[r]]; dfg = collections.Counter(w for t in allT for w in set(tok(t)))
rnd = random.Random(1); R = collections.defaultdict(list)
for _ in range(200):
    tr = rnd.sample(sorted(BY), 3); K = [k for r in tr for k, _ in BY[r]]; T = [t for r in tr for _, t in BY[r]]
    R['находок'].append(len(K)); R['групп глазами'].append(len({lab[k] for k in K}))
    for name, kw in (("местный словарь", {}), ("словарь всего узла", {"dfg": dfg, "Ng": len(allT)})):
        for th in (0.15, 0.25):
            C = clusters(T, th, **kw); R[f'кучек, {name}, порог {th}'].append(len(C))
            R[f'  из них смешанных'+f' ({name}, {th})'].append(sum(len({lab[K[i]] for i in c}) > 1 for c in C))
for k, v in R.items(): print(f"{k:<52} среднее {st.mean(v):5.1f}  (от {min(v)} до {max(v)})")
