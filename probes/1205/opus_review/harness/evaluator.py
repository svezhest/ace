"""Оценщик в сессии писателя (nrhsi-writer: nrhsi/editor/review.py, probes/1112/ev_input.py, ev_judge.py) без стенда.

  python3 evaluator.py parse TEXTS.json            -> вердикты ev_judge.parse
  python3 evaluator.py review MODE VIEW ROOT_TMP   -> review.review() с подменённым вызовом 9B
  python3 evaluator.py replay VIEW WORK FINAL_SRC NAMED  -> вход части «код» ровно как в review(): build_from(..., v2=True)
  python3 evaluator.py events WORK RUN A B         -> render_events и вывод программы runs
Запуск с PYTHONPATH=<nrhsi-writer>; пишет только во временные каталоги из аргументов."""
import json, os, shutil, subprocess, sys

sys.dont_write_bytecode = True
W = "/Users/user/Projects/nrhsi-writer"
sys.path.insert(0, f"{W}/probes/1112")
mode = sys.argv[1]

if mode == "parse":
    import ev_judge as EJ
    texts = json.load(open(sys.argv[2]))
    print("RESULT " + json.dumps([EJ.parse(t)[0] for t in texts]))

elif mode == "review":
    sub, view, tmp = sys.argv[2:5]
    from nrhsi.editor import cfg as C, review as RV, inputs as IN
    ticket = {"description": "The model answers with a sentence.", "runs": [{"run": 3, "steps": [12], "explanation": "x"}]}
    C.TICKET, C.BENCH, C.VIEWS["app"], C.FULL_VIEW = ticket, "app", view, view
    os.makedirs(f"{tmp}/stands", exist_ok=True)
    shutil.copy(f"{W}/stands/eval9m7.json", f"{tmp}/stands/eval9m7.json")
    RV.ROOT = tmp                                   # входы оценщика (runs/review_in) — во временный каталог, не в W
    RV.full_and_work = lambda: (view, view)
    seen = {}

    def build_from(files, full, bench, obs, work, tag, **kw):
        seen["obs_code"] = obs
        return None if sub == "both_skip" else "CODE INPUT"

    def build_prompt_from(final, full, bench, obs, run=None):
        seen["obs_prompt"] = obs
        return None if sub in ("both_skip", "empty", "unclosed_think", "bold_echo") else "PROMPT INPUT"
    RV.EI.build_from, RV.EI.build_prompt_from = build_from, build_prompt_from
    script = {"both_skip": [], "empty": ["", ""], "ok": ["Where: run 3, event 12: x\nVerdict: Ok", "Verdict: Ok"],
              "unclosed_think": ["<think>The edit changes run 3 at event 12. If nothing else moved I would write Verdict: Ok. "
                                 "But run 5 also moved, which the observation does not name, so"],
              "bold_echo": ["Where: run 3, event 12: x\nVerdict: **Ok** or **Failed**"]}[sub]
    calls = []

    def chat9(prof, msgs, seed):
        calls.append(len(msgs))
        c = script[min(len(calls), len(script)) - 1] if script else ""
        return {"choices": [{"message": {"content": c}}], "usage": {}}
    RV._chat9 = chat9

    class R:
        root = f"{tmp}/work_root"
        st = {"tool_calls": 5}
    os.makedirs(f"{R.root}/src", exist_ok=True)
    open(f"{R.root}/src/harness.py", "w").write("X = 2\n")
    ok, text, rec = RV.review(R)
    print("RESULT " + json.dumps({"ok": ok, "text": text, "rec": rec, "calls": len(calls), "ticket_text": IN.ticket_text(ticket),
                                  **seen}, ensure_ascii=False, default=str))

elif mode == "replay":
    view, work, final_src, named = sys.argv[2:6]
    import ev_input as EI
    from nrhsi.editor import work as WK
    os.makedirs(f"{work}/tests", exist_ok=True)
    if not os.path.exists(f"{work}/logs"):
        shutil.copytree(f"{view}/logs", f"{work}/logs")
    open(f"{work}/tests/runs.py", "w").write(WK.runs_py())
    final = EI.ES.read_src(final_src)
    named = [int(x) for x in named.split(",")]
    from nrhsi.editor import inputs as IN
    obs = IN.ticket_text({"description": "d", "runs": [{"run": r, "steps": [1], "explanation": "e"} for r in named]})
    text = EI.build_from([(0, final)], view, "app", obs, work, "tag", blocks=True, logic_only=True, win=(6, 0),
                         sparse=((15, 10), (10, 5), (7, 3)), v2=True, named=named)
    print("RESULT " + json.dumps({"text": text, "prompt": EI.PROMPTS["runs_v2_steps"],
                                  "prompt_text": EI.PROMPTS["prompt_edit_details"]}, ensure_ascii=False))

elif mode == "events":
    work, run, a, b = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    import ev_input as EI
    mine = EI.render_events(work, run, a, b)
    cli = subprocess.run([sys.executable, f"{W}/nrhsi/bin/runs", str(run), "--from", str(a), "--to", str(b), "--format", "medium"],
                         cwd=work, capture_output=True, text=True)
    print("RESULT " + json.dumps({"ev": mine, "cli": cli.stdout, "cli_err": cli.stderr}, ensure_ascii=False))
