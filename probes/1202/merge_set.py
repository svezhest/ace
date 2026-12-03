"""Конвейер слияния (merge.py) на наборе пар runs/merge_1202/testset.json по очереди. Запуск из nrhsi-writer."""
import json, os, subprocess, sys
M = "/Users/user/Projects/nrhsi"
R = f"{M}/runs/merge_1202"
E = {r["run"] + "/" + r["tag"]: r for r in json.load(open(f"{R}/edits.json"))}
for i, t in enumerate(json.load(open(f"{R}/testset.json")), 1):
    a, b = (E[p] for p in t["pair"])
    h = f"{R}/p{i:02d}"
    if os.path.exists(f"{h}/merge.json"):
        continue
    args = [sys.executable, f"{M}/probes/1202/merge.py", "--a", a["diff"], "--b", b["diff"], "--obs-a",
            f"{M}/runs/typed_1111/in/{t['inp'][0]}", "--obs-b", f"{M}/runs/typed_1111/in/{t['inp'][1]}", "--bench", "app",
            "--view", f"{M}/runs/full_1112/{t['view']}", "--home", h, "--stand", "think9c7", "--chains", "4"]
    os.makedirs(h, exist_ok=True)
    json.dump(t, open(f"{h}/pair.json", "w"), indent=1)
    p = subprocess.run(args, capture_output=True, text=True)
    open(f"{h}/run.out", "w").write(p.stdout + p.stderr)
    print(i, t["cat"], t["pair"], (p.stdout.strip().splitlines() or ["?"])[-1], flush=True)
