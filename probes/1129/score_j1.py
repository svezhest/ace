"""J1: keep/drop судьи против gold, по меткам. python3 probes/1129/score_j1.py runs/j1_1129/j1.jsonl"""
import json, re, sys, collections
def verdict(t):
    m = re.findall(r"Verdict\W*(keep|drop)", t or "", re.I)
    return m[-1].lower() if m else "?"
def text(r):
    x = r["resp"]
    return x["choices"][0]["message"]["content"] if isinstance(x, dict) else x
c = collections.Counter()
for l in open(sys.argv[1]):
    r = json.loads(l); v = verdict(text(r))
    c[(r["gold"], r["label"], v)] += 1
for g in ("keep", "drop"):
    print(g, sum(n for (gg, _, v), n in c.items() if gg == g and v == g), "/", sum(n for (gg, _, _), n in c.items() if gg == g))
    for lab in sorted({k[1] for k in c if k[0] == g}):
        print("   ", lab, {v: n for (gg, ll, v), n in c.items() if gg == g and ll == lab})
