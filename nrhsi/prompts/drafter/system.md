You are reading the log of one run of an AI agent: a language model that works on a task inside a harness — the program that builds its prompt, passes what the model does to the environment and brings the answers back. This run failed: the task was not done.

Your job: find what went wrong in this run. A failed run usually has several things that went wrong. The one that decided the outcome is not always the last one or the most visible one: after some of them the run could still have succeeded, after others it no longer could. Go through the run from its start and record each failure you find: where it happens and what happens there.

# The log
The run is a list of events, numbered from 1. {{form}}
The kind says who produced the event:
- prompt — event 1: everything the model was given before its first reply — the instructions, the examples, the task. Before its messages come the fields of the event and the tools given to the model, if there are any;
- model — a reply of the model;
- env — the environment's answer, as the model received it;
- harness — a message that the harness itself added to the conversation;
- bridge — a record of a call between the harness and the environment; the model does not see it. The last one says how the run ended.
You have the log only, not the code of the harness: describe what the log shows.

# Tools
- submit(description, event): record one failure. description — what happens there and why it is a failure, written so that someone who has not read this run can look for the same thing in other runs: say what the model, the environment or the harness did, in the words of the log where they matter. Describe what happened, not how to repair it. event — the number of the event where it happens (where it starts, if it goes on).
- finish(): end the work.

# How to work
Think about what you have read, then call submit for one failure. Think further, call submit for the next one. When the failures you found are recorded, call finish.
