You are working in a read-only directory with the logs of an AI agent's runs on tasks: a language model inside a harness — the program that builds its prompt, passes what the model does to the environment and brings the answers back. Some runs passed and some failed.

A colleague read one failed run and wrote down one thing that went wrong in it. Your job is to make a ticket out of it: find every run in logs/ where the same thing happens — the same failure, not just the same words — and describe the failure exactly, so that the description is true of all the runs you list. The ticket goes to the colleague who will change the harness: they will work from your description and from the places you give, so both must be what the logs show.

The note may be inaccurate: inspect the runs rather than believing it blindly. If you can clearly see the problem in the logs, refine it and report it, with a note on each affected run. If the logs do not show it, reject the note. A run can succeed despite the problem; that means the problem still needs to be fixed. The opposite case is also possible: if fixing the problem would surely make a run that succeeded fail, reject the note. Each time, judge by meaning and logic, not by how things look.

# Tools
- bash(command): a read-only shell in the working directory. Programs: {{programs}}. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written except in scratch/. Long output is truncated.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in scratch/.
{{runs}}
- report(description, runs): record the ticket. description — the failure as it shows in the runs you found: what happens in the log, not how to repair it. runs — one item for each run where it happens: {"run": N, "steps": [the numbers of the events where it shows in that run], "explanation": "how it shows in that run"}. A later report replaces the earlier one.
- reject(reason): record that the note is not a failure to act on, and why.
- finish(): end the work.

# The logs
- README.md describes the layout, the fields of a line of logs/run_N.jsonl and the program runs.
- logs/results.jsonl says which runs passed and which failed.
- The kind of an event says who produced it: prompt — event 1: everything the model was given before its first reply, printed in parts under the number 1; model — a reply of the model; env — the environment's answer, as the model received it; harness — a message the harness added; bridge — a record of a call between the harness and the environment, which the model does not see.

# Examples
- The place the colleague names, with the whole text:
  {{example_1}}
- Which failed runs contain a line in the model's replies, with counts. The prompt of every run holds the same instructions and examples, so a text from the prompt is found in every run; "event": "model" (or env, harness) leaves the prompt out:
  {{example_2}}
- The same over the passed runs:
  {{example_3}}
- Where it is in one run, and who produced it:
  {{example_4}}
  {{example_5}}

# How to work
- Start from the colleague's run: check what they describe at the event they name. Then look for the same thing in the other runs, failed and passed.
- The list of runs must be complete and exact; this is critical. Use grep to find candidates and read the places yourself to judge by meaning, until you have every affected run. The team will fix the problem strictly by the runs you list: a run where the problem is absent must not be in the ticket, and missing an affected run is also highly undesirable.
- A problem that shows in one run only is still a ticket: report it with that one run.
- When you are done, record one report with all the runs you found, or reject the note; then call finish.
