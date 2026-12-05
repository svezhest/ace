"""CL1, досчёт 05.12: пары находок отдельно внутри прогона и между прогонами (9B и TF-IDF 0,15).
python3 probes/1205/cl1_split.py  (из корня репозитория)"""
import json, glob, re, math, collections, itertools
H='runs/cl1_1205'
def lab(p):
    L={}
    for g,ts in json.load(open(p))["groups"].items():
        for t in ts: L[t.rstrip('?')]=g.split(' ')[0]
    return L
REF={"ar1":lab('probes/1205/dd1/groups_ar1.json'),"ar1o":lab('probes/1205/dd1/groups_ar1_opus.json'),"an4":lab('probes/1205/dd1/groups_an4.json')}
tok=lambda s: re.findall(r'[a-z_]{3,}', s.lower())
def tfidf(T,th):
    docs=[collections.Counter(tok(t)) for t in T]; df=collections.Counter(w for d in docs for w in d); N=len(docs); Vv=[]
    for d in docs:
        v={w:(1+math.log(c))*math.log(N/df[w]) for w,c in d.items() if df[w]<N}
        n=math.sqrt(sum(x*x for x in v.values())) or 1; Vv.append({w:x/n for w,x in v.items()})
    sim=[[sum(x*Vv[b].get(w,0) for w,x in Vv[a].items()) for b in range(N)] for a in range(N)]; C=[[i] for i in range(N)]
    while True:
        best=(th,None)
        for a in range(len(C)):
            for b in range(a+1,len(C)):
                s=sum(sim[i][j] for i in C[a] for j in C[b])/(len(C[a])*len(C[b]))
                if s>=best[0]: best=(s,(a,b))
        if best[1] is None: return C
        a,b=best[1]; C[a]+=C[b]; del C[b]
agg=collections.defaultdict(lambda: collections.Counter())
for f in sorted(glob.glob(f'{H}/out/*.groups.json')):
    tag=f.split('/')[-1][:-12]; o=json.load(open(f)); inp=json.load(open(f"{H}/in/{tag.rsplit('_s',1)[0]}.json"))
    isalf = tag.startswith('a') and not tag.startswith('all')
    kind=("все " if 'all' in tag else "тройки ")+("ALF n4" if isalf else "App r1")
    run={n['id']:n['run'] for n in inp['notes']}; ids=[n['id'] for n in inp['notes']]; T=[n['description'] for n in inp['notes']]
    refs={"я":REF["an4"]} if isalf else {"я":REF["ar1"],"Opus":REF["ar1o"]}
    methods={"9B":[g['notes'] for g in o['groups']],"TF-IDF 0.15":[[ids[i] for i in c] for c in tfidf(T,0.15)]}
    for m,G in methods.items():
        g={k:i for i,ks in enumerate(G) for k in ks}
        for rn,ref in refs.items():
            for a,b in itertools.combinations(sorted(g),2):
                w="внутри" if run[a]==run[b] else "между"
                c=agg[(kind,m,rn,w)]; c['pairs']+=1; c['pred']+=g[a]==g[b]; c['true']+=ref[a]==ref[b]; c['both']+=(g[a]==g[b] and ref[a]==ref[b])
print(f"{'вход':<15}{'кто':<12}{'эталон':<6}{'пары':<7}{'всего':>6}{'в этал.':>8}{'склеил':>7}{'верно':>6}{'точн':>6}{'полн':>6}")
for k,c in sorted(agg.items()):
    p=c['both']/c['pred'] if c['pred'] else float('nan'); r=c['both']/c['true'] if c['true'] else float('nan')
    print(f"{k[0]:<15}{k[1]:<12}{k[2]:<6}{k[3]:<7}{c['pairs']:>6}{c['true']:>8}{c['pred']:>7}{c['both']:>6}{p:>6.2f}{r:>6.2f}")
