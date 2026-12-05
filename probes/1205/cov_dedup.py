"""Досчёт 05.12 (без стенда): дедуп «по покрытию» на готовых выходах ND1 и ND2. Находка (прогон r, событие e) покрыта
тикетом, если в его runs есть прогон r с числом в steps на расстоянии <= W от e. Вопрос: видит ли такое правило
тикеты об одном и том же, записанные разными сессиями фильтратора, и что оно склеило бы зря.
python3 probes/1205/cov_dedup.py  (из корня репозитория)"""
import json, glob
W = (0, 2, 5)
def load(home, node):
    notes = {n['id']: n for n in json.load(open(f'{home}/in/{node}.json'))['notes']}
    out = []
    for gi, g in enumerate(json.load(open(f'{home}/out/{node}_s1.groups.json'))['groups'], 1):
        lp = glob.glob(f'{home}/logs/*_nd_{node}_g{gi}.jsonl')
        res = None
        if lp:
            r = ([json.loads(l) for l in open(lp[0])][-1].get('reports') or [None])[-1]
            if r: res = ('reject', None) if 'reject' in r else ('ticket', r['runs'])
        out.append({"id": f"{node}_g{gi}", "notes": [notes[i] for i in g['notes']], "failure": g['failure'], "res": res})
    return out
def covered(n, runs, w):
    return any(x['run'] == n['run'] and any(abs(int(s) - n['event']) <= w for s in x['steps'] if str(s).lstrip('-').isdigit()) for x in runs)
for name, home, nodes in (("App r7 (ND1)", 'runs/nd1_1205', ('n1', 'n2')), ("ALF r3 (ND2)", 'runs/nd2_1205', ('a1', 'a2'))):
    G = [g for nd in nodes for g in load(home, nd)]
    seen = set(); G = [g for g in G if not (tuple(sorted(n['id'] for n in g['notes'])) in seen or seen.add(tuple(sorted(n['id'] for n in g['notes']))))]
    T = [g for g in G if g['res'] and g['res'][0] == 'ticket']
    print(f"== {name}: групп {len(G)}, тикетов {len(T)}, отказов {sum(1 for g in G if g['res'] and g['res'][0]=='reject')}, без лога {sum(1 for g in G if not g['res'])}")
    for t in T:
        print(f"  тикет {t['id']:<7} прогоны {[(x['run'], x['steps']) for x in t['res'][1]]} | {t['failure'][:60]}")
    for w in W:
        print(f"  -- W = {w}: находки чужих групп, покрытые тикетом")
        for t in T:
            for g in G:
                if g is t: continue
                hit = [n['id'] for n in g['notes'] if covered(n, t['res'][1], w)]
                if hit:
                    print(f"     тикет {t['id']:<7} покрывает {hit} из группы {g['id']} ({g['res'][0] if g['res'] else '—'}) | {g['failure'][:70]}")
