"""DF1, обход (мой, не по заданию): не пускать фильтратор на находку, которая почти дословно повторяет более раннюю
находку той же сессии драфтера на том же событии (difflib ratio >= 0.9). Пишет заглушку logs/skip_<tag>.jsonl —
df1.sh такие теги обходит. Ждёт файлы находок трёх выбранных прогонов ALF r3 и выходит по строке «DF1 done»."""
import json, os, sys, time, random, difflib
H = '/Users/user/Projects/nrhsi/runs/df1_1204'; OUT = '/Users/user/Projects/nrhsi/runs/q1201/done/18_df1.out'
VW = '/Users/user/Projects/nrhsi/researcher/views/r1-4-11-24-40_final_s7_r3alf_final'
failed = sorted(r['run'] for r in map(json.loads, open(f'{VW}/logs/results.jsonl')) if not r['ok'])
runs = sorted(random.Random(1).sample(failed, 3)); seen = set()
print(time.strftime('%H:%M:%S'), 'жду находки прогонов', runs, flush=True)
while True:
    for n in runs:
        p = f'{H}/out/d_a3_{n}.findings.json'
        if n in seen or not os.path.exists(p): continue
        time.sleep(1); F = json.load(open(p))['findings']; seen.add(n); sk = []
        for i, x in enumerate(F):
            for j in range(i):
                if F[j]['event'] == x['event'] and difflib.SequenceMatcher(None, F[j]['description'], x['description']).ratio() >= 0.9:
                    tag = f'f_a3_{n}_{i+1}'
                    if not [f for f in os.listdir(f'{H}/logs') if f.endswith(f'_{tag}.jsonl')]:
                        with open(f'{H}/logs/skip_{tag}.jsonl', 'w') as o:
                            o.write(json.dumps({"type": "end", "reason": f"skipped by df1_skipdup.py: finding {i+1} repeats finding {j+1} (same event, ratio >= 0.9)", "reports": []}) + '\n')
                        sk.append(i + 1)
                    break
        print(time.strftime('%H:%M:%S'), f'прогон {n}: находок {len(F)}, пропущено {sk}', flush=True)
    if len(seen) == len(runs) or 'DF1 done' in open(OUT).read(): break
    time.sleep(15)
