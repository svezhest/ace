import json, sys, importlib.util, pathlib
S = pathlib.Path(sys.argv[1]); LOGS = pathlib.Path(sys.argv[2])
sys.path.insert(0, str(S/'src'/'00_gw1_s1'))
from hook_types import Step

def load(tag):
    p = S/'src'/tag
    sys.path[0] = str(p)
    for m in ['bridge','hooks','hook_types','harness']: sys.modules.pop(m, None)
    spec = importlib.util.spec_from_file_location('h_'+tag, p/'harness.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def steps_of(run):
    ev = [json.loads(l) for l in open(LOGS/f'run_{run}.jsonl')]
    steps = []; action=None
    for e in ev:
        if e['event']=='model':
            tc = e['message'].get('tool_calls')
            try: action = list(json.loads(tc[0]['function']['arguments']).values())[0] if tc else ''
            except Exception: action=''
        if e['event']=='env' and e['message'].get('role')=='tool' and action is not None:
            obs = e['message']['content'].partition(' AVAILABLE ACTIONS: ')[0]
            steps.append((action or '', obs)); action=None
    return [Step(a,o) for a,o in steps]

res = {json.loads(l)['run']: json.loads(l) for l in open(LOGS/'results.jsonl')}
mods = {t: load(t) for t in ['00_gw1_s1','00_gw2_s1','00_gw3_s1','00_rn1_s1','00_rn2_s1']}
def fire(t, pre):
    m = mods[t]
    if t=='00_gw1_s1': return m.stalled(pre)
    if t=='00_gw2_s1':
        return m.stalled(pre, {s.action for s in pre if s.action})
    if t=='00_gw3_s1':
        return m.stalled(pre, {s.action for s in pre if s.action}, [s.observation for s in pre])
    return m.stalled(pre) or m.in_cycle(pre)
for run in sorted(res):
    st = steps_of(run)
    row = [f"run {run:2d} {res[run]['reason']:15s} n={len(st):2d}"]
    for t in mods:
        k = next((k for k in range(len(st)+1) if fire(t, st[:k])), None)
        row.append(f"{t[:6]}:{'-' if k is None else k}")
    print('  '.join(row))
