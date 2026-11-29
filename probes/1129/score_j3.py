"""J3 шаг 0: согласие двух seed RV2 9B по группам сличителя против разметки J1."""
import json, glob, collections
D = 'probes/1129/'
key = json.load(open(D + 'j3/j3_key.json'))
cl = {}
for f in sorted(glob.glob(D + 'j3/j3_out_*.json')):
    cl.update(json.load(open(f)))
A, B = {}, {}
for f in glob.glob(D + 'j1_labels/*_A.jsonl'):
    for l in open(f): r = json.loads(l); A[r['id']] = r['label']
for f in glob.glob(D + 'j1_labels/*_B.jsonl'):
    for l in open(f): r = json.loads(l); B[r['id']] = r['label']
good = {'true', 'incomplete', 'neutral'}
seed = lambda fid: key[fid].split('_')[2]
agreed = {}
seen = set()
for g, cs in cl.items():
    for c in cs:
        seeds = {seed(i) for i in c['ids']}
        for i in c['ids']:
            assert i not in seen; seen.add(i)
            agreed[i] = len(seeds) > 1
assert seen == set(key), (len(seen), len(key))
c = collections.Counter()
for fid, ag in agreed.items():
    i = key[fid]; a, b = A[i], B[i]
    if (a in good) != (b in good):
        c[(ag, 'disagree')] += 1; continue
    c[(ag, 'good' if a in good else 'bad')] += 1
    lab = a if a == b else a + '/' + b
    c[(ag, 'L:' + lab)] += 1
for ag in (True, False):
    g, b = c[(ag, 'good')], c[(ag, 'bad')]
    print('agreed' if ag else 'single', 'n', sum(v for (x, k), v in c.items() if x == ag and not k.startswith('L:')),
          'good', g, 'bad', b, f'bad share {b/(g+b):.0%}')
    print('  ', sorted(((k[2:], v) for (x, k), v in c.items() if x == ag and k.startswith('L:')), key=lambda t: -t[1]))
