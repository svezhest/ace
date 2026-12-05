"""DD1: что дала бы склейка по сходству описаний (TF-IDF, среднее сцепление) против группировки глазами.
python3 cluster.py OUT_DIR PREFIX GROUPS.json"""
import json, sys, re, math, collections, glob
OUT, PRE, GR = sys.argv[1:4]
groups = json.load(open(GR))["groups"]; lab = {}
for g, ts in groups.items():
    for t in ts: lab[t.rstrip('?')] = g.split(' ')[0]
K, T = [], []
for f in glob.glob(f"{OUT}/{PRE}*.findings.json"):
    d = json.load(open(f))
    for i, x in enumerate(d["findings"], 1): K.append(f"{d['run']}#{i}"); T.append(x["description"])
tok = lambda s: re.findall(r'[a-z_]{3,}', s.lower())
docs = [collections.Counter(tok(t)) for t in T]; df = collections.Counter(w for d in docs for w in d); N = len(docs); V = []
for d in docs:
    v = {w: (1 + math.log(c)) * math.log(N / df[w]) for w, c in d.items() if df[w] < N}
    n = math.sqrt(sum(x * x for x in v.values())) or 1; V.append({w: x / n for w, x in v.items()})
sim = [[sum(x * V[b].get(w, 0) for w, x in V[a].items()) for b in range(N)] for a in range(N)]
def cluster(th):
    C = [[i] for i in range(N)]
    while True:
        best = (th, None)
        for a in range(len(C)):
            for b in range(a + 1, len(C)):
                s = sum(sim[i][j] for i in C[a] for j in C[b]) / (len(C[a]) * len(C[b]))
                if s >= best[0]: best = (s, (a, b))
        if best[1] is None: return C
        a, b = best[1]; C[a] += C[b]; del C[b]
ng = len(set(lab.values()))
print(f"находок {N}, групп глазами {ng}")
for th in (0.30, 0.20, 0.15, 0.12, 0.10, 0.08):
    C = cluster(th); mixed = [c for c in C if len({lab[K[i]] for i in c}) > 1]
    split = sum(1 for g in set(lab.values()) if len({ci for ci, c in enumerate(C) for i in c if lab[K[i]] == g}) > 1)
    pure_big = [c for c in C if len(c) > 1 and len({lab[K[i]] for i in c}) == 1]
    print(f"порог {th:.2f}: кучек {len(C):>2} (из них одиночных {sum(len(c)==1 for c in C)}); смешанных {len(mixed)}; групп, разбитых на несколько кучек: {split}")
    if th in (0.15, 0.10):
        for c in sorted(C, key=len, reverse=True):
            if len(c) > 1: print("     ", len(c), dict(collections.Counter(lab[K[i]] for i in c)))
