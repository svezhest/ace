"""Счёт RA1: вердикт против contrib ключа. python3 probes/1129/score_ra1.py runs/ra1_1129"""
import json, glob, re, sys, collections
C = json.load(open("/Users/user/Projects/nrhsi/probes/1129/ra1_cases.json"))
for f in sorted(glob.glob(f"{sys.argv[1]}/*.jsonl")):
    v = f.split("/")[-1][:-6]
    T = collections.Counter(); per = collections.defaultdict(list)
    for r in map(json.loads, open(f)):
        if "error" in r:
            T["error"] += 1; continue
        m = r["resp"]["choices"][0]["message"]
        t = m.get("content") or ""
        vs = re.findall(r"Verdict\**\s*:?\s*\**\s*(harness-code|harness-prompt|none)\b", t, re.I)
        vd = vs[-1].lower() if vs else "?"
        c = C[r["case"] if "case" in r else r["prefix"]]
        per[(c["view"][:14], c["run"], c["contrib"])].append(vd)
        T[("contrib" if c["contrib"] else "none") + "->" + ("harness" if vd.startswith("harness") else vd)] += 1
        T[vd] += 1
    print(v, dict(T))
    for k in sorted(per, key=lambda x: (not x[2], x[0], x[1])):
        print("   ", k, per[k])
