"""Рабочий каталог сессии: work/<tag>/ = README.md, src/ и logs/ вида + tests/orig_src; профиль песочницы,
хэш дерева, diff копии с видом."""
import glob
import hashlib
import os
import re
import shutil
import subprocess

from .cfg import F
from . import cfg as C

SMOKE_README = ("- `tests/smoke.py` — a smoke test: runs src/harness.py with a stub benchmark and a stub model (not the "
                "benchmark) and prints what the harness adds to the conversation after which model reply, or the error. "
                "Run it with `python3 tests/smoke.py`.\n")


RERUN_README = """- `tests/rerun.py` — replays the runs recorded in `logs/` on the current `src/`. The model's replies and the task's messages are taken from the log, so neither the model nor the benchmark is called. As long as what the harness gives the model and the task is the same as in the log, the log still describes the run; at the first place where it differs, the replay of that run stops: from that point on the rest of the log no longer applies, and what the model would do next is not known. `python3 tests/rerun.py` says for each run what the harness did at that place in the log and what it does now, the passed runs first; "goes exactly as in the log" (or `no changes`) means that in those runs the current `src/` gives the model and the task exactly what the log has. `python3 tests/rerun.py N` shows run N in detail, with the line of `logs/run_N.jsonl`: `-` what the log has there, `+` what the harness does now, and the hooks whose answer changed compared with `src/` as it was at the start (a copy of it is in `tests/orig_src/`). An example, from the harness of another agent, where a hook was added that says "foobar" when the observation has both "foo" and "bar" in it:
```
$ python3 tests/rerun.py
9 runs replayed on your src/. 6 go differently from the log: 2 passed runs and 4 failed runs. 3 go exactly as in the log. Each run is replayed up to the first place where the harness does something different from the log; what the model would do after that is not known: the replay only has the model's replies from the log.

Passed runs (in the log the task was solved). 2 of them now go differently:
- run 6, model call 12. Now the harness gives the model a message that the log does not have here: "foobar" This message comes from the hook on_observation; with the original src/ the hook returned None here.
- run 8, model call 30. The same as run 6: now the harness gives the model a message that the log does not have here.
- runs 5, 9. Go exactly as in the log.

Failed runs. 4 of them now go differently:
- run 1, model call 12. The same as run 6: now the harness gives the model a message that the log does not have here.
- run 3, model call 17. The same as run 6: now the harness gives the model a message that the log does not have here.
- run 4, model call 17. The same as run 6: now the harness gives the model a message that the log does not have here.
- run 7 (model call 30). The same as run 6.
- run 2. Goes exactly as in the log.
$ python3 tests/rerun.py 3
run 3 (failed): diverges at model call 17 (event 52): what the model sees differs from the log
  - assistant: The foo is next to the bar, I will take the foo. | act: take foo
  + user: foobar
  hook on_observation at model call 17: {"message": "foobar"} (was None)
```
"""

READ_FAILED = "  - Read the failed runs; the passed runs are there for comparison and grep.\n"

RUNS_README = """- `runs` — a program that prints the runs recorded in `logs/`. A run is a list of events in the order of time: one event is one line of `logs/run_N.jsonl`, and its number is the field `n` of that line. Each event has a kind: `prompt` — event 1: everything the model got before its first reply, printed in parts under the number 1 (the fields of the event and the tools given to the model, if there are any, then its messages one by one); `model` — a reply of the model; `env` — what the task answered; `harness` — a message the harness added; `bridge` — a record of a call through the bridge, not a message. A message also has the role it was sent with.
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
  The prompt is event 1; the tools given to the model and each of its messages are lines with this number:
```
$ runs 6 --to 2
1 prompt tools | {"type": "function", "function": {"name": "run_tool", "description": "Run one of… (+162 chars)
1 prompt system | You work with the files in /data. Use the tool run_tool.
1 prompt user | How many csv files are there?
2 model assistant | I will list the files.⏎tool call run_tool: {"name": "ls", "args": {"path": "/data"}}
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


def runs_py():
    """bin/runs_steps (прежняя runs: steps / show) — как tests/runs.py в копию оценщика (review.full_and_work): по ней
    собираются шаги его входа. У писателя с 03.12 — программа runs (bin/runs), в его копии tests/runs.py нет."""
    from .. import plain
    src = open(os.path.join(os.path.dirname(C.SMOKE), "..", "bin", "runs_steps")).read()
    src = plain.strip(src.split("\n", 1)[1])[0]       # без строки запуска, комментариев и докстрингов
    for cmd in ("show", "grep", "steps", "--help"):
        src = src.replace(f"runs {cmd}", f"python3 tests/runs.py {cmd}")
    return src.replace('"""runs — the run logs', '"""python3 tests/runs.py — the run logs')


RERUN_AT_README = """`python3 tests/rerun.py N --at K` replays run N on the current `src/` up to model call K and shows, for the step just before it, the lines of the log and every call of a function in `src/harness.py` and `src/hooks.py`, with the values it got and returned: the values the harness really has at that point of the run. An example, from the same other agent:
```
$ python3 tests/rerun.py 3 --at 17
run 3 (failed), before model call 17 (event 52):
  the log just before it:
    assistant: I will look in the box. | act: open box
    tool: The box is open. In it you see a foo and a bar.
  calls of the functions in src/harness.py and src/hooks.py, with the values they got and returned:
    harness.make_ctx({'observation': 'The box is open. In it you see a foo and a bar.'}, {'actions': [... 12 more, 'go to box', 'open box']}) -> {'observation': 'The box is open. In it you see a foo and a bar.', 'step': 16, 'history': {'actions': [... 12 more, 'go to box', 'open box']}}
    harness.call_hook('on_observation', <same as above>) -> {'message': 'foobar'}
      hooks.on_observation(<same as above>) -> {'message': 'foobar'}
```
"""

RERUN_PY = """\"\"\"Replays the runs recorded in logs/ on src/; see README.md.\"\"\"
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import rerun_core as R  # noqa: E402

logs = os.path.join(ROOT, "logs")
args = sys.argv[1:]
if "--at" in args:
    i = args.index("--at")
    try:
        at, args = int(args[i + 1]), args[:i] + args[i + 2:]
    except (IndexError, ValueError):
        sys.exit("usage: python3 tests/rerun.py N --at K  (K: the number of a model call in run N)")
    if len(args) != 1:
        sys.exit("usage: python3 tests/rerun.py N --at K  (one run N)")
    t = R.worker(BENCH, os.path.join(ROOT, "src"), logs, args, at)
    if args[0] not in t:
        sys.exit(f"no run {args[0]} in logs/")
    print(R.report_at(args[0], t[args[0]], os.path.join(logs, f"run_{args[0]}.jsonl"), at,
                      bool(R.results(logs).get(args[0], {}).get("ok"))))
    sys.exit(0)
new = R.worker(BENCH, os.path.join(ROOT, "src"), logs)
old = R.worker(BENCH, os.path.join(HERE, "orig_src"), logs)
runs = args or list(new)
missing = [r for r in runs if r not in new]
if missing:
    sys.exit(f"no run {', '.join(missing)} in logs/; the runs are {', '.join(new)}")
print(R.report(new, old, R.results(logs), runs, detail=bool(args)))
"""


WORK_MTIME = 1793491200   # 2026-11-01 00:00 UTC


def tool_run(run, name, args=""):
    """python3 tests/<name>.py (rerun | smoke) в песочнице копии -> (ok, вывод с обрезкой, вывод целиком)."""
    ok, out, full, _, _ = F.bash_output(f"python3 tests/{name}.py{args}", run.root, run.prof)
    return ok, out, full


def build_work(bench, tag):
    """Рабочая копия вида: README.md (+ описание runs), src/, logs/, tests/orig_src."""
    C.BENCH = bench
    view, v = C.VIEWS[bench], f"{C.HERE}/work/{tag}"
    if os.path.lexists(v):
        shutil.rmtree(v)
    os.makedirs(f"{v}/tests")
    readme = open(f"{view}/README.md").read()
    assert readme.count(READ_FAILED) == 1   # 4.11, автор: писатель сначала доверяет коллеге (строка — для ревьювера)
    readme = readme.replace(READ_FAILED, "").rstrip("\n") + "\n"
    with open(f"{v}/README.md", "w") as f:
        f.write(readme + RUNS_README)   # 13.11: без rerun и smoke — вердикт даёт оценщик; 03.12 (RN): runs — программа
    shutil.copytree(f"{view}/src", f"{v}/src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(f"{view}/src", f"{v}/tests/orig_src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(f"{view}/logs", f"{v}/logs")
    # 13.11 (автор): rerun и smoke в копии нет — вердикт по правке даёт оценщик на finish (nrhsi/editor/review.py)
    for p in glob.glob(f"{v}/src/*"):
        assert os.stat(p).st_nlink == 1, p          # копия, не жёсткая ссылка
    for d, dirs, files in os.walk(v, topdown=False):    # время файлов одно на все сессии: ls -la не разводит пары
        for x in files + dirs:
            os.utime(os.path.join(d, x), (WORK_MTIME, WORK_MTIME), follow_symlinks=False)
    for x in (v, os.path.dirname(v)):                    # и «..» копии: work/ свой у каждой сессии
        os.utime(x, (WORK_MTIME, WORK_MTIME))
    return os.path.realpath(v)


def make_profile(root, tag):
    p = f"{C.HERE}/work/.sb_{tag}_{os.getpid()}.sb"
    with open(p, "w") as f:
        f.write(F.profile_text(root))
    F._PROFILES.append(p)
    os.utime(os.path.dirname(p), (WORK_MTIME, WORK_MTIME))   # 6.11: профиль пишется в work/ — «..» копии снова одно время
    return p


def tree_hash(d):
    h = hashlib.sha256()
    for p in sorted(glob.glob(f"{d}/**/*", recursive=True)):
        if os.path.isfile(p) and "__pycache__" not in p:
            h.update(os.path.relpath(p, d).encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()[:16]


def diff_src(bench, root):
    r = subprocess.run(["diff", "-ruN", "-x", "__pycache__", f"{C.VIEWS[bench]}/src", f"{root}/src"],
                       capture_output=True, text=True)
    out = r.stdout.replace(C.VIEWS[bench] + "/", "a/").replace(root + "/", "b/")
    return re.sub(r"(?m)^((?:---|\+\+\+) [ab]/\S+)\t.*$", r"\1", out)   # без времени файлов: одна сессия — один diff
