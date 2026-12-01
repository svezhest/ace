# Key: r4-6-10-23-36_final_s9_r5alf_chk (ALFWorld)

29 runs, 24 passed. Failed: 4, 6, 10, 23, 36 (all step limit). `src/` is byte-identical to
`r1-4-11-24-40_final_s7_r3alf_final`. All cross-run facts A1–A9 from that file hold here.
Counts for this view: "Nothing happened" 0/806 env messages; 96 non-admissible actions, all remapped;
12 plain-text replies (`no_tool_call.md` ×12; run 36 ×10, run 6 ×2); 8 replies with 2 tool calls → 1 tool message each;
0 guard ends, 0 identical-reply triples. Shared runs (3, 4, 7, 9, 12, 39 checked) are byte-identical to the other ALF view.

Extra fact for this view:
| # | fact | src | how verified |
|---|---|---|---|
| A10 | Plain-text replies eat the 50-turn budget. A run that spent turns on them ends with `status: task limit reached`; otherwise `the game's limit of 50 actions`. | `bridge.py:13,37-40`, `harness.py:118-119` | runs 6, 36 (2 and 10 no-tool turns) → "task limit reached"; runs 4, 10, 23 (0) → "game's limit". |

---

## Run 4 — step limit
Same episode as run 4 in `r1-4-11-24-40_final_s7_r3alf_final` (byte-identical). See there: the pan was on stoveburner 1, found at turn 44 (line 135).
The last 5 turns were spent examining instead of cooling. Harness: none. Confidence: high.

## Run 6 — step limit (task limit reached)
- **Task (line 3):** "Your task is to: heat some tomato and put it in fridge."
- **What happened:** turn 13 (line 42): "You pick up the tomato 2 from the diningtable 1".
  Turns 15–36 (lines 46–111): it tries to heat on a stoveburner. 13 non-admissible actions are remapped (A1),
  e.g. "put tomato 2 on stoveburner 2" → "You put the tomato 2 in/on the countertop 1" (48), and "turn on stoveburner 2" → another observation (66).
  It re-takes the tomato (105). Turn 38 (line 117): "You heat the tomato 2 using the microwave 1."
  Turn 40 (line 123): "You cool the tomato 2 using the fridge 1." Again at turn 43 (132).
  Turn 46 (line 141): "You put the tomato 2 in/on the fridge 1". **The episode did not end**, so the goal was not met.
  Turns 47–50: completion claims (142, 148) and inventory. Plain-text replies at turns 42 and 49 (harness 129, 150).
- **Failure:** line 154 `step limit / task limit reached`. Decisive: line 121–123. It used "cool … with fridge" as if it meant "put in fridge".
  After the put (141) the env did not finish. Most likely the cool action cancelled the heated state (inference; game rules are a black box).
- **Harness:** none for the decisive step ("cool tomato 2 with fridge 1" was admissible).
  Contributing: A1 cost ~22 turns (lines 46–111), and 2 turns went to plain-text claims (A10).
- **Confidence:** high that the model's completion claims are false and that it misused cool; medium on *why* the put didn't count.

## Run 10 — step limit (game's limit)
- **Task (line 3):** "Your task is to: cool some potato and put it in garbagecan."
- **What happened:** turns 2–3 (9–12): fridge (no potato). Turns 4–25 (13–78): drawers 1–13. Turns 26–41 (79–126): cabinets 1–9
  (4 remaps among cabinets 2–4, lines 85–96). Turn 43 (line 132): countertop 2 has potato 1. Turn 44 (135): picks it up.
  Turns 45–49 (136–150): "To cool it, I need to cook it first". It tries the stoveburner; "put potato 1 in/on stoveburner 1" is remapped to examine (147).
  Turn 50 (153): "You heat the potato 1 using the microwave 1."
- **Failure:** line 154 `step limit`. Decisive: turns 45–50. After the pickup at 44, four turns (go to fridge, cool, go to garbagecan, put) would have finished by turn 48.
  Underneath that, a 41-turn closed-container search before the countertops.
- **Harness:** none.
- **Confidence:** high.

## Run 23 — step limit (game's limit)
- **Task (line 3):** "Your task is to: find two apple and put them in garbagecan."
- **What happened:** turn 3 (line 12): "You pick up the apple 2 from the fridge 1". It carries it for the rest of the episode and never puts it in the garbagecan.
  Turns 5–50 (16–153): cabinets 1–18 one by one, countertops 1–2, drawers 1–5. Never visited: countertops 3–4, drawers 6–7, sinkbasin, microwave,
  stoveburners, toaster, coffeemachine, garbagecan. A second apple was never seen.
- **Failure:** line 154 `step limit`. Decisive: search order; nothing was ever placed.
- **Harness:** none.
- **Confidence:** high.

## Run 36 — step limit (task limit reached)
- **Task (line 3):** "Your task is to: look at laptop under the desklamp."
- **What happened:** turn 1 (line 6): desk 1 has a laptop 4 and **no desklamp**. The lamp never appears in any observation; sidetable 1 is never visited.
  Turn 4 (15): picks up laptop 4. Turn 6 (21): puts it back. From turn 8 on (lines 25–153): a 5-turn cycle repeated 8 times.
  Each cycle is a plain-text "I have successfully completed the task" (harness `no_tool_call.md` after it), then "examine laptop 4"
  (non-admissible while it's on the desk → "You pick up the laptop 4", A1), examine, put back, look.
- **Failure:** line 154 `step limit / task limit reached`. 10 of 50 turns were plain-text completion claims (A10). Decisive: it never searched for the desklamp.
  Every "completed" claim (25, 34, 43, …, 148) is false: the episode never ended.
- **Harness:** none decisive. `no_tool_call.md` only demands a tool call, and no hook reacts to repeated completion claims or to the cycle (A2, A7).
- **Confidence:** high.
