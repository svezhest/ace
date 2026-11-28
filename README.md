# NRHSI — self-improvement of an LLM agent's harness by the model itself

The harness is everything around the model except its weights: prompts, the agent loop code, hooks. Here a small
model (Ornith-1.5-9B) improves its own harness without a stronger teacher: it reads its own failed runs, edits the
code and prompts, and the new variant is measured on fresh tasks.

A small model often proposes bad edits. Greedy search (as in Self-Harness: an accepted edit immediately becomes the
new base, decided on 2 attempts) locks such edits in. NRHSI uses a tree instead: a good variant stays a growth
point, a bad child does not move it, and the next edit is taken from the same node's pool.

The method has no measured gain of its own yet. The trees of Oct 31 – Nov 2 gained on ALF train, but the gain did not
hold on val. Since Nov 3 the method is being debugged component by component: the writer, the edit evaluator inside
its loop, and the reviewer. Goal since Nov 19: 9B with thinking (T) catches up with 27B without thinking (NT) in every
role. Where each topic stands and how solid it is: [docs/MAP.md](docs/MAP.md); tasks: [docs/TASKS.md](docs/TASKS.md).
The docs and the lab journal are in Russian.

## Loop

```
node (src/) ── measure: M fresh random tasks ──> ok share + run logs
   │
   └─ reviewer: one session per failed run (the run's steps in the first message) -> report (observations)
        └─ writer: observation -> edit(path, old, new) on a copy of src/
             └─ finish -> evaluator: Ok / Failed with the place it breaks; Failed goes back to the writer
                  └─ candidate in the node's pool
                                                                         │
next node = measured candidate from the pool of the node with the best ok share  <───┘
```

The reviewer (called "researcher" in the code and in older journals, `nrhsi/researcher/`) and the writer ("editor",
`nrhsi/editor/`) are the same model acting as a coding agent: read-only bash, their own tools (`report` / `edit`),
`finish`. The evaluator is a set of separate model calls without tools: one for the edit's logic (a block per
affected run, re-run after the prompt) and one for the prompt (everything the model receives before step 1, before
and after the edit: a goal instead of a prohibition, no task details). The writer receives the evaluator's verdict
as is, instead of a mechanical "Ok" after smoke.

## Layout

The method's code is in `nrhsi/`; the other directories are the stand: benchmarks, role launchers, run and session
data (`logs/`, `views/`, `work/`, `out/`, `runs/` are outside git).

| where | what |
|---|---|
| `nrhsi/tree.py` | the method's loop: measurement (bench runner), review, edits, pool, node choice; `python -m nrhsi.tree` |
| `nrhsi/researcher/` | reviewer: prompt and policies (`cfg`, `prompt`, `policy`), session view and run steps for the first message (`views`), sandbox and command parsing (`sandbox`, `check`, `notes`), tracking of reads and report references (`trace`, `evidence`), loop (`state`, `context`, `tools`, `turn`, `phase`, `nudge`, `session`), transport (`model`); `python -m nrhsi.researcher` |
| `nrhsi/editor/` | writer: prompts and tools (`prompt`, `schema`), input (`inputs`), `src/` copy and diff (`work`), `edit`, pyflakes (`lint`), finish gate (`gate`), edit evaluator on finish (`review`; input layout and judge in `probes/1112/ev_input.py`, `ev_judge.py`), loop (`state`, `tools`, `turn`, `phase`, `session`, `cli`); `smoke/<bench>.py` is the copy's `tests/smoke.py`; bash and transport come from the reviewer; `python -m nrhsi.editor` |
| `nrhsi/plain.py` | a view without comments and docstrings in `src/*.py` and with a minimal README; code behaviour unchanged |
| `nrhsi/facade.py` | shared interface of a role package: `package.NAME` reads and writes the name in its owning module (stubs, `--set`) |
| `nrhsi/bin/` | sandbox programs: `runs` (run logs: list, `runs steps N` prints a run step by step), `python3` |
| `nrhsi/site/` | `sitecustomize.py`: "/" is the session directory root for python3 in the sandbox too |
| `start/` | starting harness: `template/` (agent loop, empty hooks) + `<bench>.patch` + `<bench>/` (prompts, `bridge.py`) + `<bench>.README.md` (README for the model); built by `tools/make_start.py` |
| `tools/` | `make_start.py` builds the starting `src/` or a node view (`--view`); `to_events.py` converts old chat logs into event logs |
| `alfworld/`, `appworld/` | benchmark: `runner/` (measures `src/` on tasks: model, budget, event logs, `run.py --out`), `tests/test_harness.py` (harness and runner on a model stub; `HARNESS_SRC` checks an edited copy), `tools/` (splits, log replay, upstream comparison), `splits.json`, `bench/` (ALFWorld: the AgentBench task as is + `fixture.py`), `view_v3/` (current view: README.md + src/ = start, logs/ outside git), `views_e3/` (experiment node views), `JOURNAL.md` |
| `researcher/` | reviewer stand: `fsr.py` (launcher: sessions in `researcher/logs`, `researcher/views`, default view `alfworld/view_v3`), `analyze.py`, `show_run.py` (session and run inspection), `JOURNAL.md` |
| `editor/` | writer stand: `replay.py`, `replay_cmp.py` (replay a recorded session without the model and compare two replays), `fork.py`, `roll.py`, `fork_check.py` (fork a recorded session at turn T and roll it out through the harness), `rerun.py` (where an edited `src/` diverges from recorded runs), `val_edit.py` (measure an edit on val), `tests/`, `JOURNAL.md`; sessions in `editor/logs`, `out`, `work` (outside git) |
| `stand.py`, `stands/` | stand profile: the single source of model and generation settings; the live stand is checked against the profile before a run |
| `probes/<MMDD>/` | probe scripts: evaluator inputs, labeling, stand launchers (`1119/stand9q.sh`, `1120/stand27c.sh`) |
| `docs/` | [MAP](docs/MAP.md) (topic map) → [method](docs/method.md), [writer](docs/writer.md), [writer.evaluator](docs/writer.evaluator.md), [reviewer](docs/reviewer.md), [bench](docs/bench.md); lab journal in `docs/lab/` (one file per probe, index [INDEX](docs/lab/INDEX.md)); GPU ownership: [gpu.md](docs/gpu.md); journals before Nov 10: NIGHT-\*, DIARY-\*, LAB-\* |

## Running

Requires macOS (`sandbox-exec`, python3 from Command Line Tools), a model behind an OpenAI-compatible API (address
and generation from `stands/<name>.json`, `--stand`), ALFWorld (`alfworld/.venv`, games in `ALFWORLD_DATA`, default
`alfworld/data/alfworld`) and/or AppWorld (`appworld/.venv`; the AppWorld repository with data and venv in
`APPWORLD_DIR`, default `~/Projects/appworld`).

```
cd alfworld && .venv/bin/python runner/run.py --view view_v3 --n 40 --seed 1 --tag base   # measure -> runs/base, logs in view_v3/logs
python3 -m nrhsi.researcher --home H --view V --runs 11 --policy final --stand res9t --seed 1 --tag r11   # reviewer on run 11
python3 -m nrhsi.editor --home editor --bench alf --input-text obs.md --stand res9t --seed 1 --tag e1   # writer + evaluator -> editor/out/e1.diff
python3 -m nrhsi.tree alfworld --out runs/tree1 --m 40 --k 5 --s 3 --children 10 --lint editor/lint
```

`--runs` with a single run gives a session about that run: the first message is the task statement plus the output of
`runs steps N`. Without `--runs`, the reviewer gets K random failures (`--k`, `--seed`). On every finish with a
changed `src/` the writer hands the edit to the evaluator; the evaluator reads the same observation file as the
writer, so the writer's input is `--input-text`. The `--input` option (reviewer session reports by tag) is not yet
wired to the evaluator. Bench tests: `cd alfworld && .venv/bin/python -m pytest -q tests` (same in `appworld`).

## What remains

**Calibration**: bring a component to working well. **Ablation**: compare variants in the thesis.

| component | state | next |
|---|---|---|
| reviewer: mechanics | 40-call limit, a "Not run" bounce after 5 calls without a report, final call at the context edge, `runs`, python; commands are parsed before running (`check.py`, `notes.py`): a clear refusal, notes on empty output and errors, truncation that says how to read on | — |
| reviewer: finding quality | since Nov 24, one session per run with the run's steps in the first message. Of 11 failures with a harness contribution in the answer key, correctly named: 9B T 5 and 5 (seed 1 / 2), 27B NT 7; additions to the first message (src/, the nearest passed run) did not lift 9B ([RV2](docs/lab/1124/RV2-per-run-steps.md)). The prompt's demo dialogue is still taken for part of the episode | **calibration** ([reviewer.md](docs/reviewer.md)) |
| writer | few good edits; almost everything measured on 9B NT ([writer.md](docs/writer.md)) | **calibration**; writer input (observations / fix options) and number of edits per node: **ablation** |
| edit evaluator | wired into the writer's finish (Nov 14), 27B NT (`plain27`); on 26 code edits the author's input layout gives 21 of 26 correct verdicts ([writer.evaluator.md](docs/writer.evaluator.md)) | **calibration**: 9B T in place of 27B NT |
| tree (`nrhsi/tree.py`) | still uses the roles as of Nov 14: reviewer over K failures, writer with `--input`; not reconciled with the evaluator on finish (the evaluator needs an observation file) | reconcile with the per-run reviewer and the evaluator |
| measurement | M = 40 without justification, T = 0 | **calibration**; early stopping of children (10/20/40) not ported |
| search | best node with a non-empty pool | greedy / tree / beam: **ablation** |
| merging nodes from different branches | none | to do; merge conditions undecided |
| isolation | reviewer and writer run under `sandbox-exec`: read-only directory, no writes, no network; "/" is the directory root, as in a mounted image | the edited `src/` (hooks) runs outside the sandbox: to do |
| comparisons | none | Self-Harness, Harness-R1, PRISM, GEPA, ACE on the same models; then a larger model |

## Models on the stand

Profiles are `stands/<name>.json`: model, gateway, generation. The profile is written into the metadata of every run
(`run.json`: `stand`) and every session (`provenance`). Main profiles:

| profile | model | generation | used for |
|---|---|---|---|
| `res9t` | Ornith-1.5-9B, MLX 8-bit (`stand9q.sh`) | thinking, budget 2048, T 1.0, top_p 0.95, top_k 20 | reviewer 9B T |
| `eval9tc` | same | thinking, budget 16384, T 1.0 | evaluator 9B T |
| `res27`, `plain27` | Qwen3.8-27B oQ4e (`stand27c.sh`) | no thinking, T 0 | reviewer and evaluator 27B NT |
| `think27` | same | thinking, budget 4096, T 0 | 27B T |

The executor in the benchmarks runs at T = 0 (AppWorld: seed 100, no `max_tokens`; ALFWorld: `max_tokens` 4096). Who
currently holds the GPU and how to take and release it: [docs/gpu.md](docs/gpu.md).
