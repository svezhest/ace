# Adding a benchmark

A benchmark is a folder `benches/NAME/`. The method learns everything about it from there; no other code names a
benchmark. ScienceWorld was added this way: one file for the game, a runner, a starting harness and the check
against the original.

```
benches/NAME/
  bench.json      {"task_protocol": "reply" | "code" | "action"}
  README.md       what a role is told about src/ and logs/ of a node
  splits.json     {"train": [task, …], "val": […], "test": […]}; a graph measures on train only
  make_splits.py  how splits.json was made from the benchmark's own data
  runner/run.py   runs a harness on tasks and writes the logs
  start/          what makes the common harness this benchmark's: harness.patch, the prompts
  task/           the benchmark's side of an episode, if it is not a service of its own
  .venv/          the environment of the runner (not in git)
```

## 1. The task and its protocol

A harness never talks to the benchmark directly: `src/bridge.py` does, and the harness may not edit it. What goes
through the bridge decides the protocol, and the protocol decides how recorded runs are replayed for the evaluator
(`nrhsi/replay/tasks.py`):

- **`reply`** — the model's reply goes to the task as it is, tool calls included, and the task answers with chat
  messages. ALFWorld. The task is an object with `start()`, `interact(reply)` — both return
  `{"messages", "status", "finish"}` — `end_of(status)`, `won()`, `close()`: see `benches/alfworld/task/fixture.py`.
- **`code`** — the harness takes code out of the reply and the task runs it and returns what it printed. AppWorld.
- **`action`** — the harness takes an action out of the reply, a line of text, and the task answers with a text.
  ScienceWorld: see `benches/scienceworld/task/game.py`, 60 lines over the simulator.

A benchmark with the `reply` protocol reuses `benches/common/reply/` whole: the episode, the model client, the
event log. In the other two the task is sent a text and answers with a text; they share the event log of such a
task, `benches/common/text/events.py`, and have a runner and a model client of their own
(`benches/appworld/runner/`, `benches/scienceworld/runner/`), built from what every protocol shares
(`benches/common/episode.py`, `benches/common/events.py`).

## 2. The runner

`runner/run.py` gives `benches/common/runner.py` a function `play(job)`: one episode of the harness in
`job["src"]` on `job["task"]`, returning `{"run", "ok", "reason", "events", "meta"}`. The common part picks the
tasks of a measurement, runs every episode in a process of its own, checks the stand and writes the files:

```
OUT/src/                    the harness that ran
OUT/logs/run_N.jsonl        the events of run N
OUT/logs/results.jsonl      {run, ok, reason} per run
OUT/summary.json            {"ok", "n", "wall_sec"}
```

For the `reply` protocol the whole runner is:

```python
def play(job):
    from benches.NAME.task import fixture
    from benches.common.reply import episode
    return episode.play(job, fixture.Task(job["task"]))

if __name__ == "__main__":
    runner.main("NAME", play)
```

`runner.main` also takes `draw` when the tasks of a measurement are not a plain random sample (ScienceWorld
spreads them evenly over the task types) and `prepare` / `job_fields` when an episode needs files of its own
(AppWorld).

The event log is what every role reads, so its form is fixed (`benches/common/events.py`): event 1 is the prompt;
`model` is a reply exactly as the model returned it; `env` is a message of the task; `bridge` is a call through
the bridge; `harness` is anything the harness itself did to the conversation. A harness that rewrites a reply or
drops it must show up as a `harness` event — the roles reason about the harness from these.

## 3. The starting harness

A starting harness is made layer by layer, each layer a `harness.patch` and the files it adds:

1. the common template, `benches/common/template/`: the agent loop, the hooks and their types;
2. what the benchmarks with the same protocol share, `benches/common/PROTOCOL/start/` (there is one for `reply`):
   the tool `take_action`, the bridge's `Episode` over a chat task, the prompts for a reply without a usable call;
3. the benchmark's own `start/`: `STEP_LIMIT` and what `bridge.py` says about the task, how the task lists its
   actions, `starting_prompt.md`.

Keep the benchmark's patch to what the benchmark needs: how its task is spoken to and what its prompt says.
`bridge.py` must expose `Episode` with `start`, `send`, `steps`, `finished`, `end`, and `STEP_LIMIT`.

Take the agent the benchmark was published with, and nothing of your own inside an episode: the root of a graph
is then the published baseline. Show it with a `benches/NAME/original.py` next to the benchmark — the original at a
fixed commit and the starting harness play the same tasks against one scripted model (`benches/common/scripted_model.py`),
and what they ask the model is compared call by call (see `benches/appworld/original.py`, or
`benches/scienceworld/original.py`, where the original is run by its own published command).

To see the harness a graph would start from:

```
python3 -c "from nrhsi.bench import Bench; Bench('NAME').start_harness('/tmp/NAME_start')"
```

## 4. README.md of the node

`benches/NAME/README.md` is copied into every node. It is the only description of `src/` and `logs/` the roles
get: which files are the harness and which are not theirs to edit, what the events of a log are, what the step
limit counts. Write it for a reader who has never seen the benchmark; start from the README of the benchmark
with the same protocol.

## 5. The stand profile

Add the benchmark's section to `executor` in the profiles of `stands/`: the generation parameters the harness
being improved is called with (temperature, max_tokens, a seed if the benchmark's own agent sets one).

## 6. Check

```
benches/NAME/.venv/bin/python benches/NAME/runner/run.py --view DIR_WITH_SRC --out runs/try --tag try --stand STAND --n 4
python3 -m nrhsi.graph NAME --out runs/NAME_try --stand STAND --tasks 8 --cycles 1
```

The first shows that episodes run and the logs read well (`runs/try/logs/`; in `runs/try`, `nrhsi/sandbox/bin/runs` prints
them the way the roles see them). The second goes through one whole cycle on a small measurement.
