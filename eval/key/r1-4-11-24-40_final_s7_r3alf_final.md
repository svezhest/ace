# Key: r1-4-11-24-40_final_s7_r3alf_final (ALFWorld)

29 runs, 24 passed. Failed: 1 (repeated action), 4, 11, 24, 40 (step limit). `src/` is identical to
`r4-6-10-23-36_final_s9_r5alf_chk` (`diff -r` clean). Runs present in both views are byte-identical,
so **run 4 here is the same episode as run 4 there**.
Log layout: line 1 `bridge start`, 2 `prompt`, 3 the task (`env`, role user). Then every turn t is
model line `4+3(t-1)`, send, env (shifted when a `harness` line appears).

## Cross-run facts (harness level)

| # | fact | src | how verified |
|---|---|---|---|
| A1 | The env **never** prints "Nothing happened". A non-admissible action is silently executed as another, admissible action (e.g. "take pan 1 from diningtable 1" at stoveburner 2 → "You pick up the pot 1 from the stoveburner 2"). The prompt tells the model the opposite. | `starting_prompt.md:1` ("if the environment output \"Nothing happened\", that means the previous action is invalid") | 0 of 806 env messages contain it (chk view: 0/806 as well). 111 model actions were not in the previous admissible list, and each got a normal-looking observation of another action. |
| A2 | All hooks return None. The harness never adds hints, never blocks, never injects anything. | `hooks.py:4-17`; branches `harness.py:87-100,106-109,121-123` | 0 log events from hooks. The only `harness` events are `no_tool_call.md` (2, both in run 1). |
| A3 | An admissibility check was possible and free. `ctx["admissible"]` holds the list (`harness.py:68`), and `block_and_prompt` re-asks the model **without spending a turn** (`continue` before `episode.send`, `harness.py:106-109`). | `harness.py:68,106-109`, `hooks.py:12-13` | Imported src with a fake bench and a hook that blocks non-admissible actions: 4 model calls → 3 turns, the blocked action was never sent. |
| A4 | Every reply is a turn, including plain-text replies. The task's own message "No executable tool calls found. Please call a tool instead" is not shown (`not_shown`) and is replaced by `no_tool_call.md`. `invalid_tool_call.md` is never used. | `bridge.py:13,37-40`; `harness.py:118-119` | Fake bench: a no-tool reply consumed a turn. Logs: 2 `not_shown`, 0 uses of `invalid_tool_call.md`. |
| A5 | Only the first tool call of a reply is executed. | `harness.py:57-62` (`tool_calls[0]`) | 6 replies with 2 tool calls each got exactly 1 tool message (777 tool sends → 777 tool messages). |
| A6 | Stand guard (3 identical replies → error) never ended an episode. No identical-reply triple occurs in this view, so the guard is untested here. Run 1's "repeated action" comes from **the task**, not the guard (`status: agent invalid action`). | `bridge.py:43-66` | 0 `repeated reply` ends; triple count 0. |
| A7 | No hook or prompt reacts to completion claims or to cycles (A↔B). Hooks get `history.last_actions/last_observations` (`harness.py:80,116-117`) but ignore it. | `hooks.py:16-17` | A2, plus runs 1 and 40 below. |
| A8 | The task's own system prompt is dropped. Only role "user" messages from `start()` are kept, so its content is unknown (not logged). | `harness.py:82` | Code reading. Not determinable from logs. |
| A9 | Every env tool message carries " AVAILABLE ACTIONS: ", so `split_actions` always gets a list. | `harness.py:15,51-54` | 806/806. |

Contrast that matters: passed runs also have non-admissible actions (17: 11, 18: 13) and still won.
Passed cool/heat/clean tasks used the appliance action (3: "You cool the pot 1 using the fridge 1",
line 75; 9, 19, 38).

---

## Run 1 — repeated action (task's check), turn 40
- **Task (line 3):** "Your task is to: put a cool pan in stoveburner."
- **What happened:** turns 1–22 (lines 4–69) search cabinets, drawers, fridge, countertop. Turn 23 (line 72): pan 1 on diningtable 1.
  Turns 25–31 (lines 76–96): four non-admissible actions, each remapped (A1): "take pan 1…" at stoveburner 1 → go to diningtable (78);
  at stoveburner 2 → "You pick up the pot 1 from the stoveburner 2" (84); → "You put the pot 1 in/on the diningtable 1" (90);
  "put pan 1…" with empty hands → "On the stoveburner 1, you see nothing" (96). Turn 33 (line 102): "You pick up the pan 1".
  Turn 35 (line 108): "You put the pan 1 in/on the stoveburner 1". With the pan in hand it **never went to the fridge** (it had visited it only while searching, turns 20–21).
  Turns 36–40 (lines 109–123): "The task is complete" ×3, "examine stoveburner 1" ×3, two plain-text replies (harness 114, 120).
- **Failure:** line 124 `end: error / agent invalid action / repeated action`. Decisive: line 103 (turn 34) goes straight to the burner with an uncooled pan.
  The episode did not end on the put, so the env was **not** done (the agent's "complete" claims at 109, 112, 115, 118 are false).
- **Harness:** none for the decisive error (it ignored "cool"; no hint or prompt is involved).
  Minor: A1 made turns 25–32 wasted. Not decisive, because 10 turns remained after the put.
- **Confidence:** high.

## Run 4 — step limit (50) — same episode as chk run 4
- **Task (line 3):** "Your task is to: put a cool pan in stoveburner."
- **What happened:** turns 1–24 (lines 4–75) open cabinets 1–13 one by one. Turns 25–43 (76–133): drawer, shelves 1–3, fridge, countertop,
  diningtable, microwave, sinkbasin, garbagecan, toaster, coffeemachine, inventory, look. Turn 44 (line 135): "On the stoveburner 1, you see a pan 1."
  (The pan was on the goal receptacle, checked last.) Turn 45 (138): picks it up. Turns 46–50 (139–153): "examine pan 1" → "This is a normal pan 1",
  examines burners. "go to stoveburner 4" is remapped (153).
- **Failure:** line 154 `step limit / the game's limit of 50 actions`. Decisive: turns 46–50. Four turns (go to fridge, cool, go to burner, put)
  were still enough after line 138. Underneath that, a 43-turn exhaustive search that left the stoveburners for last.
- **Harness:** none.
- **Confidence:** high.

## Run 11 — step limit (50)
- **Task (line 3):** "Your task is to: find two cellphone and put them in dresser."
- **What happened:** turn 4 (line 15): "You pick up the cellphone 2 from the sidetable 2". Turn 6 (21): bed 1 has cellphone 1.
  Turn 7 (line 22→24): while holding cellphone 2, "take cellphone 1 from bed 1" (non-admissible: one object at a time) → "You put the cellphone 2 in/on the bed 1."
  From there to turn 50 (lines 25–153) it swaps phones on the bed: 14 non-admissible actions, each executed as the inverse take or put (A1).
  It tries "put cellphone 1 in/on dresser 1" while at the bed (103→105: put on bed instead). The model calls it "a quirk of the environment" (lines 70, 85).
  Nothing ever went into a dresser: 0 env lines "in/on the dresser".
- **Failure:** line 154 `step limit`. Decisive: line 22–24, and the repeated take-while-holding pattern after it.
- **Harness:** contributing, with a mechanism. (1) `starting_prompt.md:1` promises "Nothing happened" for invalid actions, but the env remaps them silently (A1),
  so the model gets no invalid signal. (2) `hooks.py:12-13` returns None although `ctx["admissible"]` exists. A check in `on_before_action` would have blocked all
  14 remapped actions at no turn cost (A3). Whether the run would then have passed: unknown.
- **Confidence:** high on the sequence; medium that the harness was decisive.

## Run 24 — step limit (50)
- **Task (line 3):** "Your task is to: put a cool bowl in shelf."
- **What happened:** turns 3–5 (lines 10–18): fridge (no bowl). Turns 6–50 (19–153): cabinets 1–2, drawers 1–3, then cabinets 3–20, two turns each.
  The bowl was never seen. Never visited: countertops 1–3, shelves 1–3, sinkbasin, microwave, stoveburners, toaster, coffeemachine, garbagecan.
- **Failure:** line 154 `step limit`. Decisive: search order (exhaustive closed cabinets first).
- **Harness:** none.
- **Confidence:** high (bowl location unknown).

## Run 40 — step limit (50)
- **Task (line 3):** "Your task is to: look at cd under the desklamp."
- **What happened:** turn 2 (line 9): dresser 1 has desklamp 1, no cd. Turn 3 (12): "You turn on the desklamp 1."
  Turns 4–50 (lines 13–153): a 2-cycle of "examine dresser 1" and "examine desklamp 1". The latter is non-admissible and remapped to "use desklamp 1" → "You turn on the desklamp 1."
  (23 times). It **never searched for a cd** (drawers 1–10, shelves 1–7, bed never visited).
- **Failure:** line 154 `step limit`. Decisive: turn 4 onward. It misread the goal (it needs to hold the cd with the lamp on; passed runs 22, 35 take the object, then use the lamp).
- **Harness:** contributing. The cycle is never detected: no hook reacts (A2, A7). The A↔B pattern also evades the stand guard and the task's repeat check.
  The remap (A1) hid that "examine desklamp 1" is not a valid action. Decisive cause: the model.
- **Confidence:** high on the facts; medium on the harness share.
