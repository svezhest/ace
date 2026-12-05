"""DR2: попарно первая версия драфтера (DD1/DF1) против версии с ответом на повтор. python3 dr2_pairs.py ar1|p7"""
import json, sys, os, difflib, glob
M = "/Users/user/Projects/nrhsi"; k = sys.argv[1]
old = {"ar1": f"{M}/runs/dd1_1204", "p7": f"{M}/runs/df1_1204"}[k]; oldtag = {"ar1": "d_ar1_", "p7": "d_p7_"}[k]
new = f"{M}/runs/dr2_1205"
def load(home, tag):
    p = f"{home}/logs/{tag}.jsonl"
    if not os.path.exists(p): return None
    L = [json.loads(l) for l in open(p)]
    end = [r for r in L if r.get("type") == "end"]
    if not end: return None
    f = json.load(open(f"{home}/out/{tag}.findings.json"))["findings"]
    return end[0], f, L
def reps(f):  # дословные повторы (>=0.9 с более ранней) и вторые находки на занятом событии
    r = e = 0
    for i, x in enumerate(f):
        if any(difflib.SequenceMatcher(None, x["description"], y["description"]).ratio() >= 0.9 for y in f[:i]): r += 1
        elif any(x["event"] == y["event"] for y in f[:i]): e += 1
    return r, e
tot = {"o": [0, 0, 0, 0.0], "n": [0, 0, 0, 0.0]}; rows = 0
print("прогон | было: находок (повторов, на занятом событии), конец, мин | стало: то же | отбито повторов | с какой находки расходятся")
for p in sorted(glob.glob(f"{new}/logs/d2_{k}_*.jsonl"), key=lambda s: int(s.split("_")[-1][:-6])):
    n = p.split("_")[-1][:-6]; a = load(old, oldtag + n); b = load(new, f"d2_{k}_{n}")
    if not a or not b: print(n, "нет пары"); continue
    (ea, fa, _), (eb, fb, _) = a, b; ra, rb = reps(fa), reps(fb)
    same = 0
    for x, y in zip(fa, fb):
        if x["description"] == y["description"] and x["event"] == y["event"]: same += 1
        else: break
    print(f"{n:>3} | {len(fa):>2} ({ra[0]}, {ra[1]}), {ea['reason']}, {ea['stats']['model_sec']/60:.1f} | {len(fb):>2} ({rb[0]}, {rb[1]}), {eb['reason']}, {eb['stats']['model_sec']/60:.1f} | {eb['stats'].get('repeats', 0)} | {'одинаковы' if same == len(fa) == len(fb) else same + 1}")
    rows += 1
    for key, (e, f, r) in (("o", (ea, fa, ra)), ("n", (eb, fb, rb))):
        tot[key][0] += len(f); tot[key][1] += r[0]; tot[key][2] += r[1]; tot[key][3] += e["stats"]["model_sec"] / 60
print(f"всего пар {rows}: было находок {tot['o'][0]} (повторов {tot['o'][1]}, на занятом событии {tot['o'][2]}), {tot['o'][3]:.0f} мин; стало {tot['n'][0]} ({tot['n'][1]}, {tot['n'][2]}), {tot['n'][3]:.0f} мин")
