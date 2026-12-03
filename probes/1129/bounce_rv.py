"""BR1 (29.11): ревьювер 9B T — формулировка отбивки «Not run». Префиксы — настоящие сессии RV2 9B до конца хода с
первой отбивкой; в этом ходе меняется только текст отбивки. Один ход модели на (префикс, вариант, seed).
  python3 probes/1129/bounce_rv.py build      -> prefixes.json (проверка восстановления)
  python3 probes/1129/bounce_rv.py run OUT    -> OUT/<var>.jsonl
"""
import json, glob, os, random, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

WT = "/Users/user/Projects/nrhsi-reviewer"   # 03.12: было nrhsi-wt/per-run; reviewer — потомок той ветки
sys.path.insert(0, WT)
from nrhsi.researcher import policy as PO, prompt as P   # noqa: E402
PO.apply_policy("final", {})
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = "/Users/user/Projects/nrhsi/runs/res_1124/rv2/9b/logs"
URL = "http://127.0.0.1:8081/v1/chat/completions"
PROF = json.load(open("/Users/user/Projects/nrhsi/stands/res9t.json"))["agent"]
BOUNCE = re.compile(r"^Not run: (\d+) calls since your last report\.")
SEEDS = [1, 2]
N_PREFIX = 12
SERIES = int(os.environ.get("BR_SERIES", "1"))   # BR1b: префикс на k-м подряд полностью отбитом ходе
PFILE = f"{HERE}/prefixes.json" if SERIES == 1 else f"{HERE}/prefixes_s{SERIES}.json"


def is_bounce(shown):
    return bool(BOUNCE.match(str(shown)))


def rebuild(path, series=1):
    """-> (messages до конца хода с первой отбивкой, индексы tool-сообщений с отбивкой, сведения).
    series=k (BR1b): до конца k-го подряд хода, где отбиты все вызовы; индексы — все отбивки префикса."""
    rows = [json.loads(x) for x in open(path)]
    meta = rows[0]
    msgs = [{"role": "system", "content": meta["system"]}, {"role": "user", "content": meta["first_user"]}]
    bash_used = 0
    allidx, run_len = [], 0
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
            if c["function"]["name"] == "bash":
                bash_used += 1
            if is_bounce(out):
                idx.append((len(msgs), int(BOUNCE.match(out).group(1)), bash_used))
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": out})
        if series == 1 and idx:
            return msgs, idx, {"turn": r["i"], "log": os.path.basename(path), "next_prompt_tokens": None}
        allidx += idx
        run_len = run_len + 1 if calls and len(idx) == len(calls) else 0
        if series > 1 and run_len >= series:
            return msgs, allidx, {"turn": r["i"], "log": os.path.basename(path), "next_prompt_tokens": None,
                                  "series": run_len}
    return None


# ------------------------------------------------------------------ варианты (текст tool-сообщения, приписка user)
def V0(n, used):   # как в RV2 (nudge.py, BOUNCE_TEXT long)
    return (f"Not run: {n} calls since your last report. First record with report what the outputs so far have shown "
            "about why runs fail (a partial finding counts; a later report can sharpen it), then run the command again."), None


def V1(n, used):   # terse
    return f"Not run: {n} calls since your last report.", None


def V2(n, used):   # правило + состояние + действие, в tool-сообщении
    return (f"Error: not run. bash is paused after {n} tool calls in a row without a report call. Call report with "
            "what the outputs so far show about why the run failed (a partial finding counts), then send this command "
            f"again: it will run. This call still counts toward the 40 bash calls ({used} used)."), None


def V4(n, used):   # то же, объяснение — отдельным сообщением user после хода
    return "Not run.", ("bash is paused: the last tool calls came without a report call. Call report with what the "
                        "outputs so far show about why the run failed (a partial finding counts); after that bash runs "
                        "again and you can send the commands that were not run. Each command that was not run still "
                        f"counts toward the 40 bash calls ({used} used).")


VARS = {"V0": V0, "V1": V1, "V2": V2, "V4": V4}


def apply(msgs, idx, var):
    m = [dict(x) for x in msgs]
    note = None
    for i, n, used in idx:
        m[i]["content"], note = VARS[var](n, used)
    if note:
        m.append({"role": "user", "content": note})
    return m


def ask(messages, seed, tools=None):   # tools: P.FINAL_TOOLS в финальной фазе (как turn.py:18)
    body = {"model": "ornith15-9b", "messages": messages, "temperature": PROF["temperature"], "seed": seed,
            "max_tokens": PROF["max_tokens"], "tools": tools or P.TOOLS, "enable_thinking": True,
            "thinking_budget": PROF["think_budget"], **PROF["sampling"]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.load(r)


def build():
    random.seed(1129)
    out = []
    by_view = {}
    seen = set()
    for f in sorted(glob.glob(f"{LOGS}/*_s1_*.jsonl")) + sorted(glob.glob(f"{LOGS}/*_s2_*.jsonl")):
        v = f.split("_9b_")[1].split("_run")[0]
        by_view.setdefault(v, []).append(f)
    for v, fs in sorted(by_view.items()):
        got = 0
        for f in random.sample(fs, len(fs)):
            rb = rebuild(f, SERIES)
            key = rb and json.dumps(rb[0], ensure_ascii=False)
            if rb and got < 3 and key not in seen:
                seen.add(key); got += 1
                msgs, idx, info = rb
                rows = [json.loads(x) for x in open(f)]
                nxt = [r for r in rows if r["type"] == "turn" and r["i"] > info["turn"]]
                info["next_prompt_tokens"] = (nxt[0].get("usage") or {}).get("prompt_tokens") if nxt else None
                info["chars"] = sum(len(json.dumps(x, ensure_ascii=False)) for x in msgs)
                info["bounces"] = len(idx)
                out.append({"info": info, "messages": msgs, "idx": idx})
    json.dump(out, open(PFILE, "w"), ensure_ascii=False)
    for p in out:
        print(p["info"])
    print(len(out), "prefixes")


def run(odir, vars_=None):
    os.makedirs(odir, exist_ok=True)
    pre = json.load(open(PFILE))
    jobs = [(v, k, s) for v in (vars_ or VARS) for k in range(len(pre)) for s in SEEDS]

    def one(j):
        v, k, s = j
        p = pre[k]
        m = apply(p["messages"], p["idx"], v)
        try:
            r = ask(m, s)
            rec = {"var": v, "prefix": k, "seed": s, "log": p["info"]["log"], "resp": r}
        except Exception as e:  # noqa: BLE001
            rec = {"var": v, "prefix": k, "seed": s, "log": p["info"]["log"], "error": f"{type(e).__name__}: {e}"}
        with open(f"{odir}/{v}.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return v, k, s, "error" in rec

    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(one, jobs):
            print(*x, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        run(sys.argv[2], sys.argv[3].split(",") if len(sys.argv) > 3 else None)
