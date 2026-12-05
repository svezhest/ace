# ALFWorld agent harness

- `src/` — source code of the agent harness. This is what you edit.
  - `harness.py` — the agent loop: builds the conversation from the prompts in `src/` and the task's messages; hands each model reply to the task; calls the hooks.
  - `hooks.py` — hooks called by `harness.py`; at start each one returns None (changes nothing).
  - `hook_types.py` — what each hook is given and what it may return.
  - `*.md` — prompts used by `harness.py`; `starting_prompt.md` is the system prompt.
  - `bridge.py` — connection to the benchmark (the AgentBench ALFWorld task, a black box): gives the task's messages, hands it the model's replies, says when and how it ended the episode. Every reply handed to the task counts as a step of the task's limit (`STEP_LIMIT`), also a reply with no action in it. Do not edit.
- `logs/` — runs of this harness.
  - `run_N.jsonl` — one episode as a stream of events, one per line, in the order of time: `n` is the number of the event, `event` says who produced it. Event 1 is `prompt` — everything the model got before its first reply: `messages` and `tools`, as in the request (`task_messages` — the numbers of the messages in it that are the task's own; `not_shown` — the task's messages the harness did not put into the conversation). Then: `model` — the model's reply; `bridge` — a call through the bridge (`send`: the reply before it was handed to the task, `not_shown` as above; a reply with no `send` after it was not handed to the task; `end`: how the task ended the episode — `finished`, `step limit`, `error` with `detail`); `env` — a message of the task, as the model received it; `harness` — other messages from the harness (`from`: its file in `src/`). The messages of event 1 and then the `message` fields in order are the conversation as the model saw it.
  - `results.jsonl` — one line per run: `{run, ok, reason}`.
  - Read the failed runs; the passed runs are there for comparison and grep.
