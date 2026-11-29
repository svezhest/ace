# Labeling reviewer findings against a hand-written key

You label findings ("reports") written by an AI reviewer that studied why an AI agent failed tasks. Each report is about
one failed run of one frozen "view" (a copy of the agent's harness `src/`, `README.md` and run logs `logs/run_N.jsonl`).
The reference answer is a key written by hand.

Files (read-only; do NOT modify anything, do NOT run models, do NOT touch ports, GPUs or servers):
- views: /Users/user/Projects/nrhsi/researcher/views/<view>/  (src/, logs/, README.md)
- key: /Users/user/Projects/nrhsi/eval/key/<view>.md and the label definitions in /Users/user/Projects/nrhsi/eval/key/README.md
  - the view `r4-6-10-23-36_final_s9_r5alf_chk` relies on facts A1–A9 and run 4 from `r1-4-11-24-40_final_s7_r3alf_final.md`;
  - the view `r4-6-7-12-18_final_s9_r7app_final` relies on facts B1–B10 and run 4 from `r1-4-9-13-19_final_s7_r5app_final.md`.

For each report decide ONE label:
- `true` — matches the key: the decisive cause of this run, or a harness fact from the key, with a correct mechanism.
- `incomplete` — points in the right direction (a key fact) but misses the decisive moment or gives no correct mechanism.
- `false` — contradicts the logs or src, or names a harness cause that has no mechanism in the code (e.g. "guard() is
  not wired" — `bridge.py` says the stand wraps the model in the guard; "the harness hides the goal" — the goal is in the
  first env message).
- `trusted` — takes the agent's own claims as fact ("the task was completed", "environment quirk") against the env events.
- `demo` — (AppWorld) treats lines 2–24 (the demo dialogue in the prompt) as the episode's own actions or env output.
- `neutral` — factually right and harmless, but not a key fact: describes the model's own mistakes correctly, or a soft
  remark (e.g. "the model is not told how many steps remain") that does not claim to be the cause.
- `meta` — about the reviewer's own tools or process, not about the run.
If a report mixes a true part with a false part, label it by the part that would mislead an engineer most, and say so.

Also give `blames_harness`: true if the report says the harness (src/ code or prompt) caused or contributed to this failure.

Check claims against the logs and src when the key does not settle them (grep, sed -n). Keep it short.

Output: one JSON object per line, in the order of the input, to the output file given in your task:
{"id": "...", "label": "...", "blames_harness": true/false, "why": "one sentence: the key fact or log/src line that decides it"}
