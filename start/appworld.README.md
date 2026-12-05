# AppWorld agent harness

- `src/` — source code of the agent harness. This is what you edit.
  - `harness.py` — the agent loop: builds the conversation from the prompt in `src/`, hands the code from the model's replies to the benchmark and shows the output; calls the hooks.
  - `hooks.py` — hooks called by `harness.py`; at start each one returns None (changes nothing).
  - `hook_types.py` — what each hook is given and what it may return.
  - `starting_prompt.md` — the prompt used by `harness.py`. `{{ ... }}` in it are slots that the benchmark fills with the task's values (list in `bridge.py`); the slot names are fixed.
  - `bridge.py` — connection to the benchmark (AppWorld's own agent loop, a black box): fills the slots, has code run in the task's environment, says when and how the loop ended the episode. Do not edit.
- `logs/` — runs of this harness.
  - `run_N.jsonl` — one episode as a stream of events, one per line, in the order of time: `n` is the number of the event, `event` says who produced it. Event 1 is `prompt` — everything the model got before its first reply: `messages`, as in the request (`template` — the file in `src/` they are built from; `slots` — the values the benchmark put into its slots). Then: `model` — the model's reply; `bridge` — a call to the benchmark (`send`: `sent` — the code from the reply before it, handed to the benchmark; a reply with no `send` after it was not handed to the benchmark; `end`: how the benchmark ended the episode — `finished`, `step limit`, `error`); `env` — a message with the benchmark's output, as the model received it; `harness` — other messages from the harness (`from`: its file in `src/`). The messages of event 1 and then the `message` fields in order are the conversation as the model saw it.
  - `results.jsonl` — one line per run: `{run, ok, reason}`.
  - Read the failed runs; the passed runs are there for comparison and grep.
