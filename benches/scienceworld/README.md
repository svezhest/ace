# ScienceWorld agent harness

- `src/` — the harness of the agent: the prompts and the code that run it on a task. This is what you edit.
  - `harness.py` — the agent loop; `hooks.py` — functions that `harness.py` calls; `hook_types.py` — what each of them is given and may return.
  - `*.md` — prompts; `starting_prompt.md` is the system prompt.
  - `bridge.py` — connection to the benchmark. Every reply handed to the task counts as a step of the task's limit (`STEP_LIMIT`), also a reply with no action in it. Not part of the harness: do not edit.
- `logs/` — runs of the harness in `src/` as it was at the start.
  - `run_N.jsonl` — one episode as a stream of events, one per line, in the order of time: `n` is the number of the event, `event` says who produced it. Event 1 is `prompt` — everything the model got before its first reply: `messages` and `tools`, as in the request (`task_messages` — the numbers of the messages in it that are the task's own; `not_shown` — the task's messages the harness did not put into the conversation). Then: `model` — the model's reply; `bridge` — a call through the bridge (`send`: the reply before it was handed to the task, `not_shown` as above; a reply with no `send` after it was not handed to the task; `end`: how the task ended the episode — `finished`, `step limit`, `error` with `detail`); `env` — a message of the task, as the model received it; `harness` — other messages from the harness (`from`: its file in `src/`). The messages of event 1 and then the `message` fields in order are the conversation as the model saw it.
  - `results.jsonl` — one line per run: `{run, ok, reason}`.
