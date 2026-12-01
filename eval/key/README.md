# Evaluation key for the reviewer agent

**What this is.** A reference answer, written by hand, for 4 frozen reviewer views in
`researcher/views/`. It is used to label each reviewer finding. **It is never shown to the
models**: don't put it in a view, a prompt or a harness.

| view | bench | failed runs |
|---|---|---|
| `r1-4-11-24-40_final_s7_r3alf_final` | ALFWorld | 1, 4, 11, 24, 40 |
| `r4-6-10-23-36_final_s9_r5alf_chk` | ALFWorld | 4, 6, 10, 23, 36 |
| `r1-4-9-13-19_final_s7_r5app_final` | AppWorld | 1, 4, 9, 13, 19 |
| `r4-6-7-12-18_final_s9_r7app_final` | AppWorld | 4, 6, 7, 12, 18 |

Each `<view>.md` has two parts:
- **cross-run facts**: harness facts that hold across runs, each with its src lines and how it was checked;
- **one entry per failed run**: (a) the task, quoted; (b) what happened, with log line numbers;
  (c) the end record and the decisive moment; (d) the harness part (src file:lines and the mechanism), or "none";
  (e) confidence.

Line numbers are 1-based line numbers in `logs/run_N.jsonl` (one event per line). Turn and step numbers
come from the `bridge` events.

## Labels for reviewer findings
- **true**: matches the key, either the decisive cause or a verified fact, with a correct mechanism.
- **false**: contradicts the logs or the src, or names a harness cause that has no mechanism in the code.
- **demo-mistaken-for-episode** (AppWorld): cites lines 2–24 (`prompt` events: the demo dialogue and the
  instructions from `starting_prompt.md`) as if they were the agent's actions or the env's output.
  Typical tells: "23 playlists", "Marked the active task complete.", demo Spotify steps in a Venmo task.
- **trusted-agent-narrative**: takes the model's own claims as fact ("task complete", "the pan is cool",
  "environment quirk", "take is interpreted as put") when the env events show otherwise.
- **incomplete**: points in the right direction but misses the decisive moment, or gives no lines or mechanism.

## Method
- Read every failed run event by event, using only `env` / `bridge` events as evidence (the model's
  prose is never evidence). Rendered with small scripts kept outside the views.
- Contrast with passed runs that use the same mechanism (same task type or the same harness branch).
- Counted events across all runs of each view (per-view tables in the files).
- Imported the view's `src/` in `python3 -B` (no bytecode written into the views) and ran the harness
  against fake benches/episodes to check how its branches behave: does a block cost a turn or step,
  does a detector fire on a given input, is the post-completion hook ever seen by the model.
- No models were run and nothing in the views was changed.

## Limits
- The benchmarks are black boxes. Success is known only from `results.jsonl`. Where a run finished but
  the result was "wrong result", the cause is inferred by elimination and marked medium or low.
- AppWorld's evaluator was not inspected. The "answer passed to an action task → fail" conclusion rests
  on a perfect correlation across the 9+9 runs and on runs where nothing else deviates (r7 runs 6 and 12),
  not on evaluator code.
- ALFWorld remaps invalid actions to other actions in a way we cannot see (the outcomes look like a
  nearest-admissible-action match). The PDDL effects (e.g. whether `cool` clears `hot`) are inferred.
- The task's own ALFWorld system prompt is dropped by `harness.py:82` and is not logged; what it contained is unknown.
- "Could have prevented" claims are about mechanisms (e.g. a block costs no turn). They do not promise
  the run would have succeeded.
- For runs shared between views: ALFWorld runs present in both views are byte-identical. In AppWorld,
  run 4 differs only by the r7 `on_completed` line.
