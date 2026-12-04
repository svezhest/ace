import glob, os, hashlib, json
def tree_hash(d):
    h = hashlib.sha256()
    for p in sorted(glob.glob(f"{d}/**/*", recursive=True)):
        if os.path.isfile(p) and "__pycache__" not in p:
            h.update(os.path.relpath(p, d).encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()[:16]
R='/Users/user/Projects/nrhsi/runs/'
tags={'gw1_1203':'00_gw1 00_gw2 00_gw3 03_gw1 04_gw1 05_gw1 09_gw1 14_gw1 14_gw2 t4_gw1','rn1_1203':'00_rn1 00_rn2 01_rn1 01_rn2 04_rn1 05_rn1 09_rn1 14_rn1 t4_rn1'}
for st,ts in tags.items():
    for t in ts.split():
        t+='_s1'
        ev=[json.loads(l) for l in open(f'{R}{st}/logs/{t}.jsonl')]
        end=ev[-1]; s=end['stats']
        rv=[e for e in ev if e.get('type')=='review']
        last=rv[-1]['parts'][0]['verdict'] if rv else None
        print(t, 'final', tree_hash(f'{R}{st}/work/{t}/src'), 'reviewed', s.get('reviewed_hash'), 'review_ok', s.get('review_ok'), 'last', last, 'nrev', len(rv), 'end', end['reason'][:50])
