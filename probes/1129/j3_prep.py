"""J3 шаг 0: находки RV2 9B по прогону (оба seed), перемешаны, seed скрыт -> файлы для сличителя + карта номеров."""
import json, random, collections, os, sys
OUT = sys.argv[1]
rep = [r for r in json.load(open('probes/1129/j1_all_reports.json')) if r['set'] == 'rv2_9b']
g = collections.defaultdict(list)
for r in rep:
    g[(r['view'], r['run'])].append(r)
rnd = random.Random(1129)
key = {}
os.makedirs(OUT, exist_ok=True)
for n, ((view, run), rs) in enumerate(sorted(g.items())):
    rnd.shuffle(rs)
    lines = [f"# Group g{n:02d}: findings about run {run} (view {view})\n"]
    for k, r in enumerate(rs):
        fid = f"g{n:02d}f{k:02d}"
        key[fid] = r['id']
        lines.append(f"## {fid} (kind: {r['kind']})\n{r['observation'].strip()}\n")
    open(f"{OUT}/g{n:02d}.md", 'w').write("\n".join(lines))
json.dump(key, open(f"{OUT}/key.json", 'w'), indent=0)
print(len(g), len(key))
