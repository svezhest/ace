"""BR2 (29.11): ревьювер 9B T — отказ report из-за пути в evidence («No such file: results.jsonl. Similar:
logs/results.jsonl»). Префиксы — сессии RV2 9B до конца хода с первым таким отказом (все ошибки — путь, у каждого
отсутствующего пути ровно один файл с тем же именем). Меняется только текст отказа.
  python3 probes/1129/br2.py build ; python3 probes/1129/br2.py run OUT [vars]"""
import json, glob, os, re, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bounce_rv as BR  # noqa: E402

LINE = re.compile(r"^- '(.*)': No such file: (\S+)\. Similar: (.+)$")
HELP = ("Each evidence item is free-form text: a short quote with the path of its file, 'path:line', 'path:start-end' "
        "or a path; a path in it must exist in the directory.")


def parse(s):
    """-> [(item, missing, same_name_path)] или None, если отказ не только из-за путей с однозначной заменой"""
    if not s.startswith("Error: report not recorded."):
        return None
    lines = [x for x in s.split("\n")[1:] if x.startswith("- ")]
    out = []
    for x in lines:
        m = LINE.match(x)
        if not m:
            return None
        sim = [p.strip() for p in m.group(3).split(",")]
        same = [p for p in sim if os.path.basename(p) == os.path.basename(m.group(2))]
        if len(same) != 1:
            return None
        out.append((m.group(1), m.group(2), same[0]))
    return out or None


def R0(s, errs):
    return s


def R1(s, errs):   # причина и замена — утвердительно, остальное как было
    head = "Error: report not recorded."
    rest = s.split("\n", 1)[1]
    body = "\n".join(f"- evidence path {miss} does not exist; the file with that name is {same}." for _, miss, same in errs)
    tail = rest[rest.index("Each evidence"):]
    return f"{head}\n{body}\n{tail}"


def R2(s, errs):   # причина, замена и одно действие; без общей справки по формату
    fix = "; ".join(f"{miss} -> {same}" for _, miss, same in errs)
    body = "\n".join(f"- evidence path {miss} does not exist; the file with that name is {same}." for _, miss, same in errs)
    return (f"Error: report not recorded.\n{body}\nNothing else in this report is wrong. Send the same report again with "
            f"the path changed ({fix}).")


VARS = {"R0": R0, "R1": R1, "R2": R2}
PFILE = f"{HERE}/br2_prefixes.json"


def rebuild(path):
    rows = [json.loads(x) for x in open(path)]
    meta = rows[0]
    msgs = [{"role": "system", "content": meta["system"]}, {"role": "user", "content": meta["first_user"]}]
    for r in rows[1:]:
        if r["type"] == "note":
            if not r["text"].startswith("[harness]"):   # «[harness] …» — только в лог (run.w), модели не идёт
                msgs.append({"role": "user", "content": r["text"]})
            continue
        if r["type"] != "turn":
            continue
        calls = [{"id": f"call_{r['i']}_{j}", "type": "function",
                  "function": {"name": c["name"], "arguments": c["arguments"]}} for j, c in enumerate(r["tool_calls"])]
        a = {"role": "assistant", "content": r.get("content") or ""}
        if calls:
            a["tool_calls"] = calls
        msgs.append(a)
        idx = []
        for c, res in zip(calls, r["results"]):
            out = res.get("output_head") if res.get("shown") == "(= output_head)" else res.get("shown")
            if c["function"]["name"] == "report" and parse(str(out)):
                idx.append(len(msgs))
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": out})
        if idx:
            nxt = next((x for x in rows if x.get("type") == "turn" and x["i"] > r["i"]), None)
            return msgs, idx, {"turn": r["i"], "log": os.path.basename(path),
                               "next_prompt_tokens": (nxt or {}).get("usage", {}).get("prompt_tokens"),
                               "next_first": (nxt or {}).get("tool_calls", [{}])[0].get("name") if nxt else None,
                               "final": bool((nxt or {}).get("final"))}
    return None


def build():
    out = []
    for f in sorted(glob.glob(f"{BR.LOGS}/*.jsonl")):
        rb = rebuild(f)
        if rb:
            out.append({"info": rb[2], "messages": rb[0], "idx": rb[1]})
    json.dump(out, open(PFILE, "w"), ensure_ascii=False)
    for p in out:
        print(p["info"])
    print(len(out), "prefixes")


def run(odir, vars_=None):
    os.makedirs(odir, exist_ok=True)
    pre = json.load(open(PFILE))
    jobs = [(v, k, s) for v in (vars_ or VARS) for k in range(len(pre)) for s in BR.SEEDS]

    def one(j):
        v, k, s = j
        m = [dict(x) for x in pre[k]["messages"]]
        for i in pre[k]["idx"]:
            m[i]["content"] = VARS[v](m[i]["content"], parse(m[i]["content"]))
        try:
            rec = {"var": v, "prefix": k, "seed": s, "log": pre[k]["info"]["log"], "resp": BR.ask(m, s, BR.P.FINAL_TOOLS if pre[k]["info"].get("final") else None)}
        except Exception as e:  # noqa: BLE001
            rec = {"var": v, "prefix": k, "seed": s, "error": f"{type(e).__name__}: {e}"}
        with open(f"{odir}/{v}.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return v, k, s, "error" in rec

    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(one, jobs):
            print(*x, flush=True)


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else run(sys.argv[2], sys.argv[3].split(",") if len(sys.argv) > 3 else None)
