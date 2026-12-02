"""D2 (03.12): драфтер на решающую поломку — может ли 9B найти момент, решивший провал (а не последний или самый
заметный). Сессия ревьювера 9B T (ветка feature/researcher-no-anchor) на ОДИН проваленный прогон замороженного вида с
ключом (`researcher/views/*`, ответ — «Decisive» в `eval/key/`, модели не показывается); удачные прогоны вида тоже видны.
Один report: что случилось в решающий момент и как это привело к провалу, по логу; без починки.
Запуск из nrhsi-wt/per-run: python3 THIS --view V --run N --tag T --home H --seed S --stand res9t7"""
import argparse, os, sys
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, prompt as P, policy as PO, session as SE   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--view", "--tag", "--home"):
    ap.add_argument(k, required=True)
ap.add_argument("--run", type=int, required=True)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--stand", default="res9t7")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

SYSTEM = """You are working in a read-only copy of a repository: the source code of an AI agent's harness (its prompts and the code that runs it) and the logs of the agent's runs on tasks. One run failed; the other runs here passed.

Your job: find the moment that decided the failure of the failed run — the earliest point after which the run could no longer succeed. A run often has several mistakes, and the decisive one is not necessarily the last one or the most visible one: a run can go wrong long before its end, and what happens near the end may only follow from it. The decisive moment can be a mistake of the model, something the harness did or did not do, or a response of the environment.

# Tools
- bash(command): a read-only shell in the working directory. Programs: PROGRAMS. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written except in SCRATCH/. Long output is truncated.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in SCRATCH/.
- report(kind, observation, evidence): record the result. kind is "problem". observation: what happened at the decisive moment and how it led to the failure, as the log shows it — not how to fix it. evidence: where it shows, a list of "logs/run_N.jsonl:LINES" or "logs/run_N.jsonl: <short quote>".
- finish(): end the work.

# The logs
- README.md describes the layout. Each line of logs/run_N.jsonl is one event; its "event" field says who produced it: "model" — the model's reply; "env" — the benchmark's output as the model received it; "harness" — a message from the harness; "bridge" — a call to the benchmark (its step number; "end": how the episode ended); "prompt" — the harness's prompt before the episode (not something that happened in it). What the model says about the task is its own opinion; what happened is in the env, bridge and harness events.
- logs/results.jsonl says which runs passed and which failed. The passed runs are there for comparison.
- runs (a program in bash) reads the logs: runs steps N — one line per model call, what it sent and what came back; runs show N 40-45 — messages 40-45 (= lines 40-45 of logs/run_N.jsonl); runs grep -i "text" N M — matches with message numbers.

# Examples of commands
- Who produced the lines around a place:
  jq -r '.event' logs/run_7.jsonl | sed -n '50,60p'
  grep -n 'some text' logs/run_7.jsonl | cut -c 1-160
- Does the same thing happen in the passed runs:
  for n in $(jq -r 'select(.ok == true) | .run' logs/results.jsonl); do echo "run $n: $(grep -c 'some text' logs/run_$n.jsonl)"; done
- A single line can be a whole long message, longer than one command may print. Read it in parts:
  sed -n '57p' logs/run_9.jsonl | cut -c 1-3000
  sed -n '57p' logs/run_9.jsonl | cut -c 3001-6000

# How to work
- Go through the run from its start, not from its end. For each mistake you see, ask whether the run could still have succeeded after it.
- When you are done, record one report, then call finish."""

C.HERE = os.path.abspath(a.home)
C.LAYOUT = os.path.realpath(a.view)
PO.apply_policy("final", {"BOUNCE_AFTER": None, "DRAFT_AT": None, "REMIND_EVERY": None})
P.SYSTEM = SYSTEM.replace("PROGRAMS", ", ".join(sorted(C.ALLOWED))).replace("SCRATCH/", C.SCRATCH_DIR + "/")


def first_user():
    (n, txt), = P.STEPS_TEXT.items()
    return (f"Find the moment that decided the failure of run {n}. Here is the run step by step, as runs steps {n} "
            f"prints it:\n\n{txt.rstrip()}\n\nRecord one report, then call finish.")


P.first_user = first_user
if a.dry:
    from nrhsi.researcher import views as V
    P.STEPS_TEXT = {a.run: "(steps)"}
    print(P.SYSTEM); print("-----"); print(first_user()); sys.exit(0)
PO.apply_stand(a.stand)
SE.session("rand", 1, a.seed, C.TEMP, a.tag, runs=[a.run])
