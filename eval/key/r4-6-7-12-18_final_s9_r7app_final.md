# Key: r4-6-7-12-18_final_s9_r7app_final (AppWorld)

9 runs, 4 passed (3, 8, 15, 20). Failed: 4, 6, 12 (wrong result), 7, 18 (step limit).
`starting_prompt.md`, `bridge.py` and README are identical to `r1-4-9-13-19_final_s7_r5app_final`. `harness.py` and `hooks.py` differ (below).
**Log layout:** the same as the r5 view. Line 1 is `bridge fill`, **lines 2–24 are the prompt/demo (not the episode)**, the episode starts at line 25.
Same tasks as r5 for 3, 4, 8, 15, 20. Run 4 is byte-identical to r5 run 4 except one extra line (76, the `on_completed` message).

## Cross-run facts (harness level)
r5 facts that still hold here (same code): B1 (demo text never in env), B2 (same-output check dead, now `harness.py:198-204`),
B3 (1 block per reply, 215/215; the multi-block/no-code warnings never fire, `:167-182`), B4 (empty code still consumes a step, `:180-182`),
B8 (end records only `reason`; guard never ended an episode; no identical triples here), B9 (answer on an action task; the only example is a question task), B10 (page size 5).

| # | fact | src | how verified |
|---|---|---|---|
| C1 | `on_completed` now returns "The task was marked {reason}.", but it is appended **after** the last step and the loop then exits. **The model never sees it.** It also says "finished" for wrong results, because the verdict has only `reason`. | `hooks.py:20-39`; `harness.py:157,233-236`; docstring `:18-19` | 9/9 such messages are followed only by `bridge end` (runs 4, 6, 12 = wrong result, all "marked finished"). |
| C2 | The `_is_new_step` exact branches are dead. They compare `(prev_code, prev_output)` with `(code, output_text(content))`, where prev_output is env output and output_text is model code. The `None` branches never trigger: `recent_steps` only gets str code (`:226`). | `harness.py:89-104,206` | Replaying all 843 logged replies (both AppWorld views) through the imported `_is_new_step`: 0 "not new". 0 "repeating…restarting" messages in logs. |
| C3 | The "restart" heuristic counts **lines of the new code that equal a whole previous code string**, with threshold `max(1, len(recent)//2)`. It misses repeats of multi-line code and A↔B cycles. It only bites in the first ~3 steps (threshold 1), where it can false-positive. | `harness.py:105-118` | Calls: run 7's 2-line A/B cycle → `True` (new); prev `print(x)` + new `y = x + 1\nprint(x)` → `False` (blocked). |
| C4 | After a same-code warning, `None` is pushed into history (`:195-196`), so the very next identical reply passes `:191` and **is executed**. Unlike r5, a constant reply alternates warning and step. | `harness.py:191-197` | Fake episode with a constant reply: 20 model calls → 10 steps, 10 warnings (r5: 1 step, 19 warnings). |
| C5 | The same-code warning fired once (run 3, passed; the model moved on). | `harness.py:191-197` | Log count. |
| C6 | Other hooks return None. | `hooks.py:4-17` | No hook-originated messages besides C1. |

---

## Run 4 — wrong result
The same episode as r5 run 4 (see that file); the only difference is line 76 "The task was marked finished." (C1), unseen by the model.
Unpaged `show_liked_songs` / `show_following_artists` (lines 46, 52: 5 items each), then `complete_task(answer=str(artists_to_unfollow))` (73–75).
Which of the two the evaluator penalised: not determinable. Harness: B9 (`starting_prompt.md:311-316` vs `:357-359`). Confidence: medium.

## Run 6 — wrong result
- **Task:** "Mark \"Learning to cook a signature dish from scratch\" in my Bucket List Simple Note as done."
- **What happened:** steps 1–7 (lines 25–45): login, search, `show_note(318)`: "[ ] Learning to cook a signature dish from scratch".
  Step 8 (46–48): replaces it with "[x] …" via `update_note`: {"message": "Note updated."}.
  Step 9 (49–51): `complete_task(answer="Note updated.")`, preceded by the demo sentence "Since this task has an answer to be returned…".
  Line 52: C1 message (unseen). End line 53.
- **Failure:** `finished`; "wrong result". Decisive: line 49. The state change matches the instruction exactly; the only deviation is a non-None answer on an action task.
- **Harness:** yes, B9: the prompt's only worked example is a question task and ends with an answer passed (`starting_prompt.md:311-316`); there is no example of an action task, and the rule to omit the answer is only text (`:357-359`). See B9's correlation table.
- **Confidence:** medium-high (by elimination; the evaluator was not inspected).

## Run 7 — step limit (50)
- **Task:** "I went on a dinner with some of my coworkers yesterday. I paid the entire bill to simplify the payment. I've made a note of individual shares in simple note. Some people have already sent me their share on venmo. Make payment requests for others with a description note \"Work Dinner\"."
- **What happened:** steps 1–9 (lines 25–51): failed `show_all_notes`, 401 before login, login, search "dinner".
  Steps 10–50 (lines 52–174): an exact **2-cycle** of `show_note(note_id=3085)` / `show_note(note_id=3084)`
  (two "Work Dinner" notes, created 05-16 and 05-20), 20+ times each. It never determined "yesterday" and never called Venmo (0 venmo/payment codes).
  Line 175: C1 step-limit message (unseen). End line 176.
- **Failure:** `step limit`. Decisive: line 58 (step 12), where the cycle starts and is never broken.
- **Harness:** contributing, with a mechanism. None of the three detectors can see an A↔B cycle: `:191` only checks the previous step,
  `:198` is dead (B2), and `_is_new_step` is dead or misses multi-line code (C2, C3, verified by calling it on these exact codes).
  The docstring `:187-190` claims it "catches a step that only reuses lines". Root cause: the model looped.
- **Confidence:** high on the facts; medium that a working detector would have rescued it.

## Run 12 — wrong result
- **Task:** "Play the least listened to song on Spotify from the Echo Chamber Chronicles album."
- **What happened:** steps 1–12 (lines 25–60): album 1 and its 7 songs with play_count. Step 13 (61–63): min → song_id 2 (play_count 205, correct: the others are 265–667).
  Steps 15–16 (67–72): NameError, then "Song (Lost in the Mists of Time) is now playing." Step 17 (73–75): `complete_task(answer=song_id)` with the demo sentence. Line 76 C1. End line 77.
- **Failure:** `finished`; "wrong result". Decisive: line 73. The action was correct; the answer was passed on an action task.
- **Harness:** yes, B9: the prompt's only worked example is a question task and ends with an answer passed (`starting_prompt.md:311-316`); there is no example of an action task, and the rule to omit the answer is only text (`:357-359`).
- **Confidence:** medium-high (by elimination).

## Run 18 — step limit (50)
- **Task:** "Give a 4-star rating to all songs in my Spotify album library which I have liked. If I have already rated it lower, increase it to 4."
- **What happened:** steps 1–9 (lines 25–51): login, then **`show_liked_albums`** (misreading: the task needs liked songs within the album library).
  Steps 10–12 (52–60): reads the review API docs (update_song_review, show_song_review, show_song_reviews). Steps 13–50 (lines 61–174):
  38 more `show_api_doc` calls, one per Spotify API in list order (playlists, queue, volume, premium…). Each is distinct, so no detector applies.
  No rating was ever written. Line 175: C1 message (unseen). End line 176.
- **Failure:** `step limit`. Decisive: steps 13–50 (no action after having the needed docs by step 12), on top of the wrong data source at step 9.
- **Harness:** none (the detectors correctly do not treat distinct reads as repeats; nothing in src causes the enumeration).
- **Confidence:** medium.
