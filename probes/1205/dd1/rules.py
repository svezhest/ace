"""DD1: простые правила дедупа против группировки глазами. python3 rules.py VIEW_DIR OUT_DIR PREFIX GROUPS.json [emb.json]
Сходства: desc_difflib, desc_tfidf — по описаниям драфтера; ev_tfidf — по тексту событий лога вокруг названного
события (E-2..E+2, без промпта); [emb — косинус эмбеддингов описаний, если дан файл]."""
import json, sys, re, math, difflib, itertools, collections
VIEW, OUT, PRE, GR = sys.argv[1:5]
EMB = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else None
groups = json.load(open(GR))["groups"]; lab = {}
for g, ts in groups.items():
    for t in ts:
        r, i = t.rstrip('?').split('#'); lab[(int(r), int(i))] = g
runs = sorted({r for r, _ in lab}); F = []; logs = {}
for r in runs:
    logs[r] = [json.loads(l) for l in open(f'{VIEW}/logs/run_{r}.jsonl')]
    p = max(i + 1 for i, e in enumerate(logs[r]) if e['event'] == 'prompt')
    for i, x in enumerate(json.load(open(f'{OUT}/{PRE}{r}.findings.json'))['findings'], 1):
        F.append({"run": r, "i": i, "event": x['event'], "desc": x['description'], "g": lab[(r, i)], "prompt": x['event'] <= p, "p": p})
def ev_text(f):
    L = logs[f['run']]; out = []
    for n in range(max(f['p'] + 1, f['event'] - 2), min(len(L), f['event'] + 2) + 1):
        e = L[n - 1]; m = e.get('code') or e.get('message') or ''; m = json.dumps(m, ensure_ascii=False) if not isinstance(m, str) else m; out.append(m[:1500] if e['event'] != 'prompt' else '')
    return ' '.join(out)
tok = lambda s: re.findall(r'[a-z_]{3,}', s.lower())
def tfidf(texts):
    docs = [collections.Counter(tok(t)) for t in texts]; df = collections.Counter(w for d in docs for w in d)
    N = len(docs); V = []
    for d in docs:
        v = {w: (1 + math.log(c)) * math.log(N / df[w]) for w, c in d.items() if df[w] < N}
        n = math.sqrt(sum(x * x for x in v.values())) or 1; V.append({w: x / n for w, x in v.items()})
    return V
cos = lambda a, b: sum(x * b.get(w, 0) for w, x in a.items())
TD = tfidf([f['desc'] for f in F]); TE = tfidf([ev_text(f) for f in F])
S = {"desc_difflib": lambda a, b: difflib.SequenceMatcher(None, F[a]['desc'], F[b]['desc']).ratio(),
     "desc_tfidf": lambda a, b: cos(TD[a], TD[b]), "ev_tfidf": lambda a, b: cos(TE[a], TE[b])}
if EMB:
    E = [EMB[f"{f['run']}#{f['i']}"] for f in F]
    S["desc_emb"] = lambda a, b: sum(x * y for x, y in zip(E[a], E[b]))
def auc(pos, neg):
    if not pos or not neg: return float('nan')
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg]); rk = 0; i = 0; n = len(allv)
    while i < n:
        j = i
        while j < n and allv[j][0] == allv[i][0]: j += 1
        rk += sum(c for _, c in allv[i:j]) * ((i + j + 1) / 2); i = j
    return (rk - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))
def best(pos, neg):
    bestf = (0, 0, 0, 0)
    for t in sorted(set(pos)):
        tp = sum(v >= t for v in pos); fp = sum(v >= t for v in neg); pr = tp / (tp + fp); rc = tp / len(pos); f1 = 2 * pr * rc / (pr + rc)
        if f1 > bestf[0]: bestf = (f1, t, pr, rc)
    return bestf
def p_at(pos, neg, prec=0.9):
    r = 0
    for t in sorted(set(pos)):
        tp = sum(v >= t for v in pos); fp = sum(v >= t for v in neg)
        if tp / (tp + fp) >= prec: r = max(r, tp / len(pos))
    return r
idx = range(len(F)); pairs = list(itertools.combinations(idx, 2))
within = [(a, b) for a, b in pairs if F[a]['run'] == F[b]['run']]; cross = [(a, b) for a, b in pairs if F[a]['run'] != F[b]['run']]
same = lambda a, b: F[a]['g'] == F[b]['g']
print(f"находок {len(F)}, групп {len(set(f['g'] for f in F))}; пар внутри сессии {len(within)} (одна группа: {sum(same(a,b) for a,b in within)}); между сессиями {len(cross)} (одна группа: {sum(same(a,b) for a,b in cross)})")
print("\n# Внутри сессии: правила")
for name, rule in (("текст ≥0,9", lambda a, b: S['desc_difflib'](a, b) >= 0.9), ("то же событие", lambda a, b: F[a]['event'] == F[b]['event']),
                   ("событие ±2", lambda a, b: abs(F[a]['event'] - F[b]['event']) <= 2), ("событие ±5", lambda a, b: abs(F[a]['event'] - F[b]['event']) <= 5)):
    hit = [(a, b) for a, b in within if rule(a, b)]; ok = sum(same(a, b) for a, b in hit); tot = sum(same(a, b) for a, b in within)
    bad = [f"{F[a]['run']}#{F[a]['i']}~#{F[b]['i']}" for a, b in hit if not same(a, b)]
    print(f"  {name:<14} сработало на {len(hit):>3} парах, верно {ok:>3} (из {tot} пар одной группы); ложные склейки: {' '.join(bad) or '—'}")
for scope, P in (("Внутри сессии", within), ("Между сессиями", cross), ("Между сессиями, без находок про промпт", [(a, b) for a, b in cross if not F[a]['prompt'] and not F[b]['prompt']])):
    print(f"\n# {scope}: сходство (AUC; лучшая F1 при пороге: точность/полнота; полнота при точности ≥0,9)")
    for k, s in S.items():
        pos = [s(a, b) for a, b in P if same(a, b)]; neg = [s(a, b) for a, b in P if not same(a, b)]
        f1, t, pr, rc = best(pos, neg)
        print(f"  {k:<13} AUC {auc(pos,neg):.2f} | F1 {f1:.2f} при {t:.2f}: {pr:.2f}/{rc:.2f} | полнота при точности 0,9: {p_at(pos,neg):.2f}  (пар: {len(pos)} / {len(neg)})")
pr = [f for f in F if f['prompt']]
print(f"\n# Событие из промпта: находок {len(pr)}; группы: {dict(collections.Counter(f['g'].split(' ')[0] for f in pr))}")
print("# По группам (между сессиями): среднее сходство пар одной группы — desc_tfidf / ev_tfidf")
for g in groups:
    P = [(a, b) for a, b in cross if F[a]['g'] == g and F[b]['g'] == g]
    if P: print(f"  {g.split(' ')[0]:<10} пар {len(P):>3}: {sum(S['desc_tfidf'](a,b) for a,b in P)/len(P):.2f} / {sum(S['ev_tfidf'](a,b) for a,b in P)/len(P):.2f}")
allc = [S['desc_tfidf'](a, b) for a, b in cross if not same(a, b)]; alle = [S['ev_tfidf'](a, b) for a, b in cross if not same(a, b)]
print(f"  (пары разных групп: {sum(allc)/len(allc):.2f} / {sum(alle)/len(alle):.2f})")
