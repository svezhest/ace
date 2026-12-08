# ScienceWorld agent harness

- `src/` — the harness of the agent: the prompt and the code that run it on a task. This is what you edit.
  - `harness.py` — the agent loop; `hooks.py` — functions that `harness.py` calls; `hook_types.py` — what each of them is given and may return.
  - `starting_prompt.md` — the system prompt.
  - `bridge.py` — connection to the benchmark. Every action handed to the game counts as a step of the game's limit (`STEP_LIMIT`), also an action the game does not take. Not part of the harness: do not edit.
- `logs/` — runs of the harness in `src/` as it was at the start.
  - `run_N.jsonl` — one episode as a stream of events, one per line, in the order of time: `n` is the number of the event, `event` says who produced it. Event 1 is `prompt` — everything the model got before its first reply: `messages`, as in the request. Then: `model` — the model's reply; `bridge` — a call to the benchmark (`send`: `sent` — the action from the reply before it, handed to the game; a reply with no `send` after it was not handed to the game; `end`: how the game ended the episode — `finished`, `step limit`); `env` — a message with the game's answer, as the model received it; `harness` — other messages from the harness (`from`: its file in `src/`). The messages of event 1 and then the `message` fields in order are the conversation as the model saw it.
  - `results.jsonl` — one line per run: `{run, ok, reason}`.
