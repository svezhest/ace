# NRHSI

A method that lets a language model improve the harness of an agent that runs on that same model.

The harness is the code and the prompts around the model: the agent loop, the hooks, the system prompt. The method
keeps a **graph of harness versions**. It measures a version on a benchmark, reads the failed runs, turns what went
wrong into tickets, lets the model fix each ticket on a branch until an evaluator accepts the change, merges the
accepted branches and starts again from the merged version. Every role in this loop is the model itself; the code
only moves files, keeps the limits and runs git.

```
                 ┌────────────────────────── a cycle ───────────────────────────┐
  develop ─► measure ─► expand ─► child ─► measure ─► expand ─► …  ─► 4 leaves ─► merge ─► develop
                          │
                          ├─ drafters     read 3 failed runs, write down findings
                          ├─ filtrator    one finding  ─► a ticket, or a rejection
                          ├─ writers      one ticket   ─► a change of src/   (a chain of up to 3)
                          └─ evaluator    one change   ─► Ok / Failed, on replays of the recorded runs
```

## The method

A **node** is a commit of `src/` in the graph's own git repository. Measuring a node runs its harness on 40 tasks
of the benchmark; the logs of those runs, next to `src/`, are everything the roles see of the node.

| step | who | what it gets | what it leaves | code |
|---|---|---|---|---|
| measure | the benchmark's runner | `src/` of a node | `logs/`, the score | `nrhsi/graph/measure.py`, `benches/` |
| draft | drafter, one per failed run | one failed run | findings: an event of the run and what went wrong there | `nrhsi/agents/drafter.py` |
| filter | filtrator, one per finding | the finding, all runs, a read-only shell | a ticket (the problem and the runs that show it) or a rejection | `nrhsi/agents/filtrator.py` |
| write | writer, a chain per ticket | the ticket, `src/` on the ticket's branch, the runs, a shell, `edit`, `check` | a change of `src/` | `nrhsi/agents/writer.py` |
| evaluate | evaluator, on every `check` | the change and what it does to the recorded runs when they are replayed | Ok or Failed, with the reason | `nrhsi/agents/evaluator.py`, `nrhsi/replay/` |
| merge | merger, one per branch | develop with a branch merged by git, conflicts and all | `src/` that parses and has no conflict markers | `nrhsi/agents/merger.py`, `nrhsi/graph/merge.py` |

A change the evaluator accepts becomes a child node. A node gets at most 2 children. When a cycle has 4 leaves, or
fewer and no node left to expand, the leaves are merged into develop: the best one first, as it is, every next one by
git and a merger session with up to 3 independent attempts. The merged develop is measured and is the root of the
next cycle.

The evaluator never runs the benchmark. It replays the recorded runs of the node on the changed harness, the
recorded replies standing in for the model, and is shown where each replay departs from its record.

All roles are subclasses of one agent (`nrhsi/agents/`): `BasicAgent` asks a model and parses the reply,
`MultiStepAgent` is the loop of turns with tools, limits and a final phase, `ShellAgent` adds the sandboxed shell,
`EditingAgent` a work copy of `src/` with the `edit` tool. The instructions of a role — its system prompt, its first
message, the notes of the harness, the descriptions of its tools — are in `nrhsi/prompts/`; what a tool answers is
next to the tool.

## A graph starts from the benchmark's own agent

The starting harness of a benchmark is the agent the benchmark was published with, not one written for the method.
The score of the root is then the published baseline on the stand's model, and what a graph gains is counted from
there. The stand has no rule of its own inside an episode: an episode ends when the benchmark ends it.

Each of these is shown by code, against the original at a fixed commit and without calling a model:

| benchmark | the original | what `benches/NAME/original.py` shows | what is not the original's |
|---|---|---|---|
| `appworld` | the ReAct agent of AppWorld, `simplified_react_code_agent`, at [`42b5bcf`](https://github.com/StonyBrookNLP/appworld/tree/42b5bcf3cd334fee33f0c37c02070a9f5807add5) | `starting_prompt.md` is the agent's prompt file byte for byte. The original agent and the starting harness play the same task against the same scripted model: they ask the model the same call by call, and AppWorld evaluates what they did the same. The loop of an episode is AppWorld's own `Agent.solve_tasks`, the harness standing where the agent does | nothing in an episode |
| `alfworld` | the baseline of Harness-R1 at [`2b3f125`](https://github.com/DeepExperience/Harness-R1/tree/2b3f125710ed14ea8a863e6b39a2eb9951cc7181): the ALFWorld task of AgentBench at [`d1e4a10`](https://github.com/THUDM/AgentBench/tree/d1e4a10db08c87075c78972e48ecc182be03e2d5), played with Harness-R1's parameters | the files of the task are AgentBench's byte for byte; the tool and the system prompt are the task's. The task talking to a scripted model directly and the starting harness on the same game ask the model the same call by call and end the same. The steps of an episode and the sentence after a reply without a tool call are read from Harness-R1's copy of AgentBench | nothing in an episode. Against AgentBench as published the baseline differs in those two: 50 steps an episode (AgentBench: 20) and the sentence the model is told after a reply without a tool call |
| `scienceworld` | the zero-shot agent of TALES at [`fdbdf2b`](https://github.com/microsoft/tale-suite/tree/fdbdf2beea278f62b73ae468de00316a480de77b): the code TALES's experiments were run on, with the fix that lets its agents load | `starting_prompt.md` is the agent's `SYSTEM_PROMPT`. TALES itself, run by the command of its own script — the zero-shot agent in conversation mode, 100 steps a game — and the starting harness play the same game against the same scripted model: they ask the model the same call by call, and the game ends the same: the highest score, the steps, the times it started again | nothing in an episode |

```
benches/appworld/.venv/bin/python benches/appworld/original.py [--experiment FOLDER]
benches/alfworld/.venv/bin/python benches/alfworld/original.py [--node FOLDER]
benches/scienceworld/.venv/bin/python benches/scienceworld/original.py [--games N]
```

By default the scripted model says a few lines made to reach the corners of the loop: a reply without code or
without a tool call, two blocks of code, an unfinished block, broken arguments, an error, a repeated action, an
episode that never finishes. With the option it says what a real model said:

| benchmark | the lines of the model | episodes the same | calls of the model |
|---|---|---|---|
| `appworld` | what Ornith 1.5 9B answered the original agent on the 57 tasks of AppWorld's dev set (`--experiment`, an experiment made by AppWorld's own `appworld run`) | 57 of 57, with the 12 successes of the original's evaluation | 1,794 |
| `alfworld` | what Ornith 1.5 9B said in the 40 runs of the root of `graph2_alf` (`--node`) | 40 of 40 | 1,283 |
| `scienceworld` | the scripts on 10 games, 3 scripts a game (`--games 10`) | 30 of 30 | 1,844 |

For ScienceWorld the scripts have the simulator's own solution of the game in them, alone and after a failed
task, so a game is played to the full score and through a restart; the games are test variations, the only ones
TALES plays at that commit, and no real model has played them. The simulator is ScienceWorld 1.3.0, which shows
a game the same way every time. With 1.2.3, the version on PyPI, the order in which the objects of a room are
listed changes from process to process, and no two plays of a game can be compared: of 9 games 3 to 6 were the
same call by call.

Three things outside an episode differ from how the benchmarks are reported. A node is measured on a sample of the
benchmark's train tasks, never on its test set, and counts the tasks done in full — in ScienceWorld the games
that reached the full score, where TALES reports the mean highest score — so a score of a node is not a
leaderboard number. And the original
client of AppWorld puts on the wire fields that say nothing to the model — the fields of an earlier reply it left
null, and a mark on the last message for providers that cache prompts — which the method's client does not send.
And how the model is sampled in an episode — the temperature, the seed, the length a reply may reach
(`max_tokens`) — belongs to the stand and is read from its profile, `executor` in `stands/NAME.json`: on
`gigachat4` a reply ends at 4,096 tokens on every benchmark, on `ornith9b` at 4,096 on ALFWorld, at 100 on
ScienceWorld (the limit TALES's agent sets) and nowhere on AppWorld.

## Layout

```
nrhsi/
  agents/     the roles: basic → multistep → shell → editing; drafter, filtrator, writer, merger, evaluator
  graph/      the loop: graph (state, cycles), measure, expand, merge, sessions (roles as processes), repo (git)
  replay/     a recorded run replayed on a changed harness, and what the evaluator is told about it
  sandbox/    the shell of the roles: listed programs only, nothing written outside scratch/, "/" is the node;
              programs/runs — the program the roles read the runs with
  source/     src/ of a harness: edit, lint, check, strip
  prompts/    every text a role is given, by role
  bench.py  stand.py  tickets.py  runs.py  git.py
benches/
  common/     what all benchmarks share: the runner, an episode and its event log, the model client,
              the harness template, and what the benchmarks with one task protocol share (reply/, text/)
  alfworld/  appworld/  scienceworld/     README.md, bench.json, splits.json, make_splits.py, runner/, start/,
                                          task/ (the task side of an episode, where the benchmark has no server)
stands/       stand profiles: the model and how every role calls it; what starts the stand
docs/         add-bench.md, results.md
```

## Setup

The method runs on macOS: the roles' shell is confined with `sandbox-exec`, and git is the one of the Command Line
Tools (`/Library/Developer/CommandLineTools`). The measurements in `docs/results.md` ran the method under
Python 3.14 and gave the roles' shell Python 3.11.

```
pip install -r requirements.txt                    # jsonschema checks tool calls, pyflakes writes the notes of edit
python3 -m nrhsi.sandbox.setup /path/to/python3    # builds nrhsi/sandbox/bin: the python3 of the roles' shell
```

**A stand** is a model behind an OpenAI-compatible `/v1/chat/completions`, described by a profile in `stands/`.
Every run checks the live stand against its profile before the first call.

- `ornith9b` — Ornith 1.5 9B served on this machine; `stands/ornith9b.sh` starts the worker and both gateways.
- `gigachat4` — GigaChat-4 at cloud.ru through a local proxy. Put the key into `~/.config/nrhsi/cloudru.key` and
  start `python3 stands/giga_proxy.py --port 8190 --log runs/proxy.jsonl`.

For another model copy a profile: the model's name, the port, the generation parameters of the harness (`executor`,
per benchmark) and of the roles (`agent`, with `filtrator` and `evaluator` sampled on their own).

**A benchmark** runs in an environment of its own, `benches/NAME/.venv`, with `requests` and:

| benchmark | packages | data |
|---|---|---|
| `alfworld` | `alfworld` 0.4.2, `textworld` 1.7.0, `agentrl-worker` 0.4.0 and what the AgentBench task imports (`openai`, `nltk`, `pyyaml`, `numpy`); Python 3.11 | the game files of ALFWorld release 0.2.2 (`json_2.1.1`) in `benches/alfworld/data/alfworld`, or `$ALFWORLD_DATA` |
| `appworld` | nothing more: AppWorld runs in its own checkout with its own environment, `$APPWORLD_DIR` (default `~/Projects/appworld`) | AppWorld's `data/` in that checkout |
| `scienceworld` | `scienceworld` 1.3.0 (needs Java), installed from its repository, `pip install git+https://github.com/allenai/ScienceWorld@e8216d6`: PyPI has 1.2.3. For `original.py` also what TALES's zero-shot agent imports: `llm` 0.31 (TALES at that commit does not run on 0.32 and later), `gymnasium`, `numpy`, `pandas`, `wandb`, `tiktoken`, `transformers`, `tenacity`, `termcolor`, `tqdm` | comes with the package |

## Running a graph

```
python3 -m nrhsi.graph appworld --out runs/my_graph --stand gigachat4
```

| option | default | |
|---|---|---|
| `--tasks` | 40 | tasks in one measurement |
| `--seed` | 1 | the seed of everything random: the tasks of a measurement, the runs the drafters read, the order of findings, the leaves that are merged, the sampling of the roles |
| `--cycles` | 99 | cycles to go through |
| `--workers` | 2 | tasks measured at the same time |
| `--harness` | the starting harness of the benchmark | the folder of the harness a new graph starts from, e.g. `src/` of a node of another graph |

`runs/my_graph/` then holds `graph.json` (the state, saved after every step), `repo/` (the git repository of the
harness versions), `nodes/ID/` (a node as the roles see it: `README.md`, `src/`, `logs/`), `nodes/ID.review/` and
`nodes/ID.write/` (the sessions of the roles, a log per session), `tickets/`, `merge/`.

A file `runs/my_graph/STOP` ends the graph before its next session. The same command continues a stopped graph
from its state: finished sessions are not run again.

To measure one harness by hand:

```
benches/alfworld/.venv/bin/python benches/alfworld/runner/run.py --view DIR_WITH_SRC --out runs/one --tag one --stand ornith9b --n 40 --seed 5
```

## More

- [`docs/add-bench.md`](docs/add-bench.md) — what a benchmark consists of and how to add one.
- [`docs/results.md`](docs/results.md) — the roots of the cycles of the graphs run so far, on train tasks, and
  the last roots of three graphs against their starting harnesses on test tasks. **Test tasks were run once a side.**
