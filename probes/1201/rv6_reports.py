"""RV6: принятые report по сессиям одного вида (для разметки по ключу). python3 THIS VIEWPREFIX [DIR]"""
import json, glob, sys
pre = sys.argv[1]; d = sys.argv[2] if len(sys.argv) > 2 else "runs/rv6_1201/9b/logs"
for f in sorted(glob.glob(f"{d}/r*_final_s*_9b_{pre}_run*_s*.jsonl"), key=lambda p: (int(p.split("_run")[-1].split("_")[0]), p[-7:])):
    print("#####", f.split("_9b_")[-1][:-6])
    for l in open(f):
        r = json.loads(l)
        if r.get("type") != "turn":
            continue
        for c, res in zip(r["tool_calls"], r.get("results") or []):
            if c["name"] == "report" and str(res.get("shown", "")).startswith("Recorded"):
                a = json.loads(c["arguments"])
                ev = a.get("evidence") or []
                print(f"- [{a.get('kind')}] {a.get('observation', '')[:600]}\n    ev: {' | '.join(str(e)[:90] for e in ev[:4])}")
