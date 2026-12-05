"""Драфтер (probes/1204/drafter_multi2.py) и фильтратор (probes/1204/filtrator.py) без стенда; код ролей — из
nrhsi (как зовёт граф), пакет nrhsi.researcher — из копии 1204-DF-drafter-filter (PYTHONPATH).

  python3 drafter_filtrator.py drafter MODE VIEW RUN HOME     -> файл находок и лог сессии при сценарии MODE
  python3 drafter_filtrator.py drafter_dry VIEW RUN HOME      -> --dry (выбор формы, разбор прогона)
  python3 drafter_filtrator.py filtrator VIEW FINDING HOME    -> промпт, первое сообщение, проверка формы тикета, вид"""
import contextlib, io, json, os, runpy, sys

sys.dont_write_bytecode = True
M = "/Users/user/Projects/nrhsi"
what = sys.argv[1]


def resp(content="", calls=(), finish="stop"):
    return {"choices": [{"message": {"content": content, "tool_calls": [
        {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]},
        "finish_reason": finish}], "usage": {"prompt_tokens": 10, "completion_tokens": 10}}


if what in ("drafter", "drafter_dry"):
    from nrhsi.researcher import cfg as C, model as MO, policy as PO
    if what == "drafter":
        mode, view, run, home = sys.argv[2:6]
        PO.apply_stand = lambda s: None
        C.CTX, C.MAX_GEN, C.STAND, C.TEMP, C.THINK_BUDGET, C.URL = 65536, 8192, "fake", 0.6, None, "http://127.0.0.1:9/none"
        MO.API_RETRY_SEC = 0
        scripts = {
            "empty": [resp("")] * 10,
            "loop_cut": [resp("Let me think. " * 3000, finish="length")] * 10,
            "trunc": [resp("", [("submit", '{"description": "The model repeats the same call and never')], "length"),
                      resp("", [("submit", json.dumps({"description": "The model repeats the same call.", "event": 3}))]),
                      resp("", [("finish", "{}")])],
            "error": None,
        }
        seq = scripts[mode]
        n = {"i": 0}

        def chat(messages, temp, seed, tools=None, tool_choice=None):
            if seq is None:
                return None, "URLError: <urlopen error [Errno 61] Connection refused>"
            r = seq[min(n["i"], len(seq) - 1)]
            n["i"] += 1
            return r, None
        MO.chat = chat
        argv = ["--view", view, "--run", run, "--tag", f"d_{run}", "--home", home]
    else:
        view, run, home = sys.argv[2:5]
        argv = ["--view", view, "--run", run, "--tag", f"d_{run}", "--home", home, "--dry"]
    sys.argv = [f"{M}/probes/1204/drafter_multi2.py"] + argv
    buf, err = io.StringIO(), None
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(sys.argv[0], run_name="__main__")
    except BaseException as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    out = {"stdout": buf.getvalue()[-2000:], "error": err}
    fp = f"{home}/out/d_{run}.findings.json"
    out["findings_file"] = json.load(open(fp)) if os.path.exists(fp) else None
    lp = f"{home}/logs/d_{run}.jsonl"
    out["log_types"] = [json.loads(l).get("type") for l in open(lp)] if os.path.exists(lp) else None
    if os.path.exists(lp):
        out["shown"] = [r.get("shown") for l in open(lp) for r in (json.loads(l).get("results") or [])]
    print("RESULT " + json.dumps(out, ensure_ascii=False))

elif what == "filtrator":
    view, finding, home = sys.argv[2:5]
    sys.argv = [f"{M}/probes/1204/filtrator.py", "--view", view, "--finding", finding, "--index", "1", "--tag", "f_1_1",
                "--home", home, "--dry"]
    ns = {"__name__": "__main__", "__file__": sys.argv[0]}
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(compile(open(sys.argv[0]).read(), sys.argv[0], "exec"), ns)
    except SystemExit:
        pass
    te = ns["ticket_errors"]
    root = view
    checks = {
        "one_run": te({"description": "d", "runs": [{"run": 1, "steps": [2], "explanation": "e"}]}, root),
        "passed_run": te({"description": "d", "runs": [{"run": 2, "steps": [1], "explanation": "e"}]}, root),
        "out_of_range": te({"description": "d", "runs": [{"run": 1, "steps": [999], "explanation": "e"}]}, root),
        "dup_run": te({"description": "d", "runs": [{"run": 1, "steps": [1], "explanation": "e"}, {"run": 1, "steps": [2], "explanation": "f"}]}, root),
        "str_steps": te({"description": "d", "runs": [{"run": 1, "steps": ["2"], "explanation": "e"}]}, root),
        "no_runs": te({"description": "d", "runs": []}, root),
    }
    v = ns["build_view"]("fv", None)
    tools = [t["function"]["name"] for t in ns["P"].TOOLS]
    print("RESULT " + json.dumps({"system": ns["P"].SYSTEM, "first": ns["P"].first_user(), "checks": checks,
                                  "view_listing": sorted(os.listdir(v)), "tools": tools, "allowed": sorted(ns["C"].ALLOWED)},
                                 ensure_ascii=False))
