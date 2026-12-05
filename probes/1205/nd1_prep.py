"""ND1: входы узла. notes RUNS... -> in/<name>.json (как у CL1); jobs NAME TAG -> строки заданий фильтратора по группам 9B.
python3 nd1_prep.py notes n1 4 6 18 | python3 nd1_prep.py jobs n1 n1_s1"""
import json, sys, os
M = "/Users/user/Projects/nrhsi"; H = os.environ.get("ND_HOME", f"{M}/runs/nd1_1205"); FIND = os.environ.get("ND_FIND", f"{M}/runs/dr2_1205/out/d2_p7_")  # ND2: другой вид и находки — через окружение
cmd, name = sys.argv[1], sys.argv[2]
if cmd == "notes":
    runs = [int(x) for x in sys.argv[3:]]; notes = []
    for n in runs:
        for i, f in enumerate(json.load(open(f"{FIND}{n}.findings.json"))["findings"], 1):
            notes.append({"id": f"{n}#{i}", "run": n, "event": f["event"], "description": f["description"]})
    os.makedirs(f"{H}/in", exist_ok=True)
    json.dump({"runs": runs, "notes": notes}, open(f"{H}/in/{name}.json", "w"), ensure_ascii=False, indent=1)
    print(len(notes))
elif cmd == "jobs":
    tag = sys.argv[3]
    notes = {n["id"]: n for n in json.load(open(f"{H}/in/{name}.json"))["notes"]}
    groups = json.load(open(f"{H}/out/{tag}.groups.json"))["groups"]
    os.makedirs(f"{H}/clusters", exist_ok=True)
    seen = {}  # группы прежних узлов с тем же составом находок заново не гоняем (тот же вход и seed — та же сессия)
    for prev in sys.argv[4:]:
        for k, g in enumerate(json.load(open(f"{H}/out/{prev}_s1.groups.json"))["groups"], 1): seen[tuple(g["notes"])] = f"{prev}_g{k}"
    for k, g in enumerate(groups, 1):
        ids = g["notes"]
        if tuple(ids) in seen: print(f"same {name}_g{k} {seen[tuple(ids)]}")
        elif len(ids) == 1:
            n, i = ids[0].split("#"); print(f"single {name}_g{k} {n} {i}")
        else:
            json.dump({"failure_9b": g["failure"], "notes": [{"run": notes[x]["run"], "event": notes[x]["event"], "description": notes[x]["description"], "src": x} for x in ids]},
                      open(f"{H}/clusters/{name}_g{k}.json", "w"), ensure_ascii=False, indent=1)
            print(f"cluster {name}_g{k}")
