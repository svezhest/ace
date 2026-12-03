"""F1 (03.12): фильтр — сито гипотез ревьювера. Черновик драфтера (одна поломка, найденная на одном проваленном прогоне,
«что в логе»: без места в коде и без починки) -> агентская сессия ревьювера 9B на вид со ВСЕМИ прогонами узла
(проваленные + удачные) -> находит прогоны, где именно эта поломка, и правит формулировку под них -> один report:
observation = формулировка, evidence = места по прогонам. Других тикетов фильтр не видит (автор 03.12).
Запуск из ветки ревьювера (nrhsi-wt/per-run, feature/researcher-no-anchor):
  python3 THIS --view V --draft F --tag T --home H --seed N --stand res9t7"""
import argparse, json, os, re, sys
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, prompt as P, policy as PO, views as V, session as SE   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--view", "--draft", "--tag", "--home"):
    ap.add_argument(k, required=True)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--stand", default="res9t7")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()


def draft_text(path):
    """черновик = наблюдение без служебной шапки и без строки «Code:» (тикет — «что в логе»)."""
    t = open(path).read().strip()
    t = re.sub(r"^Observation from a study[^\n]*\n+", "", t)
    t = re.sub(r"^## Observation \(problem\)\n+", "", t)
    t = re.sub(r"\n*^Code:[^\n]*(\n|$)", "\n", t, flags=re.M)
    return t.strip()


SYSTEM = """You are working in a read-only copy of a repository: the source code of an AI agent's harness (its prompts and the code that runs it) and the logs of the agent's runs on tasks. Some runs passed and some failed.

A colleague studied one failed run and wrote down what went wrong in it. Your job: find every run in logs/ where the same thing happens — the same problem, not just the same words — and describe the problem so that the description is true of all the runs you found. The colleague saw only one run, so their wording may fit it and not the others; correct it where the other runs show it differently.

# Tools
- bash(command): a read-only shell in the working directory. Programs: PROGRAMS. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written except in SCRATCH/. Long output is truncated.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in SCRATCH/.
- report(kind, observation, evidence): record the result. kind is "pattern". observation is the problem as it shows in the runs you found: what happens in the log, not how to fix it; if it shows in only some of them partly, or also in passed runs, say so. evidence is a list, one item per run where the problem shows: "logs/run_N.jsonl:LINES" or "logs/run_N.jsonl: <short quote>".
- finish(): end the work.

# The logs
- README.md describes the layout. Each line of logs/run_N.jsonl is one event; its "event" field says who produced it: "model" — the model's reply; "env" — the benchmark's output as the model received it; "harness" — a message from the harness; "bridge" — a call to the benchmark ("execute": the code it ran, with its step number; "end": how the episode ended); "prompt" — the harness's prompt before the episode (not something that happened in it). What the model says about the task is its own opinion; what happened is in the env, bridge and harness events.
- logs/results.jsonl says which runs passed and which failed.
- runs (a program in bash) reads the logs: runs steps N — one line per model call, what it sent and what came back; runs show N 40-45 — messages 40-45 (= lines 40-45 of logs/run_N.jsonl); runs grep -i "text" N M — matches with message numbers.

# Examples of commands
- Which failed runs contain a line, with counts:
  for n in $(jq -r 'select(.ok == false) | .run' logs/results.jsonl); do echo "run $n: $(grep -c 'some text' logs/run_$n.jsonl)"; done
- The same over the passed runs — a thing that happens in passed runs as often as in failed ones is not what made the failed ones fail:
  for n in $(jq -r 'select(.ok == true) | .run' logs/results.jsonl); do echo "run $n: $(grep -c 'some text' logs/run_$n.jsonl)"; done
- Who produced the matching lines (model, env, harness):
  grep -n 'some text' logs/run_7.jsonl | cut -c 1-160
  jq -r '.event' logs/run_7.jsonl | sed -n '50,60p'
- A single line can be a whole long message, longer than one command may print. Read it in parts:
  sed -n '57p' logs/run_9.jsonl | cut -c 1-3000
  sed -n '57p' logs/run_9.jsonl | cut -c 3001-6000

# How to work
- Start from the colleague's run: check what they describe in its lines. Then look for the same thing in the other runs, failed and passed.
- When you are done, record one report with all the runs you found, then call finish."""

FIRST = "What the colleague wrote about one failed run:\n\n{draft}\n\nFind every run where this problem happens, and describe it so that it fits them all."

C.HERE = os.path.abspath(a.home)
C.LAYOUT = os.path.realpath(a.view)
PO.apply_policy("final", {"BOUNCE_AFTER": None, "DRAFT_AT": None, "REMIND_EVERY": None})
progs = sorted(C.ALLOWED)
P.SYSTEM = SYSTEM.replace("PROGRAMS", ", ".join(progs)).replace("SCRATCH/", C.SCRATCH_DIR + "/")
P.first_user = lambda: FIRST.format(draft=draft_text(a.draft))

# 03.12 (F1 cycle_s2): прогоны назвал в observation, а в evidence — одна строка src/; тикет без прогонов T3 отсеивает.
# Отказ в стандартной форме по контракту из SYSTEM (evidence — по элементу на прогон), не новое правило.
from nrhsi.researcher import tools as TL   # noqa: E402
_base_errors = TL._report_errors


def _report_errors(kind, obs, ev, root):
    errs, norm = _base_errors(kind, obs, ev, root)
    if not errs and not any(re.search(r"logs/run_\d+\.jsonl", str(e)) for e in norm or ev or []):
        errs = ["evidence: no item points to a run log. Expected one item per run: \"logs/run_N.jsonl:LINES\""]
    return errs, norm


TL._report_errors = _report_errors
failed = [r["run"] for r in V.results_rows() if not r["ok"]]
if a.dry:
    print(P.SYSTEM); print("-----"); print(P.first_user()); print("failed:", failed)
    sys.exit(0)
PO.apply_stand(a.stand)
SE.session("rand", len(failed), a.seed, C.TEMP, a.tag, runs=failed)
