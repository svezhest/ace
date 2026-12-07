"""The roles of the method, from the most general to the most specific:

BasicAgent — a model on a stand: a conversation in, a parsed reply out, a log.
└─ Evaluator — one answer: is the writer's change right?
└─ MultiStepAgent — a session: the model calls tools turn by turn until it finishes or a limit ends it.
   └─ Drafter — reads one failed run, records what went wrong in it.
   └─ ShellAgent — explores a directory with a sandboxed shell.
      └─ Filtrator — turns one finding into a ticket: every run where the same failure shows.
      └─ EditingAgent — changes src/ of a git working copy.
         └─ Writer — fixes the ticket; the evaluator accepts the change or answers what is wrong.
         └─ Merger — joins an accepted change into develop."""
