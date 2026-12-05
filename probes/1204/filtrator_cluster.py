"""DF1 (04.12, автор): фильтратор — одна находка драфтера -> тикет.
«на вход одна находка от драфтера (или кластер после дедупа), снова без кода, ищет подходящие раны… фильтр будет
набирать, по сути, тикет, он будет выискивать как раз по прогонам вот эти ошибки. И, кстати, пусть фильтр будет иметь
возможность просто отказать, типа, ложный». Тикет: «точное описание поломки, [{run:N1, steps:[...] explanation:str}, ...]»;
steps — номера событий; на кривой формат — отбивка.
Сессия ревьювера 9B (ветка пробы probe/1204-DF-drafter-filter: reviewer + программа runs с событиями). Вид — все
прогоны узла, без src/ (кода нет). Основа — F1 (probes/1203/filter.py).
Запуск из ветки пробы: python3 THIS --view V --cluster C.json --tag T --home H --seed N --stand res9t7 [--dry]"""
import argparse, json, os, shutil, sys
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, prompt as P, policy as PO, views as V, session as SE, tools as TL   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--view", "--cluster", "--tag", "--home"):
    ap.add_argument(k, required=True)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--stand", default="res9t7")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

NOTES = json.load(open(a.cluster))["notes"]   # [{run, event, description}, ...] — находки, сведённые в один кластер

RUNS_README = """- `runs` — a program that prints the runs recorded in `logs/`. A run is a list of events: one event is one line of `logs/run_N.jsonl`, and its number is the number of that line. Each event has a kind: `prompt` — everything the model got before its first reply; `model` — a reply of the model; `env` — what the task answered; `harness` — a message the harness added; `bridge` — a record of a call through the bridge, not a message. A message also has the role it was sent with.
```
$ runs                                      the runs: number, outcome, events
$ runs --outcome failed                     only the failed ones (also: ok, or a reason from the list)
$ runs 6                                    run 6, one line per event
$ runs 6 --from 40 --to 45 --format full    events 40-45 with their whole text
$ runs 6 --from -3 --format medium          the last three events; a long text is cut in the middle
$ runs 6 --event prompt --format medium     what the model got before its first reply
$ runs 6 --event model,harness              only these kinds of events (-KIND leaves a kind out)
$ runs 6 grep -i "error"                    grep over the whole text of run 6
$ runs --outcome failed grep -c "error" --event env     a count for each failed run
```
  One line per event (`⏎` stands for a line break inside the event):
```
$ runs 6 --from 40 --to 42
40 model assistant | I will list the files.⏎tool call run_tool: {"name": "ls", "args": {"path": "/data"}}
41 env tool | a.csv⏎b.csv⏎c.csv⏎d.csv⏎e.csv⏎f.csv⏎g.csv⏎h.csv⏎i.csv⏎j.csv⏎k.csv⏎l.csv⏎m.csv⏎n.csv… (+3911 chars)
42 harness user | You have 5 steps left.
```
  The whole text:
```
$ runs 6 --from 40 --to 40 --format full
==> 40 model assistant <==
I will list the files.
tool call run_tool: {"name": "ls", "args": {"path": "/data"}}
```
  `--format json` prints the lines of `logs/run_N.jsonl` as they are.
"""

README = """# Runs of an AI agent

- `logs/run_N.jsonl` — one run: a stream of events, one per line.
- `logs/results.jsonl` — one line per run: `{run, ok, reason}`.
""" + RUNS_README

SYSTEM = """You are working in a read-only directory with the logs of an AI agent's runs on tasks: a language model inside a harness — the program that builds its prompt, passes what the model does to the environment and brings the answers back. Some runs passed and some failed.

Colleagues read failed runs, one run each, and wrote down what went wrong. The notes you get were put together because they look like one failure described several times. Your job is to make one ticket out of them: find every run in logs/ where the same thing happens — the same failure, not just the same words — and describe the failure exactly, so that the description is true of all the runs you list. The ticket goes to the colleague who will change the harness: they will work from your description and from the places you give, so both must be what the logs show.

The notes may be inaccurate: inspect the runs rather than believing them blindly. If you can clearly see in the logs the problem that most of the notes describe, refine it and report it, with a note on each affected run. If the logs do not show it, reject the notes. A run can succeed despite the problem; that means the problem still needs to be fixed. The opposite case is also possible: if fixing the problem would surely make a run that succeeded fail, reject the notes. Each time, judge by meaning and logic, not by how things look.

# Tools
- bash(command): a read-only shell in the working directory. Programs: PROGRAMS. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written except in SCRATCH/. Long output is truncated.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in SCRATCH/.
- report(description, runs): record the ticket. description — the failure as it shows in the runs you found: what happens in the log, not how to repair it. runs — one item for each run where it happens: {"run": N, "steps": [the numbers of the events where it shows in that run], "explanation": "how it shows in that run"}. A later report replaces the earlier one.
- reject(reason): record that the notes are not a failure to act on, and why.
- finish(): end the work.

# The logs
- README.md describes the layout and the program runs, which prints the runs event by event.
- logs/results.jsonl says which runs passed and which failed.
- The kind of an event says who produced it: prompt — what the model was given before its first reply; model — a reply of the model; env — the environment's answer, as the model received it; harness — a message the harness added; bridge — a record of a call between the harness and the environment, which the model does not see.

# Examples of commands
- A place a colleague names, with the whole text:
  runs 7 --from 55 --to 60 --format full
- Which failed runs contain a line in the model's replies, with counts. The prompt of every run holds the same instructions and examples, so a text from the prompt is found in every run; --event model (or env, harness) leaves the prompt out:
  runs --outcome failed grep -c "some text" --event model
- The same over the passed runs:
  runs --outcome ok grep -c "some text" --event model
- Where it is in one run, and who produced it:
  runs 7 grep -n "some text"
  runs 7 --event harness --format medium

# How to work
- Start from the colleagues' runs: check what each note describes at the event it names. Then look for the same thing in the other runs, failed and passed.
- The list of runs must be complete and exact; this is critical. Use grep to find candidates and read the places yourself to judge by meaning, until you have every affected run. The team will fix the problem strictly by the runs you list: a run where the problem is absent must not be in the ticket, and missing an affected run is also highly undesirable.
- A problem that shows in one run only is still a ticket: report it with that one run.
- When you are done, record one report with all the runs you found, or reject the notes; then call finish."""

FIRST = ("What the colleagues wrote:\n\n{notes}\n\n"
         "Find every run where this failure happens and record the ticket, or reject the notes.")
NOTE = "About run {run} (it failed), at event {event}:\n{description}"
EXAMPLE = 'report(description="…", runs=[{"run": 6, "steps": [41, 44], "explanation": "…"}])'
FINAL_MSG = "Limit reached, stop exploring. Record the ticket now with report, or reject the notes; then call finish."

C.HERE = os.path.abspath(a.home)
C.LAYOUT = os.path.realpath(a.view)
PO.apply_policy("final", {"BOUNCE_AFTER": None, "DRAFT_AT": None, "REMIND_EVERY": None, "FINAL_MSG": FINAL_MSG})
P.SYSTEM = SYSTEM.replace("PROGRAMS", ", ".join(sorted(C.ALLOWED))).replace("SCRATCH/", C.SCRATCH_DIR + "/")
P.first_user = lambda: FIRST.format(notes="\n\n".join(NOTE.format(**n) for n in NOTES))
P.REPORT_EXAMPLE = EXAMPLE
P.TOOLS = [P.TOOLS[0],
           {"type": "function", "function": {
               "name": "report", "description": "Record the ticket: the failure and every run where it happens. "
                                                "A later report replaces the earlier one.",
               "parameters": {"type": "object", "properties": {
                   "description": {"type": "string", "description": "The failure as it shows in the runs you found"},
                   "runs": {"type": "array", "description": "One item for each run where it happens",
                            "items": {"type": "object", "properties": {
                                "run": {"type": "integer"},
                                "steps": {"type": "array", "items": {"type": "integer"},
                                          "description": "The numbers of the events where it shows in that run"},
                                "explanation": {"type": "string", "description": "How it shows in that run"}},
                                "required": ["run", "steps", "explanation"]}}},
                   "required": ["description", "runs"]}}},
           {"type": "function", "function": {
               "name": "reject", "description": "Record that the notes are not a failure to act on.",
               "parameters": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}}},
           {"type": "function", "function": {
               "name": "finish", "description": "End the work.", "parameters": {"type": "object", "properties": {}}}}]
P.FINAL_TOOLS = [x for x in P.TOOLS if x["function"]["name"] in ("report", "reject", "finish")]


# --- вид без кода: README о логах и runs, logs/ со всеми прогонами узла ---
def build_view(name, tids):
    v = f"{C.HERE}/views/{name}"
    if os.path.lexists(v):
        shutil.rmtree(v)
    os.makedirs(f"{v}/logs")
    open(f"{v}/README.md", "w").write(README)
    for r in V.results_rows():
        V._link(f"{C.LAYOUT}/logs/run_{r['run']}.jsonl", f"{v}/logs/run_{r['run']}.jsonl")
    V._link(f"{C.LAYOUT}/logs/results.jsonl", f"{v}/logs/results.jsonl")
    if C.SCRATCH:
        os.makedirs(f"{v}/{C.SCRATCH_DIR}")
    return os.path.realpath(v)


V.build_view = build_view
V.steps_text = lambda root, tids: {}          # выжимка шагов (runs steps) фильтратору не подаётся


# --- тикет и отказ ---
def _got(x):
    t = {str: "str", int: "int", float: "float", list: "array", dict: "object", bool: "bool", type(None): "null"}.get(type(x), type(x).__name__)
    return f"{t} {json.dumps(x, ensure_ascii=False)[:60]}"


def ticket_errors(args, root):
    rows = {r["run"]: r for r in map(json.loads, open(f"{root}/logs/results.jsonl"))}
    errs = []
    d, rs = args.get("description"), args.get("runs")
    if not isinstance(d, str) or not d.strip():
        errs.append(f"description: expected a non-empty string, got: {_got(d)}")
    if not isinstance(rs, list) or not rs:
        errs.append(f"runs: expected a non-empty array of objects, got: {_got(rs)}")
        return errs
    seen = set()
    for i, it in enumerate(rs):
        if not isinstance(it, dict):
            errs.append(f"runs[{i}]: expected an object with run, steps, explanation, got: {_got(it)}")
            continue
        n, ss, ex = it.get("run"), it.get("steps"), it.get("explanation")
        if isinstance(n, bool) or not isinstance(n, int):
            errs.append(f"runs[{i}].run: expected an integer, got: {_got(n)}")
        elif n not in rows:
            errs.append(f"runs[{i}].run: no run {n} in logs/ (runs: {', '.join(map(str, sorted(rows)))})")
        elif n in seen:
            errs.append(f"runs[{i}].run: run {n} is listed twice; one item for a run")
        else:
            seen.add(n)
            k = sum(1 for _ in open(f"{root}/logs/run_{n}.jsonl"))
            if not isinstance(ss, list) or not ss or any(isinstance(s, bool) or not isinstance(s, int) for s in ss):
                errs.append(f"runs[{i}].steps: expected a non-empty array of integers, got: {_got(ss)}")
            else:
                bad = [s for s in ss if not 1 <= s <= k]
                if bad:
                    errs.append(f"runs[{i}].steps: run {n} has events 1-{k}, got: {bad[:5]}")
        if not isinstance(ex, str) or not ex.strip():
            errs.append(f"runs[{i}].explanation: expected a non-empty string, got: {_got(ex)}")
    return errs


def _ticket(run, args, res):
    st = run.st
    errs = ticket_errors(args, run.root)
    if errs:
        st["reports_rejected"] += 1
        res["rejected"] = errs
        run.rejected_now += 1
        run.since_report = -1
        if run.final_left:
            st["final_rejected"] += 1
            run.pend = True
        return "Error: the ticket was not recorded.\n- " + "\n- ".join(errs[:8]) + "\nExample: " + EXAMPLE, False
    st["reports_ok"] += 1
    run.accepted_now += 1
    st["first_report_call"] = st["first_report_call"] or st["tool_calls"]
    again = any("runs" in r for r in run.reports)
    run.reports.append({"description": args["description"].strip(),
                        "runs": [{"run": it["run"], "steps": it["steps"], "explanation": it["explanation"].strip()}
                                 for it in args["runs"]],
                        "step": st["tool_calls"], "final": bool(run.final_left)})
    res["recorded"] = len(run.reports)
    run.since_report = -1
    return (f"Recorded the ticket: {len(args['runs'])} run(s)." +
            (" It replaces the ticket recorded before." if again else "")), False


def _reject(run, args, res):
    why = args.get("reason")
    if not isinstance(why, str) or not why.strip():
        run.st["bad_call"] += 1
        res["format_fail"] = "missing_arg"
        return f"Error: reason: expected a non-empty string, got: {_got(why)}", False
    run.reports.append({"reject": why.strip(), "step": run.st["tool_calls"], "final": bool(run.final_left)})
    run.accepted_now += 1
    res["recorded"] = len(run.reports)
    run.since_report = -1
    return "Recorded: the notes are rejected.", False


_base_do_call = TL.do_call
_defer = {"n": 0}


def do_call(run, name_, raw, res):
    if name_ in ("report", "reject"):
        try:
            args = json.loads(raw) if raw else {}
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
        except Exception as e:  # noqa: BLE001
            run.st["bad_call"] += 1
            res["format_fail"] = "bad_json"
            return f"Error: could not parse the arguments as JSON ({e}). Call the tool again with valid JSON arguments.", False
        return (_ticket if name_ == "report" else _reject)(run, args, res)
    if name_ == "finish" and not run.reports and _defer["n"] < 2:
        # выхода нет: ни тикета, ни отказа. Отсутствие выхода — ошибка, а не «находок нет»: сказать, не дольше двух раз
        _defer["n"] += 1
        res["deferred"] = True
        return "Not finished: nothing is recorded yet. Call report with the ticket, or reject the notes; then call finish.", False
    return _base_do_call(run, name_, raw, res)


TL.do_call = do_call

failed = [r["run"] for r in V.results_rows() if not r["ok"]]
if a.dry:
    print(P.SYSTEM); print("-----"); print(P.first_user()); print("failed:", failed)
    sys.exit(0)
PO.apply_stand(a.stand)
SE.session("rand", len(failed), a.seed, C.TEMP, a.tag, runs=failed)
