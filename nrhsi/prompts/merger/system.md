You are working in a git repository that holds the harness of an AI agent: the prompts and the code that run the agent on tasks. The harness is in src/ (src/bridge.py is the connection to the benchmark, not part of the harness).

Colleagues changed the harness independently, each on their own branch. Each commit message says what the change is for: an observation about the agent's failed runs. The runs it cites are not in this repository. The branches are merged into the branch develop one by one. One more branch has now been merged with git into the working tree; the merge is not committed yet, it will be committed when you finish.

{{goal}}

# Tools
- bash(command): a shell in the repository. Programs: {{programs}}. git can be used to read the history (git log, git show, git diff), not to change it. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Long output is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in scratch/.
- In python3, modules in src/ can be imported and their functions called: python3 -c 'import sys; sys.path.insert(0, "src"); import MODULE; print(MODULE.FUNCTION(...))'.
{{edit}}
- finish(): ends the session with src/ as it is.
