"""ND1: входы узла. notes RUNS... -> in/<name>.json (как у CL1); jobs NAME TAG -> строки заданий фильтратора по группам 9B.
python3 nd1_prep.py notes n1 4 6 18 | python3 nd1_prep.py jobs n1 n1_s1"""
import json, sys, os
M = "/Users/user/Projects/nrhsi"; H = f"{M}/runs/nd1_1205"; D2 = f"{M}/runs/dr2_1205/out"
cmd, name = sys.argv[1], sys.argv[2]
if cmd == "notes":
    runs = [int(x) for x in sys.argv[3:]]; notes = []
    for n in runs:
        for i, f in enumerate(json.load(open(f"{D2}/d2_p7_{n}.findings.json"))["findings"], 1):
            notes.append({"id": f"{n}#{i}", "run": n, "event": f["event"], "description": f["description"]})
    os.makedirs(f"{H}/in", exist_ok=True)
    json.dump({"runs": runs, "notes": notes}, open(f"{H}/in/{name}.json", "w"), ensure_ascii=False, indent=1)
    print(len(notes))
elif cmd == "jobs":
    tag = sys.argv[3]
    notes = {n["id"]: n for n in json.load(open(f"{H}/in/{name}.json"))["notes"]}
    groups = json.load(open(f"{H}/out/{tag}.groups.json"))["groups"]
    os.makedirs(f"{H}/clusters", exist_ok=True)
    for k, g in enumerate(groups, 1):
        ids = g["notes"]
        if len(ids) == 1:
            n, i = ids[0].split("#"); print(f"single {name}_g{k} {n} {i}")
        else:
            json.dump({"failure_9b": g["failure"], "notes": [{"run": notes[x]["run"], "event": notes[x]["event"], "description": notes[x]["description"], "src": x} for x in ids]},
                      open(f"{H}/clusters/{name}_g{k}.json", "w"), ensure_ascii=False, indent=1)
            print(f"cluster {name}_g{k}")
