import sys; sys.path.insert(0,'.')
from applog import *
L='/Users/user/Projects/nrhsi/runs/full_1112/app_r1/logs'
for r,res in results(L).items():
    st=steps(L,r)
    rn1=[]; rn2=[]
    first_seen={}
    for k,(code,o,line) in enumerate(st):
        prev=[c for c,_,_ in st[:k]]
        if prev and code==prev[-1]: continue
        if code in prev: rn1.append((k+1,line))
        if code in first_seen:
            new_since=[c for c,_,_ in st[first_seen[code]+1:k]]
            if not new_since: rn2.append((k+1,line))
        first_seen.setdefault(code,k)
    print(f"run {r:2d} {res['reason']:12s} n={len(st):2d} rn1 first blocks(step,line)={rn1[:4]} total={len(rn1)}  rn2={rn2}")
