"""EM1: насколько близость описаний разделяет пары «одна группа глазами» / «разные» — по эмбеддингам и TF-IDF.
python3 em1_score.py   (из корня репозитория)"""
import json, glob, re, math, collections, itertools, os
D = 'runs/dd1_1204'; E = 'runs/em1_1205'
VIEWS = {"ar1": ("d_ar1_", "probes/1205/dd1/groups_ar1.json"), "an4": ("d_an4_", "probes/1205/dd1/groups_an4.json")}
def lab(p):
    L = {}
    for g, ts in json.load(open(p))["groups"].items():
        for t in ts: L[t.rstrip('?')] = g.split(' ')[0]
    return L
tok = lambda s: re.findall(r'[a-z_]{3,}', s.lower())
def tfidf(T):
    docs = [collections.Counter(tok(t)) for t in T]; df = collections.Counter(w for d in docs for w in d); N = len(docs); V = []
    for d in docs:
        v = {w: (1 + math.log(c)) * math.log(N / df[w]) for w, c in d.items() if df[w] < N}
        n = math.sqrt(sum(x * x for x in v.values())) or 1; V.append({w: x / n for w, x in v.items()})
    return lambda a, b: sum(x * V[b].get(w, 0) for w, x in V[a].items())
def auc(pos, neg):
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg]); r = 0; i = 0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]: j += 1
        r += sum(x[1] for x in allv[i:j]) * (i + j + 1) / 2; i = j
    return (r - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))
def best(pos, neg):                      # порог, где точность ближе всего к полноте
    b = None
    for th in sorted(set(pos)):
        tp = sum(v >= th for v in pos); fp = sum(v >= th for v in neg); p = tp / (tp + fp); r = tp / len(pos)
        if b is None or abs(p - r) < b[0]: b = (abs(p - r), th, p, r)
    return b[1:]
def clusters(sim, N, th):
    C = [[i] for i in range(N)]
    while True:
        bb = (th, None)
        for a in range(len(C)):
            for b in range(a + 1, len(C)):
                s = sum(sim(i, j) for i in C[a] for j in C[b]) / (len(C[a]) * len(C[b]))
                if s >= bb[0]: bb = (s, (a, b))
        if bb[1] is None: return C
        a, b = bb[1]; C[a] += C[b]; del C[b]
def pr(C, L):
    g = {i: k for k, c in enumerate(C) for i in c}; P = list(itertools.combinations(range(len(L)), 2))
    pred = sum(g[a] == g[b] for a, b in P); true = sum(L[a] == L[b] for a, b in P); both = sum(g[a] == g[b] and L[a] == L[b] for a, b in P)
    return both / max(1, pred), both / max(1, true), sum(len({L[i] for i in c}) > 1 for c in C)
for view, (pre, gp) in VIEWS.items():
    ref = lab(gp); K, T, R = [], [], []
    for f in sorted(glob.glob(f"{D}/out/{pre}*.findings.json")):
        d = json.load(open(f))
        for i, x in enumerate(d["findings"], 1): K.append(f"{d['run']}#{i}"); T.append(x["description"]); R.append(d['run'])
    L = [ref[k] for k in K]; N = len(K); t = tfidf(T); sims = {"TF-IDF": t}
    for f in [f"{D}/emb_{view}_mpnet.json"] + sorted(glob.glob(f"{E}/emb_{view}_*.json")):
        if not os.path.exists(f): continue
        e = json.load(open(f)); M = [e[k] for k in K]
        sims[f.split(f'emb_{view}_')[1][:-5]] = (lambda M: lambda a, b: sum(x * y for x, y in zip(M[a], M[b])))(M)
    print(f"== {view}: находок {N}, групп глазами {len(set(L))}; пар одной группы {sum(L[a]==L[b] for a,b in itertools.combinations(range(N),2))} из {N*(N-1)//2}")
    for name, s in sims.items():
        cache = {}; sim = lambda a, b, s=s, cache=cache: cache.setdefault((min(a, b), max(a, b)), s(min(a, b), max(a, b)))
        for scope in ("все пары", "между прогонами"):
            P = [(a, b) for a, b in itertools.combinations(range(N), 2) if scope == "все пары" or R[a] != R[b]]
            pos = [sim(a, b) for a, b in P if L[a] == L[b]]; neg = [sim(a, b) for a, b in P if L[a] != L[b]]
            th, p, r = best(pos, neg); line = f"  {name:<14} {scope:<16} AUC {auc(pos, neg):.2f}; порог {th:.2f}: точность {p:.2f}, полнота {r:.2f}"
            if scope == "все пары":
                bc = max(((pr(clusters(sim, N, x / 100), L), x / 100) for x in range(10, 96, 5)), key=lambda z: min(z[0][0], z[0][1]))
                line += f" | кучки (среднее сцепление), лучший порог {bc[1]:.2f}: точность {bc[0][0]:.2f}, полнота {bc[0][1]:.2f}, смешанных {bc[0][2]}"
            print(line)
