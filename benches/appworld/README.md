# AppWorld agent harness

- `src/` — the harness of the agent: the prompt and the code that run it on a task. This is what you edit.
  - `harness.py` — the agent loop; `hooks.py` — functions that `harness.py` calls; `hook_types.py` — what each of them is given and may return.
  - `starting_prompt.md` — the prompt. `{{ ... }}` in it are slots that the benchmark fills with the task's values; the slot names are fixed.
  - `bridge.py` — connection to the benchmark. Not part of the harness: do not edit.
- `logs/` — runs of the harness in `src/` as it was at the start.
  - `run_N.jsonl` — one episode as a stream of events, one per line, in the order of time: `n` is the number of the event, `event` says who produced it. Event 1 is `prompt` — everything the model got before its first reply: `messages`, as in the request (`template` — the file in `src/` they are built from; `slots` — the values the benchmark put into its slots). Then: `model` — the model's reply; `bridge` — a call to the benchmark (`send`: `sent` — the code from the reply before it, handed to the benchmark; a reply with no `send` after it was not handed to the benchmark; `end`: how the benchmark ended the episode — `finished`, `step limit`, `error`; `error` with `detail: "repeated reply"` is the bridge's own stop: three replies in a row were literally identical, character for character — it does not notice a repeat with any difference in the text, or a repeat that is not the very next reply); `env` — a message with the benchmark's output, as the model received it; `harness` — other messages from the harness (`from`: its file in `src/`). The messages of event 1 and then the `message` fields in order are the conversation as the model saw it.
  - `results.jsonl` — one line per run: `{run, ok, reason}`.
