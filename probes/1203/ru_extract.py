"""RU (03.12): выгрузка команд моделей, читающих логи прогонов, из логов сессий с 24.11.
python3 probes/1203/ru_extract.py -> runs/ru_1203/commands.jsonl (+ счёт в stdout)"""
import collections, glob, json, os, re, time
ROOT = "/Users/user/Projects/nrhsi/runs"
SINCE = time.mktime((2026, 11, 24, 0, 0, 0, 0, 0, -1))
SKIP = ("/views/", "/chk/", "/work/", "/scratch/", "/snap", "/review_in/", "/ru_1203/")
RUNS = re.compile(r"(?:^|[\s;&|(`$])(?:python3?\s+tests/runs\.py|runs)(?=\s|$)")
out = open(f"{ROOT}/ru_1203/commands.jsonl", "w")
C = collections.Counter(); sess = collections.Counter()
for p in sorted(glob.glob(f"{ROOT}/**/logs/*.jsonl", recursive=True)):
    if any(s in p for s in SKIP) or os.path.basename(p).startswith("run_") or os.path.basename(p) == "results.jsonl":
        continue
    if os.path.getmtime(p) < SINCE:
        continue
    try:
        rows = [json.loads(x) for x in open(p)]
    except ValueError:
        continue
    if not rows or rows[0].get("type") != "meta":
        continue
    m = rows[0]
    role = "writer" if m.get("role") == "editor" else "reviewer"
    stand = (m.get("stand") or {}).get("name") or "?"
    model = "27B" if "27" in stand else "9B" if "9" in stand else stand
    rel = os.path.relpath(p, ROOT)
    had = False
    for r in rows:
        if r.get("type") != "turn":
            continue
        for c, res in zip(r.get("tool_calls") or [], r.get("results") or []):
            try:
                a = json.loads(c.get("arguments") or "{}")
            except ValueError:
                continue
            if c.get("name") == "runs":
                cmd = "runs " + str(a.get("args", ""))
            elif c.get("name") == "bash" and isinstance(a.get("command"), str):
                cmd = a["command"]
            else:
                continue
            uses_runs = bool(RUNS.search(cmd))
            reads_logs = "logs/" in cmd or "results.jsonl" in cmd
            if not (uses_runs or reads_logs):
                continue
            sh = res.get("shown")
            if sh in (None, "(= output_head)"):
                sh = res.get("output_head", "")
            rec = {"role": role, "model": model, "session": rel, "turn": r["i"], "runs": uses_runs, "raw_logs": reads_logs and not uses_runs,
                   "ok": res.get("ok"), "repeat": bool(res.get("repeat")), "full_chars": res.get("full_chars"),
                   "cmd": cmd, "out": str(sh)[:1500]}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            C[role, model, "runs" if uses_runs else "raw"] += 1
            had = True
    sess[role, model] += had
out.close()
print("сессий:", dict(sess)); print("команд:", dict(C))
