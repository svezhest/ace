import sys, json, importlib.util, pathlib
sys.path.insert(0,'.')
from applog import *
L='/Users/user/Projects/nrhsi/runs/full_1112/app_r4/logs'
def load(tag):
    p=pathlib.Path('src')/tag
    spec=importlib.util.spec_from_file_location('h'+tag, p/'harness.py')
    sys.path.insert(0,str(p)); [sys.modules.pop(m,None) for m in ['bridge','hooks','hook_types']]
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); sys.path.pop(0); return m
g=load('04_gw1_s1'); r=load('04_rn1_s1')
from collections import namedtuple
Step=namedtuple('Step','code output')
for run,res in results(L).items():
    ev=events(L,run)
    steps=[]; recent=[]; g_fire=[]; r_fire=[]; ex=0
    for i,e in enumerate(ev,1):
        if e['event']=='model':
            content=e['message']['content'] or ''
            code=extract_code(content)
            # point where new checks would be applied (after old checks pass) — approximate:
            prev_same = steps and code==steps[-1].code
            if not prev_same:
                if not g._is_new_step(recent, code, g.output_text(content)): g_fire.append(i)
                # rn1 check happens after _is_new_step (orig) passes
                if r._is_new_step(recent, code, r.output_text(content)) and r._is_repeating_sequence([r_step for r_step in steps]): r_fire.append(i)
            pend=(code,i)
        elif e['event']=='harness' and ('same code' in e['message']['content'] or 'repeating the same step' in e['message']['content']):
            steps.append(Step(None,None))
        elif e['event']=='env' and e['message']['role']=='user' and e['message']['content'].startswith('Output:'):
            o=e['message']['content'][len("Output:\n```\n"):]
            o=o[:-len("```\n\n")] if o.endswith("```\n\n") else o
            # harness strips: output_message adds '\n' if missing
            steps.append(Step(pend[0],o)); recent.append((pend[0],o)); recent=recent[-10:]
    # orig _is_new_step fired?
    print(f"run {run:2d} {res['reason']:12s} gw1-new-branch-or-any fires at lines {g_fire[:5]}  rn1 fires at lines {r_fire[:6]} (n={len(r_fire)})")
