import sys, json, pathlib
sys.argv=[sys.argv[0]]+sys.argv[1:]
exec(open(pathlib.Path(__file__).parent/'check00.py').read().split('res = ')[0])
for run,a,b in [(1,12,25),(14,8,20),(24,0,7),(6,0,12)]:
    st=steps_of(run); print('== run',run)
    for i,s in enumerate(st[a:b],a+1): print(i, s.action,'|',s.observation[:70])
