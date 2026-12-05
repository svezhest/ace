"""CL1: счёт группировок 9B против группировок глазами (по парам) и рядом — TF-IDF на том же входе.
python3 cl1_score.py [-v]"""
import json, glob, sys, re, math, collections, itertools, statistics as st
H = 'runs/cl1_1205'; V = '-v' in sys.argv
def lab(p):
    L = {}
    for g, ts in json.load(open(p))["groups"].items():
        for t in ts: L[t.rstrip('?')] = g.split(' ')[0]
    return L
REF = {"ar1": {"я": lab('probes/1205/dd1/groups_ar1.json'), "Opus": lab('probes/1205/dd1/groups_ar1_opus.json')}, "an4": {"я": lab('probes/1205/dd1/groups_an4.json')}}
tok = lambda s: re.findall(r'[a-z_]{3,}', s.lower())
def tfidf_clusters(T, th):
    docs = [collections.Counter(tok(t)) for t in T]; df = collections.Counter(w for d in docs for w in d); N = len(docs); Vv = []
    for d in docs:
        v = {w: (1 + math.log(c)) * math.log(N / df[w]) for w, c in d.items() if df[w] < N}
        n = math.sqrt(sum(x * x for x in v.values())) or 1; Vv.append({w: x / n for w, x in v.items()})
    sim = [[sum(x * Vv[b].get(w, 0) for w, x in Vv[a].items()) for b in range(N)] for a in range(N)]; C = [[i] for i in range(N)]
    while True:
        best = (th, None)
        for a in range(len(C)):
            for b in range(a + 1, len(C)):
                s = sum(sim[i][j] for i in C[a] for j in C[b]) / (len(C[a]) * len(C[b]))
                if s >= best[0]: best = (s, (a, b))
        if best[1] is None: return C
        a, b = best[1]; C[a] += C[b]; del C[b]
def score(groups, ref):
    g = {k: i for i, ks in enumerate(groups) for k in ks}; K = sorted(g)
    P = list(itertools.combinations(K, 2)); pred = sum(g[a] == g[b] for a, b in P); true = sum(ref[a] == ref[b] for a, b in P); both = sum(g[a] == g[b] and ref[a] == ref[b] for a, b in P)
    mixed = sum(len({ref[k] for k in ks}) > 1 for ks in groups)
    return {"prec": both / pred if pred else 1.0, "rec": both / true if true else 1.0, "n": len(groups), "nref": len({ref[k] for k in K}), "mixed": mixed, "pred": pred, "true": true, "both": both}
rows = collections.defaultdict(list)
for f in sorted(glob.glob(f'{H}/out/*.groups.json')):
    tag = f.split('/')[-1][:-12]; o = json.load(open(f)); inp = json.load(open(f"{H}/in/{tag.rsplit('_s', 1)[0]}.json"))
    view = "an4" if tag.startswith('a') and not tag.startswith('all') else "ar1"; kind = ("все" if 'all' in tag else "тройки") + " " + view
    end = [json.loads(l) for l in open(f'{H}/logs/{tag}.jsonl')][-1]; stt = end['stats']
    G9 = [g['notes'] for g in o['groups']]; ids = [n['id'] for n in inp['notes']]; T = [n['description'] for n in inp['notes']]
    line = f"{tag:<9} находок {len(ids):>2} | 9B: {o['reason']}, ходов {stt['turns']}, отбивок {stt['rejected']}, {stt['model_sec']/60:.1f} мин"
    for rn, ref in REF[view].items():
        if not G9: continue
        s = score(G9, ref); rows[(kind, '9B', rn)].append(s); line += f" | против «{rn}»: групп {s['n']} (в ответе {s['nref']}), точность {s['prec']:.2f}, полнота {s['rec']:.2f}, смешанных {s['mixed']}"
        for th in (0.15, 0.25):
            C = [[ids[i] for i in c] for c in tfidf_clusters(T, th)]; rows[(kind, f'TF-IDF {th}', rn)].append(score(C, ref))
    print(line)
    if V and G9:
        ref = REF[view]["я"]
        for g in o['groups']: print(f"      {len(g['notes'])} {dict(collections.Counter(ref[k] for k in g['notes']))} — {g['failure'][:110]}")
print()
for (kind, m, rn), S in sorted(rows.items()):
    micro_p = sum(s['both'] for s in S) / max(1, sum(s['pred'] for s in S)); micro_r = sum(s['both'] for s in S) / max(1, sum(s['true'] for s in S))
    print(f"{kind:<11} {m:<12} против «{rn:<4}»: входов {len(S):>2}; точность {micro_p:.2f}, полнота {micro_r:.2f} (по всем парам); групп в среднем {st.mean(s['n'] for s in S):.1f} при {st.mean(s['nref'] for s in S):.1f} в ответе; смешанных в среднем {st.mean(s['mixed'] for s in S):.1f}")
