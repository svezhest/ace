"""J2: пара засчитана, если выбор верен в обоих порядках. python3 probes/1129/score_j2.py runs/j2_1129/j2.jsonl"""
import json, re, sys, collections
def pick(t):
    m = re.findall(r"Better\W*([AB])\b", t or "")
    return m[-1] if m else "?"
P = collections.defaultdict(dict); T = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    x = r.get("resp")
    t = x["choices"][0]["message"]["content"] if isinstance(x, dict) else ""
    P[r["pair"]][r["order"]] = (pick(t), r["gold"]); T[r["pair"]] = r["type"]
c = collections.Counter()
for p, d in P.items():
    if len(d) < 2:
        c[(T[p], "incomplete-run")] += 1; continue
    ok = [a == g for a, g in d.values()]
    picks = [a for a, _ in d.values()]
    if all(ok): c[(T[p], "both right")] += 1
    elif not any(ok): c[(T[p], "both wrong")] += 1
    elif "?" in picks: c[(T[p], "no verdict")] += 1
    else: c[(T[p], "position (same letter)")] += 1
for k in sorted(c): print(k, c[k])
pos = collections.Counter(a for d in P.values() for a, _ in d.values()); print("letters:", dict(pos))
